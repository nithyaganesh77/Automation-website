import os
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query, status, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import or_, desc
from app.database.session import get_db
from app.models.all_models import (
    Document, DocumentPage, ExtractedField, Invoice, ValidationResult,
    DuplicateMatch, AnomalyFinding, AgentExecution
)
from app.schemas.document import DocumentOut, DocumentDetailOut, DocumentListResponse
from app.api.deps import AuthenticatedContext, get_current_user_context
from app.services.storage import StorageService
from app.agents.graph import execute_document_workflow
from app.agents.state import DocuMindState
from app.services.audit_service import AuditService
from app.services.subscription_service import SubscriptionService
from app.core.rate_limit import limiter, get_user_or_ip
from app.core.config import settings

router = APIRouter(prefix="/documents", tags=["Documents"])

PURGED_FILE_SENTINEL = "purged:after_extraction"


def _purge_raw_upload_if_enabled(db: Session, doc: Document, auth_ctx: AuthenticatedContext) -> None:
    """
    When DELETE_RAW_UPLOAD_AFTER_EXTRACTION is enabled and extraction succeeded,
    removes the raw PDF/image from server disk to keep hosting storage at $0
    while keeping all extracted text, fields, line items, and bills in PostgreSQL.
    """
    if not settings.DELETE_RAW_UPLOAD_AFTER_EXTRACTION:
        return
    if doc.status not in {"APPROVED", "COMPLETED", "NEEDS_REVIEW"}:
        return
    if not doc.file_path or doc.file_path.startswith("purged:"):
        return
    if StorageService.remove_local_file_safely(doc.file_path):
        doc.file_path = PURGED_FILE_SENTINEL
        db.commit()
        AuditService.log_event(
            db=db,
            organization_id=auth_ctx.organization_id,
            user_id=auth_ctx.user.id,
            action="RAW_UPLOAD_PURGED",
            entity_type="DOCUMENT",
            entity_id=doc.id,
            details={
                "file_name": doc.file_name,
                "bytes_freed": doc.file_size,
                "sha256_preserved": doc.file_hash_sha256,
            },
        )


@router.post("/upload", response_model=DocumentDetailOut)
@limiter.limit("30/minute", key_func=get_user_or_ip)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    customer_consent: bool = Form(...),
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db)
):
    # Enforce explicit customer consent before any processing or file persistence
    if not customer_consent:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Document upload requires explicit customer consent."
        )

    # Enforce commercial subscription usage quota
    can_upload, quota_reason = SubscriptionService.check_upload_quota(db, auth_ctx.organization_id)
    if not can_upload:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=quota_reason
        )

    saved_path, file_hash, file_size, safe_name = await StorageService.save_upload_file(
        file, auth_ctx.organization_id
    )

    # Create Document record with sanitized safe filename
    doc = Document(
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        file_name=safe_name,
        file_path=saved_path,
        file_size=file_size,
        mime_type=file.content_type or "application/octet-stream",
        file_hash_sha256=file_hash,
        status="PROCESSING",
        document_type="Other"
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    AuditService.log_event(
        db=db,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        action="DOCUMENT_UPLOADED",
        entity_type="DOCUMENT",
        entity_id=doc.id,
        details={
            "file_name": doc.file_name,
            "file_size": file_size,
            "hash": file_hash,
            "consent_obtained": customer_consent
        }
    )

    # Initialize LangGraph multi-agent workflow state
    state = DocuMindState(
        document_id=doc.id,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        file_path=doc.file_path,
        file_name=doc.file_name,
        file_hash=doc.file_hash_sha256,
        mime_type=doc.mime_type,
        file_size=doc.file_size
    )

    # Execute workflow
    try:
        execute_document_workflow(state)
        SubscriptionService.increment_document_count(db, auth_ctx.organization_id)
    except Exception as e:
        doc.status = "FAILED"
        doc.error_message = str(e)
        db.commit()

    db.refresh(doc)
    _purge_raw_upload_if_enabled(db, doc, auth_ctx)
    db.refresh(doc)
    return doc


@router.post("/bulk-upload", response_model=List[DocumentOut])
@limiter.limit("30/minute", key_func=get_user_or_ip)
async def bulk_upload_documents(
    request: Request,
    files: List[UploadFile] = File(...),
    customer_consent: bool = Form(...),
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db)
):
    if not customer_consent:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Document upload requires explicit customer consent."
        )

    results = []
    for f in files:
        saved_path, file_hash, file_size, safe_name = await StorageService.save_upload_file(
            f, auth_ctx.organization_id
        )
        doc = Document(
            organization_id=auth_ctx.organization_id,
            user_id=auth_ctx.user.id,
            file_name=safe_name,
            file_path=saved_path,
            file_size=file_size,
            mime_type=f.content_type or "application/octet-stream",
            file_hash_sha256=file_hash,
            status="PROCESSING"
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)

        state = DocuMindState(
            document_id=doc.id,
            organization_id=auth_ctx.organization_id,
            user_id=auth_ctx.user.id,
            file_path=doc.file_path,
            file_name=doc.file_name,
            file_hash=doc.file_hash_sha256,
            mime_type=doc.mime_type,
            file_size=doc.file_size
        )
        try:
            execute_document_workflow(state)
        except Exception as e:
            doc.status = "FAILED"
            doc.error_message = str(e)
            db.commit()
            
        db.refresh(doc)
        _purge_raw_upload_if_enabled(db, doc, auth_ctx)
        db.refresh(doc)
        results.append(doc)

    return results


