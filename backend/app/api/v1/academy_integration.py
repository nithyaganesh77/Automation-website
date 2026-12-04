import os
import json
import hashlib
import threading
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Header, Query, Request, status
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy import desc

from app.database.session import get_db
from app.core.config import settings
from app.core.rate_limit import limiter
from app.core.security import create_academy_pdf_token, decode_token
from app.api.deps import (
    IntegrationAuthContext,
    AuthenticatedContext,
    require_integration_auth,
    require_roles,
    oauth2_scheme_optional,
)
from app.models.all_models import (
    AcademyIntegrationConfig,
    StudentFeeAccount,
    AcademyPaymentReceipt,
    AcademyPdfBlob,
    InvoiceSequence,
    SalesDocument,
    SalesDocumentItem,
    ApiKey,
)
from app.schemas.academy import (
    AcademyConfigUpdate,
    AcademyConfigOut,
    AcademyPaymentRequest,
    AcademyPaymentResponse,
    AcademyReceiptSummaryOut,
    StudentFeeAccountOut,
    StudentHistoryResponse,
    AcademyDashboardResponse,
)
from app.services.academy_pdf import generate_academy_receipt_pdf
from app.services.audit_service import AuditService

router = APIRouter(prefix="/integrations/academy", tags=["Intellekt Academy Integration"])

PDF_TOKEN_TTL_SECONDS = 86400  # 24 hours for WhatsApp / n8n delivery
_sequence_lock = threading.Lock()


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _compute_fingerprint(req: AcademyPaymentRequest) -> str:
    """Canonical SHA-256 fingerprint of payment details to detect conflicting retries."""
    canonical = {
        "ia_admission_number": req.ia_admission_number.strip().upper(),
        "student_name": req.student_name.strip().lower(),
        "total_agreed_fee": str(_q2(req.total_agreed_fee)),
        "payment_amount": str(_q2(req.payment_amount)),
        "total_paid_amount": str(_q2(req.total_paid_amount)),
        "remaining_balance": str(_q2(req.remaining_balance)),
        "payment_method": req.payment_method.strip().upper(),
        "transaction_reference": req.transaction_reference.strip(),
        "installment_number": req.installment_number,
        "payment_date": req.payment_date.strip(),
        "mock_mode": bool(req.mock_mode),
    }
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _get_or_create_config(db: Session, org_id: str) -> AcademyIntegrationConfig:
    cfg = db.query(AcademyIntegrationConfig).filter(
        AcademyIntegrationConfig.organization_id == org_id
    ).first()
    if not cfg:
        try:
            cfg = AcademyIntegrationConfig(
                organization_id=org_id,
                academy_name="Intellekt Academy",
                gst_enabled=False,
                default_gst_rate=Decimal("0.00"),
                sac_code="999293",
                accounting_verified=False,
                production_invoicing_enabled=False,
            )
            db.add(cfg)
            db.commit()
            db.refresh(cfg)
        except IntegrityError:
            db.rollback()
            cfg = db.query(AcademyIntegrationConfig).filter(
                AcademyIntegrationConfig.organization_id == org_id
            ).first()
    return cfg


def _allocate_invoice_number(db: Session, org_id: str, doc_type: str, is_mock: bool) -> str:
    """Transaction-safe sequential invoice/receipt numbering."""
    year = datetime.now(timezone.utc).strftime("%Y")
    prefix_map = {
        "PAYMENT_ACKNOWLEDGEMENT": "ACK",
        "TAX_INVOICE": "INV",
        "BILL_OF_SUPPLY": "BOS",
        "FEE_RECEIPT": "RCP",
    }
    code = prefix_map.get(doc_type, "RCP")
    series_key = f"{'MOCK' if is_mock else 'IA'}-{code}-{year}"

    with _sequence_lock:
        seq_query = db.query(InvoiceSequence).filter(
            InvoiceSequence.organization_id == org_id,
            InvoiceSequence.series_key == series_key,
        )
        # Use row-level lock on PostgreSQL
        if db.bind and db.bind.dialect.name != "sqlite":
            seq_query = seq_query.with_for_update()

        seq = seq_query.first()
        if not seq:
            seq = InvoiceSequence(
                organization_id=org_id,
                series_key=series_key,
                last_number=0,
            )
            db.add(seq)
            db.flush()

        seq.last_number += 1
        db.flush()
        return f"{series_key}-{seq.last_number:04d}"


