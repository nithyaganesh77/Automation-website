import os
from typing import List, Dict, Any, Optional
from decimal import Decimal
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from app.database.session import get_db
from app.models.all_models import (
    Document, Invoice, DuplicateMatch, ValidationResult, Supplier, ExportRecord, AuditLog, RevokedToken,
    SalesDocument, BusinessExpense, AcademyPaymentReceipt, StudentFeeAccount
)
from app.api.v1.academy_integration import _is_synthetic_student
from app.schemas.report import (
    DashboardMetricsOut, ExpenseTrendItem, SupplierSpendItem, ExportRequest, ExportRecordOut
)
from app.api.deps import AuthenticatedContext, get_current_user_context, get_optional_user_context
from app.services.export_engine import ExportEngine
from app.services.audit_service import AuditService
from app.core.security import create_download_token, decode_token
from app.core.config import settings

router = APIRouter(prefix="/reports", tags=["Reports & Analytics"])


@router.get("/dashboard", response_model=DashboardMetricsOut)
def get_dashboard_metrics(
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db)
):
    org_id = auth_ctx.organization_id

    # 1. High-level KPI Counts
    total_docs = db.query(func.count(Document.id)).filter(Document.organization_id == org_id).scalar() or 0
    total_invoices = db.query(func.count(Invoice.id)).filter(Invoice.organization_id == org_id).scalar() or 0
    processed_docs = db.query(func.count(Document.id)).filter(
        Document.organization_id == org_id,
        Document.status.in_(["APPROVED", "COMPLETED", "NEEDS_REVIEW"])
    ).scalar() or 0
    pending_approvals = db.query(func.count(Document.id)).filter(
        Document.organization_id == org_id,
        Document.status == "NEEDS_REVIEW"
    ).scalar() or 0
    failed_docs = db.query(func.count(Document.id)).filter(
        Document.organization_id == org_id,
        Document.status == "FAILED"
    ).scalar() or 0

    duplicate_warnings = db.query(func.count(DuplicateMatch.id)).join(Document, DuplicateMatch.document_id == Document.id).filter(
        Document.organization_id == org_id
    ).scalar() or 0

    total_val = db.query(func.sum(Invoice.grand_total)).filter(
        Invoice.organization_id == org_id
    ).scalar() or Decimal("0.00")

    # 2. Monthly Expense Trend
    invoices = db.query(Invoice).filter(Invoice.organization_id == org_id).all()
    monthly_data: Dict[str, Dict[str, Any]] = {}
    
    # Pre-populate last 6 calendar months
    now = datetime.now(timezone.utc)
    for i in range(5, -1, -1):
        m_dt = (now.replace(day=1) - timedelta(days=i*28))
        key = m_dt.strftime("%b %Y")
        monthly_data[key] = {"month": key, "total": 0.0, "tax": 0.0, "count": 0}

    for inv in invoices:
        try:
            inv_dt = datetime.strptime(str(inv.invoice_date)[:10], "%Y-%m-%d")
            key = inv_dt.strftime("%b %Y")
            if key not in monthly_data:
                monthly_data[key] = {"month": key, "total": 0.0, "tax": 0.0, "count": 0}
            monthly_data[key]["total"] += float(inv.grand_total)
            monthly_data[key]["tax"] += float(inv.total_tax)
            monthly_data[key]["count"] += 1
        except Exception:
            pass

    trend_list = list(monthly_data.values())

    # 3. Status Distribution
    status_counts = db.query(
        Document.status, func.count(Document.id)
    ).filter(Document.organization_id == org_id).group_by(Document.status).all()

    status_dist = [{"name": s[0].replace("_", " ").title(), "value": s[1]} for s in status_counts]

    # 4. Document Type Distribution
    type_counts = db.query(
        Document.document_type, func.count(Document.id)
    ).filter(Document.organization_id == org_id).group_by(Document.document_type).all()

    type_dist = [{"name": t[0], "value": t[1]} for t in type_counts]

    # 5. Recent Activity
    logs = db.query(AuditLog).filter(
        AuditLog.organization_id == org_id
    ).order_by(desc(AuditLog.created_at)).limit(8).all()

    recent_acts = [
        {
            "id": l.id,
            "action": l.action.replace("_", " ").title(),
            "entity": l.entity_type,
            "timestamp": l.created_at.strftime("%Y-%m-%d %H:%M"),
            "details": l.details
        }
        for l in logs
    ]

    return DashboardMetricsOut(
        total_documents=total_docs,
        total_invoices=total_invoices,
        processed_documents=processed_docs,
        pending_approvals=pending_approvals,
        failed_documents=failed_docs,
        duplicate_warnings=duplicate_warnings,
        total_invoice_value=total_val,
        currency="INR",
        monthly_expense_trend=trend_list,
        processing_status_distribution=status_dist,
        document_type_distribution=type_dist,
        recent_activity=recent_acts
    )