@router.get("", response_model=DocumentListResponse)
def get_documents(
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db),
    status: Optional[str] = Query(None),
    document_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    supplier: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100)
):
    # Tenant Isolation: ALWAYS filter by organization_id
    query = db.query(Document).filter(Document.organization_id == auth_ctx.organization_id)

    if status:
        query = query.filter(Document.status == status)
    if document_type:
        query = query.filter(Document.document_type == document_type)
    if search:
        query = query.filter(
            or_(
                Document.file_name.ilike(f"%{search}%"),
                Document.id.ilike(f"%{search}%")
            )
        )
    if supplier:
        query = query.join(Document.invoice).filter(Invoice.supplier_name_raw.ilike(f"%{supplier}%"))

    total = query.count()
    items = query.order_by(desc(Document.created_at)).offset((page - 1) * page_size).limit(page_size).all()

    # Populate summary fields
    out_items = []
    for doc in items:
        inv = doc.invoice
        doc_out = DocumentOut(
            id=doc.id,
            organization_id=doc.organization_id,
            file_name=doc.file_name,
            file_size=doc.file_size,
            mime_type=doc.mime_type,
            status=doc.status,
            document_type=doc.document_type,
            confidence=doc.confidence,
            created_at=doc.created_at,
            updated_at=doc.updated_at,
            error_message=doc.error_message,
            supplier_name=inv.supplier_name_raw if inv else None,
            customer_name=inv.customer_name_raw if inv else None,
            invoice_number=inv.invoice_number if inv else None,
            invoice_date=inv.invoice_date if inv else None,
            total_tax=float(inv.total_tax) if inv else None,
            grand_total=float(inv.grand_total) if inv else None
        )
        out_items.append(doc_out)

    total_pages = (total + page_size - 1) // page_size

    return DocumentListResponse(
        items=out_items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages
    )


@router.get("/{document_id}", response_model=DocumentDetailOut)
def get_document_by_id(
    document_id: str,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db)
):
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.organization_id == auth_ctx.organization_id
    ).first()

    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    return doc


@router.delete("/{document_id}")
def delete_document(
    document_id: str,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db)
):
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.organization_id == auth_ctx.organization_id
    ).first()

    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    file_name = doc.file_name
    file_path = doc.file_path

    # Clean up physical file (skip if already purged after extraction)
    if file_path and not file_path.startswith("purged:") and os.path.exists(file_path):
        try:
            os.remove(file_path)
        except Exception:
            pass

    db.delete(doc)
    db.commit()

    AuditService.log_event(
        db=db,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        action="DOCUMENT_DELETED",
        entity_type="DOCUMENT",
        entity_id=document_id,
        details={"file_name": file_name}
    )

    return {"message": "Document deleted successfully"}