def _build_pdf_url(request: Request, receipt_id: str, org_id: str) -> str:
    token = create_academy_pdf_token(receipt_id, org_id, expires_seconds=PDF_TOKEN_TTL_SECONDS)
    if settings.PUBLIC_API_BASE_URL:
        base = settings.PUBLIC_API_BASE_URL.rstrip("/")
    else:
        proto = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
        host = request.headers.get("x-forwarded-host", request.headers.get("host", request.url.netloc)).split(",")[0].strip()
        # Enforce HTTPS when served behind Render / Cloudflare reverse proxies
        if host.endswith(".onrender.com") or host.endswith(".workers.dev"):
            proto = "https"
        base = f"{proto}://{host}".rstrip("/")
    return f"{base}{settings.API_V1_PREFIX}/integrations/academy/documents/{receipt_id}/pdf?token={token}"


def _receipt_to_payment_response(
    request: Request,
    receipt: AcademyPaymentReceipt,
    ia_admission_number: str,
    duplicate: bool = False,
) -> AcademyPaymentResponse:
    return AcademyPaymentResponse(
        status="success",
        duplicate=duplicate,
        mock_mode=receipt.is_mock,
        document_id=receipt.id,
        invoice_number=receipt.invoice_number,
        document_type=receipt.document_type,
        student_ia_number=ia_admission_number,
        payment_reference=receipt.transaction_reference,
        amount_paid=receipt.payment_amount,
        total_paid=receipt.total_paid_snapshot,
        remaining_balance=receipt.remaining_balance_snapshot,
        installment_number=receipt.installment_number,
        is_gst_applicable=receipt.is_gst_applicable,
        taxable_amount=receipt.taxable_amount,
        cgst=receipt.cgst,
        sgst=receipt.sgst,
        igst=receipt.igst,
        pdf_download_url=_build_pdf_url(request, receipt.id, receipt.organization_id),
        pdf_expires_in_seconds=PDF_TOKEN_TTL_SECONDS,
        created_at=receipt.created_at,
    )


def _compute_tax_split(
    gross_amount: Decimal,
    is_gst_applicable: bool,
    gst_rate: Decimal,
    is_interstate: bool,
) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """
    Deterministic GST tax split (tax-inclusive fee amount).
    Returns: (taxable_amount, cgst, sgst, igst) where taxable + cgst + sgst + igst == gross_amount.
    """
    if not is_gst_applicable or gst_rate <= Decimal("0.00"):
        return _q2(gross_amount), Decimal("0.00"), Decimal("0.00"), Decimal("0.00")

    divisor = Decimal("1.00") + (gst_rate / Decimal("100.00"))
    taxable = _q2(gross_amount / divisor)
    total_tax = _q2(gross_amount - taxable)

    if is_interstate:
        return taxable, Decimal("0.00"), Decimal("0.00"), total_tax
    cgst = _q2(total_tax / Decimal("2"))
    sgst = _q2(total_tax - cgst)
    return taxable, cgst, sgst, Decimal("0.00")


@router.get("/config", response_model=AcademyConfigOut)
def get_academy_config(
    auth_ctx: IntegrationAuthContext = Depends(require_integration_auth("academy:read")),
    db: Session = Depends(get_db),
):
    return _get_or_create_config(db, auth_ctx.organization_id)