@router.get("/expenses", response_model=List[ExpenseTrendItem])
def get_expense_report(
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db)
):
    org_id = auth_ctx.organization_id
    doc_types = {
        d_id: d_type
        for d_id, d_type in db.query(Document.id, Document.document_type).filter(Document.organization_id == org_id).all()
    }
    invoices = db.query(Invoice).filter(Invoice.organization_id == org_id).all()
    grouped: Dict[str, Dict[str, Any]] = {}
    for inv in invoices:
        # Do not count Sales Invoices as expenses
        if (doc_types.get(inv.document_id) or "").lower() == "sales invoice":
            continue
        try:
            m = str(inv.invoice_date)[:7]  # YYYY-MM
            if m not in grouped:
                grouped[m] = {"month": m, "total_amount": Decimal("0.00"), "tax_amount": Decimal("0.00"), "count": 0}
            grouped[m]["total_amount"] += inv.grand_total
            grouped[m]["tax_amount"] += inv.total_tax
            grouped[m]["count"] += 1
        except Exception:
            pass

    # Include manually entered BusinessExpense rows (skip [DOC:...] rows already represented by Invoice)
    expenses = db.query(BusinessExpense).filter(BusinessExpense.organization_id == org_id).all()
    for exp in expenses:
        if exp.notes and "[DOC:" in exp.notes:
            continue
        try:
            m = str(exp.expense_date)[:7]
            if m not in grouped:
                grouped[m] = {"month": m, "total_amount": Decimal("0.00"), "tax_amount": Decimal("0.00"), "count": 0}
            grouped[m]["total_amount"] += exp.total_amount
            grouped[m]["tax_amount"] += exp.gst_amount
            grouped[m]["count"] += 1
        except Exception:
            pass

    return [
        ExpenseTrendItem(
            month=k,
            total_amount=v["total_amount"],
            tax_amount=v["tax_amount"],
            invoice_count=v["count"]
        )
        for k, v in sorted(grouped.items())
    ]


@router.get("/suppliers", response_model=List[SupplierSpendItem])
def get_supplier_spending(
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db)
):
    suppliers = db.query(Supplier).filter(Supplier.organization_id == auth_ctx.organization_id).all()
    total_spend_all = sum((s.total_spend for s in suppliers), Decimal("0.00"))

    result = []
    for s in sorted(suppliers, key=lambda x: x.total_spend, reverse=True):
        pct = (float(s.total_spend) / float(total_spend_all) * 100) if total_spend_all > 0 else 0.0
        result.append(SupplierSpendItem(
            supplier_id=s.id,
            supplier_name=s.name,
            total_spend=s.total_spend,
            invoice_count=s.invoice_count,
            percentage_of_total=round(pct, 2)
        ))
    return result