@router.post("/{document_id}/reprocess", response_model=DocumentDetailOut)
def reprocess_document(
    document_id: str,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db)
):
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.organization_id == auth_ctx.organization_id
    ).first()

    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    if doc.file_path and doc.file_path.startswith("purged:"):
        raise HTTPException(
            status_code=404,
            detail="Raw PDF was automatically deleted after extraction to keep hosting storage free. Re-upload the PDF if you need to reprocess it.",
        )

    if not doc.file_path or not os.path.exists(doc.file_path):
        raise HTTPException(
            status_code=404,
            detail="Original uploaded file is no longer available on server disk. Please re-upload the PDF.",
        )

    # Clear previous extraction outputs so reprocessing starts cleanly
    db.query(DocumentPage).filter(DocumentPage.document_id == doc.id).delete()
    db.query(ExtractedField).filter(ExtractedField.document_id == doc.id).delete()
    db.query(ValidationResult).filter(ValidationResult.document_id == doc.id).delete()
    db.query(DuplicateMatch).filter(DuplicateMatch.document_id == doc.id).delete()
    db.query(AnomalyFinding).filter(AnomalyFinding.document_id == doc.id).delete()
    db.query(AgentExecution).filter(AgentExecution.document_id == doc.id).delete()
    old_inv = db.query(Invoice).filter(Invoice.document_id == doc.id).first()
    if old_inv:
        db.delete(old_inv)

    doc.status = "PROCESSING"
    doc.error_message = None
    db.commit()

    AuditService.log_event(
        db=db,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        action="DOCUMENT_REPROCESSING_REQUESTED",
        entity_type="DOCUMENT",
        entity_id=doc.id
    )

    state = DocuMindState(
        document_id=doc.id,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        file_path=doc.file_path,
        file_name=doc.file_name,
        file_hash=doc.file_hash_sha256,
        mime_type=doc.mime_type,
        file_size=doc.file_size
    )
    try:
        execute_document_workflow(state)
    except Exception as e:
        doc.status = "FAILED"
        doc.error_message = str(e)
        db.commit()

    db.refresh(doc)
    _purge_raw_upload_if_enabled(db, doc, auth_ctx)
    db.refresh(doc)
    return doc


from pydantic import BaseModel


class ExtractedFieldPatch(BaseModel):
    field_value: Optional[str] = None


@router.patch("/{document_id}/fields/{field_id}")
def update_extracted_field(
    document_id: str,
    field_id: str,
    payload: ExtractedFieldPatch,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db)
):
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.organization_id == auth_ctx.organization_id
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    ef = db.query(ExtractedField).filter(
        ExtractedField.id == field_id,
        ExtractedField.document_id == doc.id
    ).first()
    if not ef:
        raise HTTPException(status_code=404, detail="Extracted field not found")

    old_val = ef.field_value
    ef.field_value = payload.field_value
    ef.is_corrected = True
    ef.corrected_by = auth_ctx.user.id
    ef.confidence = 1.0
    db.commit()
    db.refresh(ef)

    AuditService.log_event(
        db=db,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        action="EXTRACTED_FIELD_EDITED",
        entity_type="DOCUMENT",
        entity_id=doc.id,
        details={"field_name": ef.field_name, "old": old_val, "new": payload.field_value}
    )
    return {
        "id": ef.id,
        "field_name": ef.field_name,
        "field_value": ef.field_value,
        "confidence": ef.confidence,
        "source_page": ef.source_page,
        "evidence_text": ef.evidence_text,
        "is_corrected": ef.is_corrected,
    }


@router.get("/{document_id}/download")
def download_document(
    document_id: str,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db)
):
    doc = db.query(Document).filter(
        Document.id == document_id,
        Document.organization_id == auth_ctx.organization_id
    ).first()

    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    if doc.file_path and doc.file_path.startswith("purged:"):
        raise HTTPException(
            status_code=404,
            detail="Raw PDF was automatically deleted after extraction to keep hosting storage free. All extracted text, fields, line items, and totals remain saved.",
        )

    if not doc.file_path or not os.path.exists(doc.file_path):
        raise HTTPException(status_code=404, detail="Document file not found on disk")

    # Enforce strict path containment to prevent local file inclusion (LFI)
    allowed_dir = os.path.abspath(settings.UPLOAD_DIR)
    file_real_path = os.path.abspath(doc.file_path)
    if not file_real_path.startswith(allowed_dir):
        raise HTTPException(status_code=403, detail="Access denied: invalid storage path.")

    return FileResponse(
        path=doc.file_path,
        filename=doc.file_name,
        media_type=doc.mime_type
    )