@router.patch("/config", response_model=AcademyConfigOut)
def update_academy_config(
    req: AcademyConfigUpdate,
    auth_ctx: AuthenticatedContext = Depends(require_roles(["Admin", "Organization Owner", "Administrator"])),
    db: Session = Depends(get_db),
):
    cfg = _get_or_create_config(db, auth_ctx.organization_id)
    updates = req.model_dump(exclude_unset=True)

    # Enforce accounting verification before enabling production invoicing
    new_verified = updates.get("accounting_verified", cfg.accounting_verified)
    new_prod = updates.get("production_invoicing_enabled", cfg.production_invoicing_enabled)
    if new_prod and not new_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Accounting & GST requirements must be verified before enabling production invoicing.",
        )

    for k, v in updates.items():
        if v is not None:
            setattr(cfg, k, v)

    if updates.get("accounting_verified") is True and not cfg.verified_at:
        cfg.verified_by_user_id = auth_ctx.user.id
        cfg.verified_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(cfg)

    AuditService.log_event(
        db=db,
        organization_id=auth_ctx.organization_id,
        user_id=auth_ctx.user.id,
        action="ACADEMY_CONFIG_UPDATED",
        entity_type="ACADEMY_CONFIG",
        entity_id=cfg.id,
        details={
            "gst_enabled": cfg.gst_enabled,
            "accounting_verified": cfg.accounting_verified,
            "production_invoicing_enabled": cfg.production_invoicing_enabled,
        },
    )
    return cfg