@router.post("/exports", response_model=ExportRecordOut)
def create_export(
    req: ExportRequest,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db)
):
    org_id = auth_ctx.organization_id

    # Fetch data according to export_type
    records_to_export = []
    if req.export_type in ["INVOICES", "EXPENSES"]:
        doc_types = {
            d_id: d_type
            for d_id, d_type in db.query(Document.id, Document.document_type).filter(Document.organization_id == org_id).all()
        }
        invoices = db.query(Invoice).filter(Invoice.organization_id == org_id).all()
        for inv in invoices:
            dtype = doc_types.get(inv.document_id) or "UPLOADED_INVOICE"
            if req.export_type == "EXPENSES" and dtype.lower() == "sales invoice":
                continue
            source_label = (
                "SALES_BILL" if dtype.lower() == "sales invoice"
                else "EXPENSE_BILL" if dtype.lower() in {"expense bill", "purchase invoice"}
                else "UPLOADED_INVOICE"
            )
            records_to_export.append({
                "document_number": inv.invoice_number,
                "source_type": source_label,
                "date": inv.invoice_date,
                "due_date": inv.due_date or "",
                "party_or_student_name": (inv.customer_name_raw if source_label == "SALES_BILL" else inv.supplier_name_raw) or inv.supplier_name_raw or inv.customer_name_raw or "",
                "reference_or_gstin": (inv.customer_gstin_raw if source_label == "SALES_BILL" else inv.supplier_gstin_raw) or "",
                "currency": inv.currency,
                "taxable_amount": float(inv.taxable_amount),
                "cgst": float(inv.cgst),
                "sgst": float(inv.sgst),
                "igst": float(inv.igst),
                "total_tax": float(inv.total_tax),
                "amount": float(inv.grand_total),
                "remaining_balance": 0.0,
                "status": inv.status,
            })

        sales_docs = db.query(SalesDocument).filter(SalesDocument.organization_id == org_id).order_by(desc(SalesDocument.created_at)).all()
        for sd in sales_docs:
            if sd.notes and "[DOC:" in sd.notes:
                continue  # Already included from approved Invoice above
            records_to_export.append({
                "document_number": sd.document_number,
                "source_type": sd.document_type,
                "date": sd.document_date,
                "due_date": sd.due_date or "",
                "party_or_student_name": sd.party_name,
                "reference_or_gstin": sd.party_gstin or "",
                "currency": "INR",
                "taxable_amount": float(sd.taxable_amount),
                "cgst": float(sd.cgst),
                "sgst": float(sd.sgst),
                "igst": float(sd.igst),
                "total_tax": float(sd.total_tax),
                "amount": float(sd.grand_total),
                "remaining_balance": max(0.0, float(sd.grand_total) - float(sd.amount_paid)),
                "status": sd.payment_status,
            })

        manual_expenses = db.query(BusinessExpense).filter(BusinessExpense.organization_id == org_id).order_by(desc(BusinessExpense.created_at)).all()
        for exp in manual_expenses:
            if exp.notes and "[DOC:" in exp.notes:
                continue  # Already included from approved Invoice above
            records_to_export.append({
                "document_number": exp.reference_no or exp.title[:40],
                "source_type": f"EXPENSE_{exp.category}",
                "date": exp.expense_date,
                "due_date": "",
                "party_or_student_name": exp.vendor_name or exp.title,
                "reference_or_gstin": exp.vendor_gstin or "",
                "currency": "INR",
                "taxable_amount": float(exp.amount),
                "cgst": 0.0,
                "sgst": 0.0,
                "igst": 0.0,
                "total_tax": float(exp.gst_amount),
                "amount": float(exp.total_amount),
                "remaining_balance": 0.0,
                "status": "RECORDED",
            })

        live_receipts = (
            db.query(AcademyPaymentReceipt, StudentFeeAccount)
            .join(StudentFeeAccount, StudentFeeAccount.id == AcademyPaymentReceipt.student_account_id)
            .filter(
                AcademyPaymentReceipt.organization_id == org_id,
                AcademyPaymentReceipt.is_mock == False,
            )
            .order_by(desc(AcademyPaymentReceipt.created_at))
            .all()
        )
        for rec, st in live_receipts:
            if _is_synthetic_student(st):
                continue
            rem_bal = float(rec.remaining_balance_snapshot)
            records_to_export.append({
                "document_number": rec.invoice_number,
                "source_type": rec.document_type,
                "date": rec.payment_date or rec.payment_detection_timestamp or rec.created_at.strftime("%Y-%m-%d"),
                "due_date": rec.next_payment_due_date or "",
                "party_or_student_name": f"{st.student_name} ({st.ia_admission_number})",
                "reference_or_gstin": rec.automation_event_id or rec.transaction_reference or st.ia_admission_number,
                "currency": "INR",
                "taxable_amount": float(rec.taxable_amount),
                "cgst": float(rec.cgst),
                "sgst": float(rec.sgst),
                "igst": float(rec.igst),
                "total_tax": float(rec.cgst + rec.sgst + rec.igst),
                "amount": float(rec.payment_amount),
                "remaining_balance": rem_bal,
                "status": "PAID" if rem_bal <= 0 else "PARTIAL",
            })
    elif req.export_type == "ACADEMY_PAYMENTS":
        live_receipts = (
            db.query(AcademyPaymentReceipt, StudentFeeAccount)
            .join(StudentFeeAccount, StudentFeeAccount.id == AcademyPaymentReceipt.student_account_id)
            .filter(
                AcademyPaymentReceipt.organization_id == org_id,
                AcademyPaymentReceipt.is_mock == False,
            )
            .order_by(desc(AcademyPaymentReceipt.created_at))
            .all()
        )
        for rec, st in live_receipts:
            if _is_synthetic_student(st):
                continue
            rem_bal = float(rec.remaining_balance_snapshot)
            records_to_export.append({
                "document_number": rec.invoice_number,
                "document_type": rec.document_type,
                "student_name": st.student_name,
                "admission_number": st.ia_admission_number,
                "class_board": st.class_board,
                "academic_year": rec.academic_year or st.academic_year or "",
                "agreed_fee": float(st.total_agreed_fee),
                "previously_paid": float(rec.previously_paid_snapshot or 0),
                "payment_amount": float(rec.payment_amount),
                "cumulative_paid": float(rec.total_paid_snapshot),
                "remaining_balance": rem_bal,
                "payment_status": "Fully Paid" if rem_bal <= 0 else "Partially Paid",
                "timestamp": rec.payment_detection_timestamp or rec.payment_date or rec.created_at.strftime("%Y-%m-%d %H:%M"),
            })
    elif req.export_type == "SUPPLIERS":
        suppliers = db.query(Supplier).filter(Supplier.organization_id == org_id).all()
        for s in suppliers:
            records_to_export.append({
                "supplier_name": s.name,
                "gstin": s.gstin,
                "city": s.city,
                "state": s.state,
                "total_spend": float(s.total_spend),
                "invoice_count": s.invoice_count
            })

    # Generate File
    if req.format == "CSV":
        file_path, count = ExportEngine.generate_csv_report(records_to_export, req.export_type, org_id)
    else:
        file_path, count = ExportEngine.generate_excel_report(records_to_export, req.export_type, org_id)

    export_rec = ExportRecord(
        organization_id=org_id,
        user_id=auth_ctx.user.id,
        export_type=req.export_type,
        format=req.format,
        file_path=file_path,
        record_count=count,
        filters=req.filters or {}
    )
    db.add(export_rec)
    db.commit()
    db.refresh(export_rec)

    AuditService.log_event(
        db=db,
        organization_id=org_id,
        user_id=auth_ctx.user.id,
        action="EXPORT_GENERATED",
        entity_type="EXPORT",
        entity_id=export_rec.id,
        details={"type": req.export_type, "format": req.format, "record_count": count}
    )

    return export_rec