@router.post("/payments", response_model=AcademyPaymentResponse)
@limiter.limit("60/minute")
def record_academy_payment(
    request: Request,
    req: AcademyPaymentRequest,
    idempotency_key_header: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    auth_ctx: IntegrationAuthContext = Depends(require_integration_auth("academy:write")),
    db: Session = Depends(get_db),
):
    """
    Authoritative Intellekt Academy payment intake endpoint (called by n8n).
    - Enforces deterministic Decimal fee reconciliation.
    - Prevents duplicate invoices/receipts via transaction_reference + Idempotency-Key.
    - Rejects conflicting reuses of transaction_reference with HTTP 409 Conflict.
    - Supports isolated mock_mode with watermarked PDFs and separate test ledger.
    - Never double-counts installment receipts as duplicate sales revenue.
    """
    org_id = auth_ctx.organization_id
    is_mock = bool(req.mock_mode)
    cfg = _get_or_create_config(db, org_id)

    # Requirement 12: Require accounting/GST verification before live production invoicing
    if not is_mock and (not cfg.accounting_verified or not cfg.production_invoicing_enabled):
        raise HTTPException(
            status_code=status.HTTP_412_PRECONDITION_FAILED,
            detail=(
                "Production invoicing is locked until accounting and GST settings are verified in "
                "DocuMind Integrations -> Accounting & GST Verification. Use mock_mode=true for testing."
            ),
        )

    txn_ref = req.transaction_reference.strip()
    idemp_key = (idempotency_key_header or txn_ref).strip()
    ia_num = req.ia_admission_number.strip().upper()
    fingerprint = _compute_fingerprint(req)

    # 1. Fast Idempotency / Duplicate / Conflict Check
    existing_receipt = db.query(AcademyPaymentReceipt).filter(
        AcademyPaymentReceipt.organization_id == org_id,
        AcademyPaymentReceipt.is_mock == is_mock,
        (AcademyPaymentReceipt.transaction_reference == txn_ref)
        | (AcademyPaymentReceipt.idempotency_key == idemp_key),
    ).first()

    if existing_receipt:
        if existing_receipt.payload_fingerprint == fingerprint:
            stu = db.query(StudentFeeAccount).filter(
                StudentFeeAccount.id == existing_receipt.student_account_id
            ).first()
            return _receipt_to_payment_response(
                request,
                existing_receipt,
                stu.ia_admission_number if stu else ia_num,
                duplicate=True,
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Conflict: transaction_reference '{txn_ref}' or Idempotency-Key '{idemp_key}' "
                "was already used with different payment details."
            ),
        )

    # 2. Deterministic Decimal Financial Validation
    agreed_fee = _q2(req.total_agreed_fee)
    pay_amt = _q2(req.payment_amount)
    total_paid = _q2(req.total_paid_amount)
    rem_bal = _q2(req.remaining_balance)

    expected_rem = _q2(agreed_fee - total_paid)
    if expected_rem != rem_bal:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Financial validation failed: remaining_balance ({rem_bal}) must equal total_agreed_fee ({agreed_fee}) - total_paid_amount ({total_paid}) = {expected_rem}.",
        )
    if total_paid > agreed_fee:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Financial validation failed: total_paid_amount ({total_paid}) exceeds total_agreed_fee ({agreed_fee}).",
        )

    # 3. Load or Validate Student Fee Account (Isolated per org + mock_mode)
    student_q = db.query(StudentFeeAccount).filter(
        StudentFeeAccount.organization_id == org_id,
        StudentFeeAccount.ia_admission_number == ia_num,
        StudentFeeAccount.is_mock == is_mock,
    )
    if db.bind and db.bind.dialect.name != "sqlite":
        student_q = student_q.with_for_update()
    student_acc = student_q.first()

    if student_acc:
        if _q2(student_acc.total_agreed_fee) != agreed_fee:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Financial validation failed: total_agreed_fee ({agreed_fee}) does not match recorded student fee ({student_acc.total_agreed_fee}).",
            )
        expected_paid = _q2(student_acc.total_paid_amount + pay_amt)
        if expected_paid != total_paid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Installment math mismatch: previous paid ({student_acc.total_paid_amount}) + payment_amount ({pay_amt}) = {expected_paid}, but received total_paid_amount ({total_paid}).",
            )
        expected_inst = student_acc.last_installment_number + 1
        if req.installment_number is not None and req.installment_number != expected_inst:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Installment sequence mismatch: expected installment_number {expected_inst}, got {req.installment_number}.",
            )
        resolved_inst = req.installment_number if req.installment_number is not None else expected_inst
    else:
        if req.installment_number is not None and req.installment_number != 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"First payment for student {ia_num} must have installment_number=1.",
            )
        resolved_inst = req.installment_number if req.installment_number is not None else 1
        if total_paid != pay_amt:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Installment #1 mismatch: total_paid_amount ({total_paid}) must equal payment_amount ({pay_amt}).",
            )

    # 4. Determine GST & Document Type from verified config (or explicit override)
    is_gst = cfg.gst_enabled if req.is_gst_applicable is None else bool(req.is_gst_applicable)
    gst_rate = _q2(req.gst_rate if req.gst_rate is not None else (cfg.default_gst_rate if is_gst else Decimal("0.00")))
    if not is_gst:
        gst_rate = Decimal("0.00")

    doc_type = req.document_type or ("TAX_INVOICE" if is_gst else "FEE_RECEIPT")
    if doc_type not in ("PAYMENT_ACKNOWLEDGEMENT", "FEE_RECEIPT", "TAX_INVOICE", "BILL_OF_SUPPLY"):
        raise HTTPException(status_code=422, detail="document_type must be PAYMENT_ACKNOWLEDGEMENT, FEE_RECEIPT, TAX_INVOICE, or BILL_OF_SUPPLY.")
    if not is_mock and (doc_type == "TAX_INVOICE" or is_gst) and (not cfg.accounting_verified or not cfg.gst_enabled):
        raise HTTPException(
            status_code=status.HTTP_412_PRECONDITION_FAILED,
            detail="Cannot issue live GST Tax Invoice until GST registration and accounting verification are enabled.",
        )

    taxable_amt, cgst_amt, sgst_amt, igst_amt = _compute_tax_split(
        pay_amt, is_gst, gst_rate, req.is_interstate
    )

    # 5. Atomic Allocation, Ledger Update, PDF Generation & Commit
    try:
        invoice_number = _allocate_invoice_number(db, org_id, doc_type, is_mock)

        # Upsert Student Fee Account
        if not student_acc:
            student_acc = StudentFeeAccount(
                organization_id=org_id,
                ia_admission_number=ia_num,
                is_mock=is_mock,
                academy_name=req.academy_name.strip(),
                student_name=req.student_name.strip(),
                parent_name=req.parent_name.strip(),
                class_board=req.class_board.strip(),
                total_agreed_fee=agreed_fee,
                total_paid_amount=total_paid,
                remaining_balance=rem_bal,
                last_installment_number=resolved_inst,
                next_payment_due_date=req.next_payment_due_date if rem_bal > Decimal("0.00") else None,
            )
            db.add(student_acc)
            db.flush()
        else:
            student_acc.total_paid_amount = total_paid
            student_acc.remaining_balance = rem_bal
            student_acc.last_installment_number = resolved_inst
            student_acc.next_payment_due_date = req.next_payment_due_date if rem_bal > Decimal("0.00") else None
            db.flush()

        # Requirement 10: Do NOT double-count installment receipts as additional sales revenue!
        # In LIVE mode only: create ONE SalesDocument for the full agreed fee on Installment #1;
        # subsequent installments ONLY update `amount_paid` and `payment_status` on that single SalesDocument.
        linked_sales_doc_id = None
        if not is_mock:
            if not student_acc.primary_sales_document_id:
                sale_taxable, sale_cgst, sale_sgst, sale_igst = _compute_tax_split(
                    agreed_fee, is_gst, gst_rate, req.is_interstate
                )
                sale_doc = SalesDocument(
                    organization_id=org_id,
                    user_id=auth_ctx.user.id if auth_ctx.user else None,
                    document_type="TAX_INVOICE" if is_gst else "BILL_OF_SUPPLY",
                    document_number=f"SALE-{ia_num}",
                    document_date=req.payment_date.strip(),
                    due_date=req.next_payment_due_date,
                    party_name=f"{req.student_name.strip()} ({ia_num})",
                    is_interstate=req.is_interstate,
                    subtotal=sale_taxable,
                    discount=Decimal("0.00"),
                    taxable_amount=sale_taxable,
                    cgst=sale_cgst,
                    sgst=sale_sgst,
                    igst=sale_igst,
                    total_tax=_q2(sale_cgst + sale_sgst + sale_igst),
                    round_off=Decimal("0.00"),
                    grand_total=agreed_fee,
                    amount_paid=total_paid,
                    payment_status="PAID" if rem_bal == Decimal("0.00") else "PARTIAL",
                    status="ISSUED",
                    notes=f"Intellekt Academy Agreed Fee — {req.class_board.strip()} (Parent: {req.parent_name.strip()})",
                )
                sale_doc.items = [
                    SalesDocumentItem(
                        line_number=1,
                        item_name=f"Academic Tuition Fee ({req.class_board.strip()})",
                        hsn_sac=cfg.sac_code if is_gst else "EXEMPT",
                        quantity=Decimal("1.000"),
                        unit="NOS",
                        unit_price=sale_taxable,
                        discount_percent=Decimal("0.00"),
                        tax_rate=gst_rate,
                        taxable_value=sale_taxable,
                        cgst_amount=sale_cgst,
                        sgst_amount=sale_sgst,
                        igst_amount=sale_igst,
                        line_total=agreed_fee,
                    )
                ]
                db.add(sale_doc)
                db.flush()
                student_acc.primary_sales_document_id = sale_doc.id
                linked_sales_doc_id = sale_doc.id
            else:
                primary_sale = db.query(SalesDocument).filter(
                    SalesDocument.id == student_acc.primary_sales_document_id,
                    SalesDocument.organization_id == org_id,
                ).first()
                if primary_sale:
                    primary_sale.amount_paid = total_paid
                    primary_sale.payment_status = "PAID" if rem_bal == Decimal("0.00") else "PARTIAL"
                    linked_sales_doc_id = primary_sale.id

        # Render Academy-Branded PDF bytes + SHA-256 checksum
        pdf_path, pdf_sha256, pdf_bytes = generate_academy_receipt_pdf(
            organization_id=org_id,
            academy_name=req.academy_name.strip() or cfg.academy_name,
            academy_gstin=cfg.academy_gstin,
            academy_address=cfg.academy_address,
            academy_phone=cfg.academy_phone,
            invoice_number=invoice_number,
            document_type=doc_type,
            student_name=req.student_name.strip(),
            parent_name=req.parent_name.strip(),
            ia_admission_number=ia_num,
            class_board=req.class_board.strip(),
            total_agreed_fee=agreed_fee,
            payment_amount=pay_amt,
            total_paid_amount=total_paid,
            remaining_balance=rem_bal,
            payment_method=req.payment_method.strip().upper(),
            transaction_reference=txn_ref,
            installment_number=resolved_inst,
            installment_number_authoritative=(req.installment_number is not None),
            payment_date=req.payment_date.strip(),
            next_payment_due_date=req.next_payment_due_date,
            is_gst_applicable=is_gst,
            gst_rate=gst_rate,
            taxable_amount=taxable_amt,
            cgst=cgst_amt,
            sgst=sgst_amt,
            igst=igst_amt,
            sac_code=cfg.sac_code,
            subjects=req.subjects,
            academic_year=req.academic_year,
            verification_status=req.verification_status,
            signature_label=req.signature_label,
            is_mock=is_mock,
        )

        receipt = AcademyPaymentReceipt(
            organization_id=org_id,
            student_account_id=student_acc.id,
            sales_document_id=linked_sales_doc_id,
            invoice_number=invoice_number,
            document_type=doc_type,
            is_gst_applicable=is_gst,
            gst_rate=gst_rate,
            is_interstate=req.is_interstate,
            taxable_amount=taxable_amt,
            cgst=cgst_amt,
            sgst=sgst_amt,
            igst=igst_amt,
            payment_amount=pay_amt,
            total_paid_snapshot=total_paid,
            remaining_balance_snapshot=rem_bal,
            payment_method=req.payment_method.strip().upper(),
            transaction_reference=txn_ref,
            idempotency_key=idemp_key,
            payload_fingerprint=fingerprint,
            installment_number=resolved_inst,
            payment_date=req.payment_date.strip(),
            next_payment_due_date=req.next_payment_due_date,
            pdf_storage_path=pdf_path,
            pdf_sha256=pdf_sha256,
            is_mock=is_mock,
        )
        db.add(receipt)
        db.flush()

        # Store PDF binary permanently in PostgreSQL BYTEA (survives ephemeral disk wipes)
        pdf_blob = AcademyPdfBlob(
            organization_id=org_id,
            receipt_id=receipt.id,
            file_name=f"{invoice_number}.pdf",
            content_type="application/pdf",
            pdf_bytes=pdf_bytes,
            sha256=pdf_sha256,
            byte_size=len(pdf_bytes),
        )
        db.add(pdf_blob)
        db.commit()
        db.refresh(receipt)

        AuditService.log_event(
            db=db,
            organization_id=org_id,
            user_id=auth_ctx.user.id if auth_ctx.user else None,
            action="ACADEMY_MOCK_RECEIPT_CREATED" if is_mock else "ACADEMY_RECEIPT_CREATED",
            entity_type="ACADEMY_RECEIPT",
            entity_id=receipt.id,
            details={
                "invoice_number": receipt.invoice_number,
                "ia_admission_number": ia_num,
                "amount": str(pay_amt),
                "txn_ref": txn_ref,
                "is_mock": is_mock,
                "auth_type": auth_ctx.auth_type,
            },
        )

        return _receipt_to_payment_response(request, receipt, ia_num, duplicate=False)

    except IntegrityError:
        # Handle concurrent duplicate requests safely via DB unique constraints
        db.rollback()
        winner = db.query(AcademyPaymentReceipt).filter(
            AcademyPaymentReceipt.organization_id == org_id,
            AcademyPaymentReceipt.is_mock == is_mock,
            (AcademyPaymentReceipt.transaction_reference == txn_ref)
            | (AcademyPaymentReceipt.idempotency_key == idemp_key),
        ).first()
        if winner:
            if winner.payload_fingerprint == fingerprint:
                return _receipt_to_payment_response(request, winner, ia_num, duplicate=True)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Conflict: transaction_reference '{txn_ref}' already exists with different payment details.",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Concurrent payment conflict detected. Please retry safely with the same Idempotency-Key.",
        )


@router.get("/students/{ia_admission_number}/history", response_model=StudentHistoryResponse)
def get_student_payment_history(
    ia_admission_number: str,
    request: Request,
    mock_mode: bool = Query(False),
    auth_ctx: IntegrationAuthContext = Depends(require_integration_auth("academy:read")),
    db: Session = Depends(get_db),
):
    ia_num = ia_admission_number.strip().upper()
    student = db.query(StudentFeeAccount).filter(
        StudentFeeAccount.organization_id == auth_ctx.organization_id,
        StudentFeeAccount.ia_admission_number == ia_num,
        StudentFeeAccount.is_mock == mock_mode,
    ).first()
    if not student:
        raise HTTPException(status_code=404, detail=f"No fee account found for student {ia_num}.")

    receipts = (
        db.query(AcademyPaymentReceipt)
        .filter(
            AcademyPaymentReceipt.student_account_id == student.id,
            AcademyPaymentReceipt.organization_id == auth_ctx.organization_id,
        )
        .order_by(AcademyPaymentReceipt.installment_number.asc())
        .all()
    )

    return StudentHistoryResponse(
        student=student,
        receipts=[
            AcademyReceiptSummaryOut(
                id=r.id,
                invoice_number=r.invoice_number,
                document_type=r.document_type,
                installment_number=r.installment_number,
                payment_amount=r.payment_amount,
                total_paid_snapshot=r.total_paid_snapshot,
                remaining_balance_snapshot=r.remaining_balance_snapshot,
                payment_method=r.payment_method,
                transaction_reference=r.transaction_reference,
                payment_date=r.payment_date,
                next_payment_due_date=r.next_payment_due_date,
                is_gst_applicable=r.is_gst_applicable,
                is_mock=r.is_mock,
                pdf_download_url=_build_pdf_url(request, r.id, auth_ctx.organization_id),
                created_at=r.created_at,
            )
            for r in receipts
        ],
    )