@router.post("/exports/{export_id}/token")
def create_export_download_token(
    export_id: str,
    auth_ctx: AuthenticatedContext = Depends(get_current_user_context),
    db: Session = Depends(get_db)
):
    """
    Issue a short-lived (60-second) single-use cryptographically signed download token
    for secure CSV/Excel export downloads.
    """
    rec = db.query(ExportRecord).filter(
        ExportRecord.id == export_id,
        ExportRecord.organization_id == auth_ctx.organization_id
    ).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Export record not found.")

    token = create_download_token(
        export_id=export_id,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        expires_seconds=60
    )
    return {
        "download_token": token,
        "expires_in": 60,
        "download_url": f"/api/v1/reports/exports/{export_id}/download?token={token}"
    }


@router.get("/exports/{export_id}/download")
def download_export_file(
    export_id: str,
    token: Optional[str] = Query(None),
    auth_ctx: Optional[AuthenticatedContext] = Depends(get_optional_user_context),
    db: Session = Depends(get_db)
):
    """
    Download export file with either a 60-second single-use signed token or Bearer authorization.
    Tokens are strictly one-time use (burned upon consumption).
    """
    target_org_id = None

    if token:
        payload = decode_token(token)
        if not payload or payload.get("type") != "download_token":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired download token."
            )
        if payload.get("export_id") != export_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Download token does not match requested export."
            )
        
        # Enforce single-use token consumption via JTI revocation
        jti = payload.get("jti")
        if jti:
            revoked = db.query(RevokedToken).filter(RevokedToken.jti == jti).first()
            if revoked:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Download token has already been consumed or revoked."
                )
            exp_ts = payload.get("exp")
            exp_dt = datetime.fromtimestamp(exp_ts, tz=timezone.utc) if exp_ts else None
            db.add(RevokedToken(jti=jti, token_type="download_token", expires_at=exp_dt))
            db.commit()

        target_org_id = payload.get("org_id")
    elif auth_ctx:
        target_org_id = auth_ctx.organization_id
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a valid Bearer token or signed download token."
        )

    rec = db.query(ExportRecord).filter(
        ExportRecord.id == export_id,
        ExportRecord.organization_id == target_org_id
    ).first()

    if not rec or not os.path.exists(rec.file_path):
        raise HTTPException(status_code=404, detail="Export file not found.")

    # Prevent local file inclusion (LFI) & path traversal
    file_real_path = os.path.abspath(rec.file_path)
    allowed_storage = os.path.abspath("storage")
    allowed_upload = os.path.abspath(settings.UPLOAD_DIR)
    if not (file_real_path.startswith(allowed_storage) or file_real_path.startswith(allowed_upload)):
        raise HTTPException(status_code=403, detail="Access denied: invalid storage path.")

    filename = os.path.basename(rec.file_path)
    media_type = "text/csv" if rec.format == "CSV" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return FileResponse(path=rec.file_path, filename=filename, media_type=media_type)