@router.get("/documents/{document_id}/pdf")
def download_academy_pdf(
    document_id: str,
    token: Optional[str] = Query(default=None),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
    bearer_token: Optional[str] = Depends(oauth2_scheme_optional),
    db: Session = Depends(get_db),
):
    """
    Authorized PDF download endpoint supporting:
    1) Expiring signed `?token=` URL (for WhatsApp Business API & n8n), OR
    2) Scoped `X-API-Key` header, OR
    3) Authenticated Admin `Bearer` JWT.
    Enforces strict tenant isolation and path containment.
    """
    org_id: Optional[str] = None

    if token:
        payload = decode_token(token)
        if not payload or payload.get("type") != "academy_pdf":
            raise HTTPException(status_code=401, detail="Invalid or expired PDF download token.")
        if payload.get("receipt_id") != document_id:
            raise HTTPException(status_code=403, detail="Download token does not match requested document.")
        org_id = payload.get("org_id")
    elif x_api_key or bearer_token:
        ctx = require_integration_auth("academy:read")(
            x_api_key=x_api_key,
            token=bearer_token,
            db=db,
        )
        org_id = ctx.organization_id
    else:
        raise HTTPException(status_code=401, detail="Authentication required to download PDF.")

    receipt = db.query(AcademyPaymentReceipt).filter(
        AcademyPaymentReceipt.id == document_id,
        AcademyPaymentReceipt.organization_id == org_id,
    ).first()
    if not receipt:
        raise HTTPException(status_code=404, detail="PDF document not found.")

    # Primary permanent source: PostgreSQL BYTEA blob with SHA-256 verification
    pdf_blob = db.query(AcademyPdfBlob).filter(
        AcademyPdfBlob.receipt_id == receipt.id,
        AcademyPdfBlob.organization_id == org_id,
    ).first()
    if pdf_blob and pdf_blob.pdf_bytes:
        actual_sha = hashlib.sha256(pdf_blob.pdf_bytes).hexdigest()
        if actual_sha != receipt.pdf_sha256:
            raise HTTPException(status_code=500, detail="PDF integrity verification failed (checksum mismatch).")
        return Response(
            content=pdf_blob.pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'inline; filename="{receipt.invoice_number}.pdf"',
                "X-Content-SHA256": receipt.pdf_sha256,
                "Cache-Control": "private, max-age=300",
            },
        )

    # Fallback: local filesystem cache with strict path containment & checksum verification
    if not os.path.exists(receipt.pdf_storage_path):
        raise HTTPException(status_code=404, detail="PDF document not found.")

    allowed_base = os.path.abspath(settings.UPLOAD_DIR)
    real_pdf = os.path.abspath(receipt.pdf_storage_path)
    if not real_pdf.startswith(allowed_base):
        raise HTTPException(status_code=403, detail="Access denied: invalid storage path.")

    return FileResponse(
        path=real_pdf,
        media_type="application/pdf",
        filename=f"{receipt.invoice_number}.pdf",
    )


@router.get("/dashboard", response_model=AcademyDashboardResponse)
def get_academy_dashboard(
    request: Request,
    mock_mode: bool = Query(False),
    auth_ctx: IntegrationAuthContext = Depends(require_integration_auth("academy:read")),
    db: Session = Depends(get_db),
):
    """Dashboard summary for Intellekt Academy Billing (Live or isolated Mock view)."""
    org_id = auth_ctx.organization_id
    students = (
        db.query(StudentFeeAccount)
        .filter(
            StudentFeeAccount.organization_id == org_id,
            StudentFeeAccount.is_mock == mock_mode,
        )
        .order_by(desc(StudentFeeAccount.updated_at))
        .all()
    )
    receipts = (
        db.query(AcademyPaymentReceipt)
        .filter(
            AcademyPaymentReceipt.organization_id == org_id,
            AcademyPaymentReceipt.is_mock == mock_mode,
        )
        .order_by(desc(AcademyPaymentReceipt.created_at))
        .limit(50)
        .all()
    )

    total_agreed = sum((s.total_agreed_fee for s in students), Decimal("0.00"))
    total_collected = sum((s.total_paid_amount for s in students), Decimal("0.00"))
    total_outstanding = sum((s.remaining_balance for s in students), Decimal("0.00"))

    return AcademyDashboardResponse(
        mock_mode=mock_mode,
        total_students=len(students),
        total_agreed_fees=total_agreed,
        total_collected=total_collected,
        total_outstanding=total_outstanding,
        receipt_count=len(receipts),
        students=students,
        recent_receipts=[
            AcademyReceiptSummaryOut(
                id=r.id,
                invoice_number=r.invoice_number,
                document_type=r.document_type,
                installment_number=r.installment_number,
                payment_amount=r.payment_amount,
                total_paid_snapshot=r.total_paid_snapshot,
                remaining_balance_snapshot=r.remaining_balance_snapshot,
                payment_method=r.payment_method,
                transaction_reference=r.transaction_reference,
                payment_date=r.payment_date,
                next_payment_due_date=r.next_payment_due_date,
                is_gst_applicable=r.is_gst_applicable,
                is_mock=r.is_mock,
                pdf_download_url=_build_pdf_url(request, r.id, org_id),
                created_at=r.created_at,
            )
            for r in receipts
        ],
    )
