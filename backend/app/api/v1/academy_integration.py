import os
import re
import json
import hashlib
import threading
from datetime import datetime, timezone, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Header, Query, Request, status
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy import desc, or_

from app.database.session import get_db
from app.core.config import settings
from app.core.logging import logger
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
)
from app.schemas.academy import (
    AcademyConfigUpdate,
    AcademyConfigOut,
    AcademyPaymentRequest,
    AcademyPaymentResponse,
    AcademyReceiptSummaryOut,
    StudentHistoryResponse,
    AcademyDashboardResponse,
    AcademyRetentionPurgeRequest,
    AcademyRetentionPurgeResponse,
)
from app.services.academy_pdf import generate_academy_receipt_pdf
from app.services.audit_service import AuditService

router = APIRouter(prefix="/integrations/academy", tags=["Intellekt Academy Integration"])

PDF_TOKEN_TTL_SECONDS = 86400  # 24 hours for authenticated delivery
_sequence_lock = threading.Lock()
ALLOWED_DOC_TYPES = ("PAYMENT_ACKNOWLEDGEMENT", "FEE_RECEIPT", "TAX_INVOICE", "BILL_OF_SUPPLY", "TEST_RECEIPT")
OFFICIAL_RECEIPT_TYPES = ("FEE_RECEIPT", "TAX_INVOICE", "BILL_OF_SUPPLY")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _mask_pii(val: Optional[str]) -> str:
    """Mask sensitive student/parent/event identifiers before writing application or audit logs."""
    if not val:
        return "***"
    s = val.strip()
    if len(s) <= 4:
        return "*" * len(s)
    return f"{s[:2]}***{s[-2:]}"


def _compute_fingerprint(
    req: AcademyPaymentRequest,
    ia_num: str,
    doc_type: str,
    is_mock: bool,
) -> str:
    """Canonical SHA-256 fingerprint of payment/event details to detect conflicting retries."""
    canonical = {
        "ia_admission_number": ia_num,
        "roll_number": (req.roll_number or ia_num).strip().upper(),
        "student_name": req.student_name.strip().lower(),
        "total_agreed_fee": str(_q2(req.total_agreed_fee)),
        "previously_paid_amount": str(_q2(req.previously_paid_amount)) if req.previously_paid_amount is not None else None,
        "payment_amount": str(_q2(req.payment_amount)),
        "total_paid_amount": str(_q2(req.total_paid_amount)),
        "remaining_balance": str(_q2(req.remaining_balance)),
        "payment_method": req.payment_method.strip().upper() if req.payment_method else None,
        "transaction_reference": req.transaction_reference.strip() if req.transaction_reference else None,
        "automation_event_id": req.automation_event_id.strip() if req.automation_event_id else None,
        "installment_number": req.installment_number,
        "payment_date": req.payment_date.strip() if req.payment_date else None,
        "payment_detection_timestamp": req.payment_detection_timestamp.strip() if req.payment_detection_timestamp else None,
        "document_type": doc_type,
        "mock_mode": is_mock,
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
                acknowledgement_verified=False,
                production_acknowledgements_enabled=False,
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


def _allocate_invoice_number(
    db: Session,
    org_id: str,
    doc_type: str,
    is_mock: bool,
    admission_number: Optional[str] = None,
    installment_number: Optional[int] = None,
) -> str:
    """
    Transaction-safe sequential / student-based numbering.
    For PAYMENT_ACKNOWLEDGEMENT: '<admission_number> payment' (or 'MOCK-<admission_number> payment'),
    appending ' 2', ' 3', ... for subsequent installments / uniqueness.
    """
    if doc_type == "PAYMENT_ACKNOWLEDGEMENT" and admission_number:
        clean_adm = re.sub(r"[^A-Za-z0-9._-]+", "", admission_number.strip()) or "STUDENT"
        prefix = "MOCK-" if is_mock else ""
        base_num = f"{prefix}{clean_adm} payment"
        with _sequence_lock:
            exists = (
                db.query(AcademyPaymentReceipt.id)
                .filter(
                    AcademyPaymentReceipt.organization_id == org_id,
                    AcademyPaymentReceipt.invoice_number == base_num,
                )
                .first()
            )
            if not exists:
                return base_num
            suffix = max(2, installment_number or 2)
            while True:
                candidate = f"{base_num} {suffix}"
                exists = (
                    db.query(AcademyPaymentReceipt.id)
                    .filter(
                        AcademyPaymentReceipt.organization_id == org_id,
                        AcademyPaymentReceipt.invoice_number == candidate,
                    )
                    .first()
                )
                if not exists:
                    return candidate
                suffix += 1

    year = datetime.now(timezone.utc).strftime("%Y")
    prefix_map = {
        "PAYMENT_ACKNOWLEDGEMENT": "ACK",
        "TAX_INVOICE": "INV",
        "BILL_OF_SUPPLY": "BOS",
        "FEE_RECEIPT": "RCP",
        "TEST_RECEIPT": "TST",
    }
    code = prefix_map.get(doc_type, "RCP")
    series_key = f"{'MOCK' if is_mock else 'IA'}-{code}-{year}"

    with _sequence_lock:
        seq_query = db.query(InvoiceSequence).filter(
            InvoiceSequence.organization_id == org_id,
            InvoiceSequence.series_key == series_key,
        )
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
        if host.endswith(".onrender.com") or host.endswith(".workers.dev"):
            proto = "https"
        base = f"{proto}://{host}".rstrip("/")
    return f"{base}{settings.API_V1_PREFIX}/integrations/academy/documents/{receipt_id}/pdf?token={token}"


def _receipt_to_payment_response(
    request: Request,
    receipt: AcademyPaymentReceipt,
    ia_admission_number: str,
    roll_number: Optional[str] = None,
    duplicate: bool = False,
) -> AcademyPaymentResponse:
    return AcademyPaymentResponse(
        status="success",
        duplicate=duplicate,
        mock_mode=receipt.is_mock,
        document_id=receipt.id,
        invoice_number=receipt.invoice_number,
        receipt_number=receipt.invoice_number,
        document_type=receipt.document_type,
        student_ia_number=ia_admission_number,
        roll_number=roll_number or ia_admission_number,
        payment_reference=receipt.transaction_reference,
        automation_event_id=receipt.automation_event_id,
        previously_paid_amount=receipt.previously_paid_snapshot,
        amount_paid=receipt.payment_amount,
        total_paid=receipt.total_paid_snapshot,
        remaining_balance=receipt.remaining_balance_snapshot,
        installment_number=receipt.installment_number,
        verification_status=receipt.verification_status,
        payment_detection_timestamp=receipt.payment_detection_timestamp,
        is_gst_applicable=receipt.is_gst_applicable,
        taxable_amount=receipt.taxable_amount,
        cgst=receipt.cgst,
        sgst=receipt.sgst,
        igst=receipt.igst,
        pdf_download_url=_build_pdf_url(request, receipt.id, receipt.organization_id),
        pdf_expires_in_seconds=PDF_TOKEN_TTL_SECONDS,
        created_at=receipt.created_at,
    )


def _receipt_to_summary_out(request: Request, r: AcademyPaymentReceipt, org_id: str) -> AcademyReceiptSummaryOut:
    stu = r.student_account
    return AcademyReceiptSummaryOut(
        id=r.id,
        invoice_number=r.invoice_number,
        receipt_number=r.invoice_number,
        document_type=r.document_type,
        student_name=stu.student_name if stu else None,
        student_ia_number=(stu.roll_number or stu.ia_admission_number) if stu else None,
        installment_number=r.installment_number,
        previously_paid_amount=r.previously_paid_snapshot,
        payment_amount=r.payment_amount,
        total_paid_snapshot=r.total_paid_snapshot,
        remaining_balance_snapshot=r.remaining_balance_snapshot,
        payment_method=r.payment_method,
        transaction_reference=r.transaction_reference,
        automation_event_id=r.automation_event_id,
        payment_date=r.payment_date,
        payment_detection_timestamp=r.payment_detection_timestamp,
        next_payment_due_date=r.next_payment_due_date,
        verification_status=r.verification_status,
        subjects=r.subjects,
        academic_year=r.academic_year,
        is_gst_applicable=r.is_gst_applicable,
        is_mock=r.is_mock,
        pdf_download_url=_build_pdf_url(request, r.id, org_id),
        created_at=r.created_at,
    )


def _compute_tax_split(
    gross_amount: Decimal,
    is_gst_applicable: bool,
    gst_rate: Decimal,
    is_interstate: bool,
) -> tuple[Decimal, Decimal, Decimal, Decimal]:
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

    # Separate validation for Official Receipts vs Payment Acknowledgements
    new_verified = updates.get("accounting_verified", cfg.accounting_verified)
    new_prod_invoicing = updates.get("production_invoicing_enabled", cfg.production_invoicing_enabled)
    if new_prod_invoicing and not new_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Accounting & GST requirements must be verified before enabling verified official receipt issuance.",
        )

    new_ack_verified = updates.get("acknowledgement_verified", cfg.acknowledgement_verified)
    new_prod_ack = updates.get("production_acknowledgements_enabled", cfg.production_acknowledgements_enabled)
    if new_prod_ack and not new_ack_verified:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Academy approval (acknowledgement_verified) is required before enabling production Payment Acknowledgements.",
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
            "acknowledgement_verified": cfg.acknowledgement_verified,
            "production_acknowledgements_enabled": cfg.production_acknowledgements_enabled,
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
    Intellekt Academy payment intake endpoint (supports cumulative fee_paid updates and official receipts):
    - Supports three document modes: PAYMENT_ACKNOWLEDGEMENT, Verified Official Receipt (FEE_RECEIPT/TAX_INVOICE/BILL_OF_SUPPLY), and TEST_RECEIPT.
    - PAYMENT_ACKNOWLEDGEMENT supports cumulative fee_paid increases using automation_event_id without requiring transaction_reference or payment_date.
    - Official receipts require accounting verification + verified payment evidence (transaction_reference + payment_date).
    - Prevents duplicates deterministically via unique automation_event_id / Idempotency-Key / transaction_reference.
    """
    org_id = auth_ctx.organization_id
    cfg = _get_or_create_config(db, org_id)

    is_gst = cfg.gst_enabled if req.is_gst_applicable is None else bool(req.is_gst_applicable)
    gst_rate = _q2(req.gst_rate if req.gst_rate is not None else (cfg.default_gst_rate if is_gst else Decimal("0.00")))
    if not is_gst:
        gst_rate = Decimal("0.00")

    doc_type = req.document_type or ("TAX_INVOICE" if is_gst else "FEE_RECEIPT")
    if doc_type not in ALLOWED_DOC_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"document_type must be one of: {', '.join(ALLOWED_DOC_TYPES)}.",
        )

    is_mock = bool(req.mock_mode or doc_type == "TEST_RECEIPT")

    # Enforce separate production authorization gates
    if not is_mock:
        if doc_type == "PAYMENT_ACKNOWLEDGEMENT":
            if not cfg.acknowledgement_verified or not cfg.production_acknowledgements_enabled:
                raise HTTPException(
                    status_code=status.HTTP_412_PRECONDITION_FAILED,
                    detail=(
                        "Production Payment Acknowledgements are disabled until Academy approval is enabled in "
                        "DocuMind Integrations -> Settings. Use mock_mode=true or document_type=TEST_RECEIPT for testing."
                    ),
                )
        else:
            if not cfg.accounting_verified or not cfg.production_invoicing_enabled:
                raise HTTPException(
                    status_code=status.HTTP_412_PRECONDITION_FAILED,
                    detail=(
                        "Verified Official Receipt issuance is disabled until accounting & GST requirements are verified in "
                        "DocuMind Integrations -> Settings. Use PAYMENT_ACKNOWLEDGEMENT or mock_mode=true."
                    ),
                )
            if (doc_type == "TAX_INVOICE" or is_gst) and not cfg.gst_enabled:
                raise HTTPException(
                    status_code=status.HTTP_412_PRECONDITION_FAILED,
                    detail="Cannot issue live GST Tax Invoice until GST registration is enabled.",
                )

    txn_ref = req.transaction_reference.strip() if req.transaction_reference else None
    auto_event_id = req.automation_event_id.strip() if req.automation_event_id else None
    pay_date = req.payment_date.strip() if req.payment_date else None
    detect_ts = req.payment_detection_timestamp.strip() if req.payment_detection_timestamp else None

    # Verified Official Receipts require sufficient payment evidence (never allow missing txn_ref/date on live official receipt)
    if not is_mock and doc_type in OFFICIAL_RECEIPT_TYPES and (not txn_ref or not pay_date):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Official Payment Receipts require verified payment evidence (transaction_reference and payment_date). "
                "Use document_type='PAYMENT_ACKNOWLEDGEMENT' for cumulative fee_paid updates without transaction reference."
            ),
        )

    idemp_key = (idempotency_key_header or auto_event_id or txn_ref or "").strip()
    if not idemp_key:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="An Idempotency-Key header, automation_event_id, or transaction_reference is required for duplicate prevention.",
        )

    ia_num = (req.ia_admission_number or req.roll_number).strip().upper()
    roll_num = (req.roll_number or ia_num).strip().upper()
    class_board_val = (req.class_board or "").strip()
    academy_name_val = (req.academy_name or cfg.academy_name).strip()
    fingerprint = _compute_fingerprint(req, ia_num, doc_type, is_mock)

    # 1. Idempotency / Duplicate / Conflict Check (matches idempotency_key OR non-null event/txn)
    dup_clauses = [AcademyPaymentReceipt.idempotency_key == idemp_key]
    if auto_event_id:
        dup_clauses.append(AcademyPaymentReceipt.automation_event_id == auto_event_id)
    if txn_ref:
        dup_clauses.append(AcademyPaymentReceipt.transaction_reference == txn_ref)

    existing_receipt = db.query(AcademyPaymentReceipt).filter(
        AcademyPaymentReceipt.organization_id == org_id,
        AcademyPaymentReceipt.is_mock == is_mock,
        or_(*dup_clauses),
    ).first()

    if existing_receipt:
        if existing_receipt.payload_fingerprint == fingerprint:
            stu = db.query(StudentFeeAccount).filter(
                StudentFeeAccount.id == existing_receipt.student_account_id
            ).first()
            logger.info(
                f"Duplicate academy payment suppressed idemp={_mask_pii(idemp_key)} doc={existing_receipt.invoice_number}",
                extra={"org_id": org_id},
            )
            return _receipt_to_payment_response(
                request,
                existing_receipt,
                stu.ia_admission_number if stu else ia_num,
                roll_number=stu.roll_number if stu else roll_num,
                duplicate=True,
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Conflict: Idempotency-Key / automation_event_id / transaction_reference '{idemp_key}' "
                "was already used with different payment details."
            ),
        )

    # 2. Deterministic Decimal Financial Validation
    agreed_fee = _q2(req.total_agreed_fee)
    pay_amt = _q2(req.payment_amount)
    total_paid = _q2(req.total_paid_amount)
    rem_bal = _q2(req.remaining_balance)
    prev_paid = _q2(req.previously_paid_amount) if req.previously_paid_amount is not None else None

    if prev_paid is not None and _q2(prev_paid + pay_amt) != total_paid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Financial validation failed: previously_paid_amount ({prev_paid}) + "
                f"payment_amount ({pay_amt}) must equal cumulative total_paid_amount ({total_paid})."
            ),
        )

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

    # 3. Load or Validate Student Fee Account Continuity
    student_q = db.query(StudentFeeAccount).filter(
        StudentFeeAccount.organization_id == org_id,
        StudentFeeAccount.ia_admission_number == ia_num,
        StudentFeeAccount.is_mock == is_mock,
    )
    if db.bind and db.bind.dialect.name != "sqlite":
        student_q = student_q.with_for_update()
    student_acc = student_q.first()

    if student_acc:
        # Re-check idempotency after reading/locking student_acc to close Read Committed TOCTOU race
        race_existing = db.query(AcademyPaymentReceipt).filter(
            AcademyPaymentReceipt.organization_id == org_id,
            AcademyPaymentReceipt.is_mock == is_mock,
            or_(*dup_clauses),
        ).first()
        if race_existing:
            if race_existing.payload_fingerprint == fingerprint:
                return _receipt_to_payment_response(
                    request,
                    race_existing,
                    student_acc.ia_admission_number,
                    roll_number=student_acc.roll_number,
                    duplicate=True,
                )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Conflict: Idempotency-Key / automation_event_id / transaction_reference '{idemp_key}' "
                    "was already used with different payment details."
                ),
            )
        if _q2(student_acc.total_agreed_fee) != agreed_fee:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Financial validation failed: total_agreed_fee ({agreed_fee}) does not match recorded student fee ({student_acc.total_agreed_fee}).",
            )
        if prev_paid is not None and _q2(student_acc.total_paid_amount) != prev_paid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Continuity mismatch: stored paid ({student_acc.total_paid_amount}) != previously_paid_amount ({prev_paid}).",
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
        if prev_paid is not None and prev_paid != Decimal("0.00"):
            # Initial recorded sync on DocuMind may start when fee_paid increased from 0; if caller explicitly states prior balance > 0 on first sync, reject mismatch unless matching total_paid == pay_amt
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Initial student payment must start from previously_paid_amount=0.00 (got {prev_paid}).",
            )
        if req.installment_number is not None and req.installment_number != 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"First payment for student {ia_num} must have installment_number=1.",
            )
        resolved_inst = req.installment_number if req.installment_number is not None else 1
        if total_paid != pay_amt:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"First payment mismatch: total_paid_amount ({total_paid}) must equal payment_amount ({pay_amt}).",
            )

    taxable_amt, cgst_amt, sgst_amt, igst_amt = _compute_tax_split(
        pay_amt, is_gst, gst_rate, req.is_interstate
    )

    # 4. Atomic Sequence Allocation, Student Ledger Update, PDF Generation & BYTEA Commit
    try:
        invoice_number = _allocate_invoice_number(
            db,
            org_id,
            doc_type,
            is_mock,
            admission_number=ia_num,
            installment_number=resolved_inst,
        )

        if not student_acc:
            student_acc = StudentFeeAccount(
                organization_id=org_id,
                ia_admission_number=ia_num,
                roll_number=roll_num,
                is_mock=is_mock,
                academy_name=academy_name_val,
                student_name=req.student_name.strip(),
                parent_name=req.parent_name.strip() if req.parent_name else None,
                class_board=class_board_val,
                board=req.board.strip() if req.board else None,
                student_class=req.student_class.strip() if req.student_class else None,
                subjects=req.subjects.strip() if req.subjects else None,
                academic_year=req.academic_year.strip() if req.academic_year else None,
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
            if req.subjects:
                student_acc.subjects = req.subjects.strip()
            if req.academic_year:
                student_acc.academic_year = req.academic_year.strip()
            db.flush()

        # Live Official Receipts only: create ONE SalesDocument per student fee account without double-counting
        linked_sales_doc_id = None
        if not is_mock and doc_type in OFFICIAL_RECEIPT_TYPES:
            if not student_acc.primary_sales_document_id:
                sale_taxable, sale_cgst, sale_sgst, sale_igst = _compute_tax_split(
                    agreed_fee, is_gst, gst_rate, req.is_interstate
                )
                sale_doc = SalesDocument(
                    organization_id=org_id,
                    user_id=auth_ctx.user.id if auth_ctx.user else None,
                    document_type="TAX_INVOICE" if is_gst else "BILL_OF_SUPPLY",
                    document_number=f"SALE-{ia_num}",
                    document_date=pay_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                    due_date=req.next_payment_due_date,
                    party_name=f"{req.student_name.strip()} ({roll_num})",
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
                    notes=f"Intellekt Academy Agreed Fee — {class_board_val}",
                )
                sale_doc.items = [
                    SalesDocumentItem(
                        line_number=1,
                        item_name=f"Academic Tuition Fee ({class_board_val})",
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

        pay_method_clean = req.payment_method.strip().upper() if req.payment_method else None
        pdf_path, pdf_sha256, pdf_bytes = generate_academy_receipt_pdf(
            organization_id=org_id,
            academy_name=academy_name_val,
            academy_gstin=cfg.academy_gstin,
            academy_address=cfg.academy_address,
            academy_phone=cfg.academy_phone,
            academy_email=cfg.academy_email,
            invoice_number=invoice_number,
            document_type=doc_type,
            student_name=req.student_name.strip(),
            parent_name=req.parent_name.strip() if req.parent_name else None,
            ia_admission_number=ia_num,
            roll_number=roll_num,
            class_board=class_board_val,
            board=req.board.strip() if req.board else student_acc.board,
            student_class=req.student_class.strip() if req.student_class else student_acc.student_class,
            total_agreed_fee=agreed_fee,
            previously_paid_amount=prev_paid,
            payment_amount=pay_amt,
            total_paid_amount=total_paid,
            remaining_balance=rem_bal,
            payment_method=pay_method_clean,
            transaction_reference=txn_ref,
            automation_event_id=auto_event_id,
            installment_number=resolved_inst,
            installment_number_authoritative=(req.installment_number is not None),
            payment_date=pay_date,
            payment_detection_timestamp=detect_ts,
            next_payment_due_date=req.next_payment_due_date,
            is_gst_applicable=is_gst,
            gst_rate=gst_rate,
            taxable_amount=taxable_amt,
            cgst=cgst_amt,
            sgst=sgst_amt,
            igst=igst_amt,
            sac_code=cfg.sac_code,
            subjects=req.subjects.strip() if req.subjects else student_acc.subjects,
            academic_year=req.academic_year.strip() if req.academic_year else student_acc.academic_year,
            verification_status=req.verification_status.strip() if req.verification_status else None,
            signature_label=req.signature_label.strip() if req.signature_label else None,
            is_mock=is_mock,
        )

        if not pdf_bytes or not pdf_bytes.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="PDF generation produced invalid output. Please retry safely with the same Idempotency-Key.",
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
            previously_paid_snapshot=prev_paid,
            payment_amount=pay_amt,
            total_paid_snapshot=total_paid,
            remaining_balance_snapshot=rem_bal,
            payment_method=pay_method_clean,
            transaction_reference=txn_ref,
            automation_event_id=auto_event_id,
            idempotency_key=idemp_key,
            payload_fingerprint=fingerprint,
            installment_number=resolved_inst,
            payment_date=pay_date,
            payment_detection_timestamp=detect_ts,
            next_payment_due_date=req.next_payment_due_date,
            verification_status=req.verification_status.strip() if req.verification_status else None,
            subjects=req.subjects.strip() if req.subjects else student_acc.subjects,
            academic_year=req.academic_year.strip() if req.academic_year else student_acc.academic_year,
            signature_label=req.signature_label.strip() if req.signature_label else None,
            pdf_storage_path=pdf_path,
            pdf_sha256=pdf_sha256,
            is_mock=is_mock,
        )
        db.add(receipt)
        db.flush()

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

        # Mask student PII in audit logs
        AuditService.log_event(
            db=db,
            organization_id=org_id,
            user_id=auth_ctx.user.id if auth_ctx.user else None,
            action="ACADEMY_TEST_DOCUMENT_CREATED" if is_mock else f"ACADEMY_{doc_type}_CREATED",
            entity_type="ACADEMY_RECEIPT",
            entity_id=receipt.id,
            details={
                "invoice_number": receipt.invoice_number,
                "document_type": doc_type,
                "student_ref_masked": _mask_pii(ia_num),
                "amount": str(pay_amt),
                "event_ref_masked": _mask_pii(auto_event_id or txn_ref),
                "is_mock": is_mock,
                "auth_type": auth_ctx.auth_type,
            },
        )
        logger.info(
            f"Academy document issued doc={receipt.invoice_number} type={doc_type} student={_mask_pii(ia_num)} mock={is_mock}",
            extra={"org_id": org_id, "document_id": receipt.id},
        )

        return _receipt_to_payment_response(request, receipt, ia_num, roll_number=roll_num, duplicate=False)

    except IntegrityError:
        db.rollback()
        winner = db.query(AcademyPaymentReceipt).filter(
            AcademyPaymentReceipt.organization_id == org_id,
            AcademyPaymentReceipt.is_mock == is_mock,
            or_(*dup_clauses),
        ).first()
        if winner:
            if winner.payload_fingerprint == fingerprint:
                return _receipt_to_payment_response(request, winner, ia_num, roll_number=roll_num, duplicate=True)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Conflict: idempotency/event key '{idemp_key}' already exists with different payment details.",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Concurrent payment conflict detected. Please retry safely with the same Idempotency-Key / automation_event_id.",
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
        StudentFeeAccount.is_mock == mock_mode,
        or_(
            StudentFeeAccount.ia_admission_number == ia_num,
            StudentFeeAccount.roll_number == ia_num,
        ),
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
        receipts=[_receipt_to_summary_out(request, r, auth_ctx.organization_id) for r in receipts],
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
    1) Expiring signed `?token=` URL, OR
    2) Scoped `X-API-Key` header, OR
    3) Authenticated Admin `Bearer` JWT.
    Enforces strict tenant isolation and SHA-256 verification.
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

    safe_fname = re.sub(r'["\r\n\\/:*?<>|]+', "_", receipt.invoice_number)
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
                "Content-Disposition": f'inline; filename="{safe_fname}.pdf"',
                "X-Content-SHA256": receipt.pdf_sha256,
                "Cache-Control": "private, max-age=300",
            },
        )

    if not os.path.exists(receipt.pdf_storage_path):
        raise HTTPException(status_code=404, detail="PDF document not found.")

    allowed_base = os.path.abspath(settings.UPLOAD_DIR)
    real_pdf = os.path.abspath(receipt.pdf_storage_path)
    if not real_pdf.startswith(allowed_base):
        raise HTTPException(status_code=403, detail="Access denied: invalid storage path.")

    return FileResponse(
        path=real_pdf,
        media_type="application/pdf",
        filename=f"{safe_fname}.pdf",
    )


def _is_synthetic_student(student: StudentFeeAccount) -> bool:
    """
    Deterministically classifies pre-cutover synthetic, pytest, demo, or verification
    student records so they are excluded from live production statistics without deleting rows.
    """
    ia = (student.ia_admission_number or "").strip().upper()
    roll = (student.roll_number or "").strip().upper()
    name = (student.student_name or "").strip().lower()

    synthetic_prefixes = (
        "IA-DMVERIFY",
        "IA-TEST",
        "IA-MOCK",
        "IA-DEMO",
        "IA-PYTEST",
        "IA-NEON",
        "IA-FINAL",
        "IA-PR-FEE",
        "IA74278",
        "ROLL-TEST",
        "ROLL-ACK",
    )
    if any(ia.startswith(p) or roll.startswith(p) for p in synthetic_prefixes):
        return True
    synthetic_name_tokens = (
        "pytest",
        "test documind",
        "dedup student",
        "dummy ",
        "synthetic ",
        "demo student",
    )
    if any(tok in name for tok in synthetic_name_tokens):
        return True
    return False


@router.get("/dashboard", response_model=AcademyDashboardResponse)
def get_academy_dashboard(
    request: Request,
    mock_mode: bool = Query(False),
    include_synthetic: bool = Query(False),
    auth_ctx: IntegrationAuthContext = Depends(require_integration_auth("academy:read")),
    db: Session = Depends(get_db),
):
    org_id = auth_ctx.organization_id
    all_students = (
        db.query(StudentFeeAccount)
        .filter(
            StudentFeeAccount.organization_id == org_id,
            StudentFeeAccount.is_mock == mock_mode,
        )
        .order_by(desc(StudentFeeAccount.updated_at))
        .all()
    )
    all_receipts = (
        db.query(AcademyPaymentReceipt)
        .filter(
            AcademyPaymentReceipt.organization_id == org_id,
            AcademyPaymentReceipt.is_mock == mock_mode,
        )
        .order_by(desc(AcademyPaymentReceipt.created_at))
        .limit(200)
        .all()
    )

    excluded_students = 0
    excluded_receipts = 0
    if not mock_mode and not include_synthetic:
        synthetic_student_ids = {s.id for s in all_students if _is_synthetic_student(s)}
        students = [s for s in all_students if s.id not in synthetic_student_ids]
        receipts = [r for r in all_receipts if r.student_account_id not in synthetic_student_ids][:50]
        excluded_students = len(synthetic_student_ids)
        excluded_receipts = sum(1 for r in all_receipts if r.student_account_id in synthetic_student_ids)
    else:
        students = all_students
        receipts = all_receipts[:50]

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
        excluded_synthetic_students=excluded_students,
        excluded_synthetic_receipts=excluded_receipts,
        students=students,
        recent_receipts=[_receipt_to_summary_out(request, r, org_id) for r in receipts],
    )


@router.delete("/students/{ia_admission_number}")
def delete_student_academy_records(
    ia_admission_number: str,
    mock_mode: bool = Query(True),
    confirm_delete: bool = Query(False),
    auth_ctx: AuthenticatedContext = Depends(require_roles(["Admin", "Organization Owner", "Administrator"])),
    db: Session = Depends(get_db),
):
    """Authorized retention/deletion control to remove a tenant's test or retention-approved student records & PDF blobs."""
    if not confirm_delete:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirm_delete=true query parameter is required to delete student fee records.",
        )

    ia_num = ia_admission_number.strip().upper()
    org_id = auth_ctx.organization_id
    student = db.query(StudentFeeAccount).filter(
        StudentFeeAccount.organization_id == org_id,
        StudentFeeAccount.is_mock == mock_mode,
        or_(
            StudentFeeAccount.ia_admission_number == ia_num,
            StudentFeeAccount.roll_number == ia_num,
        ),
    ).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student record not found.")

    receipts = db.query(AcademyPaymentReceipt).filter(
        AcademyPaymentReceipt.student_account_id == student.id,
        AcademyPaymentReceipt.organization_id == org_id,
    ).all()
    receipt_count = len(receipts)
    for r in receipts:
        if r.pdf_storage_path and os.path.exists(r.pdf_storage_path):
            try:
                os.remove(r.pdf_storage_path)
            except OSError:
                pass

    db.delete(student)
    db.commit()

    AuditService.log_event(
        db=db,
        organization_id=org_id,
        user_id=auth_ctx.user.id,
        action="ACADEMY_STUDENT_RETENTION_DELETED",
        entity_type="STUDENT_FEE_ACCOUNT",
        entity_id=ia_num,
        details={"student_ref_masked": _mask_pii(ia_num), "mock_mode": mock_mode, "deleted_receipts": receipt_count},
    )
    return {"status": "deleted", "student_ref": ia_num, "mock_mode": mock_mode, "deleted_receipts": receipt_count}


@router.delete("/payments/{receipt_id}")
def delete_individual_academy_payment(
    receipt_id: str,
    confirm_delete: bool = Query(False),
    auth_ctx: AuthenticatedContext = Depends(require_roles(["Super Admin", "Admin", "Organization Owner", "Administrator"])),
    db: Session = Depends(get_db),
):
    """
    Authorized removal of an individual payment acknowledgement/receipt and its PDF binary,
    recalculating the parent student fee account balances deterministically (or deleting the account
    if no payments remain).
    """
    if not confirm_delete:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirm_delete=true query parameter is required to remove a payment.",
        )

    org_id = auth_ctx.organization_id
    receipt = (
        db.query(AcademyPaymentReceipt)
        .filter(
            AcademyPaymentReceipt.id == receipt_id,
            AcademyPaymentReceipt.organization_id == org_id,
        )
        .first()
    )
    if not receipt:
        raise HTTPException(status_code=404, detail="Payment record not found.")

    student = (
        db.query(StudentFeeAccount)
        .filter(
            StudentFeeAccount.id == receipt.student_account_id,
            StudentFeeAccount.organization_id == org_id,
        )
        .first()
    )

    removed_invoice_num = receipt.invoice_number
    removed_amt = receipt.payment_amount
    is_mock_val = receipt.is_mock
    student_ref = student.ia_admission_number if student else receipt.id

    if receipt.pdf_storage_path and os.path.exists(receipt.pdf_storage_path):
        try:
            os.remove(receipt.pdf_storage_path)
        except OSError:
            pass

    db.delete(receipt)
    db.flush()

    student_deleted = False
    remaining_count = 0
    if student:
        remaining = (
            db.query(AcademyPaymentReceipt)
            .filter(
                AcademyPaymentReceipt.student_account_id == student.id,
                AcademyPaymentReceipt.organization_id == org_id,
            )
            .order_by(AcademyPaymentReceipt.created_at.asc(), AcademyPaymentReceipt.installment_number.asc())
            .all()
        )
        remaining_count = len(remaining)
        if remaining_count == 0:
            db.delete(student)
            student_deleted = True
        else:
            running = Decimal("0.00")
            for idx, r_item in enumerate(remaining, start=1):
                r_item.previously_paid_snapshot = running
                running = _q2(running + r_item.payment_amount)
                r_item.total_paid_snapshot = running
                r_item.remaining_balance_snapshot = max(Decimal("0.00"), _q2(student.total_agreed_fee - running))
                r_item.installment_number = idx

            student.total_paid_amount = running
            student.remaining_balance = max(Decimal("0.00"), _q2(student.total_agreed_fee - running))
            student.last_installment_number = remaining_count
            student.next_payment_due_date = (
                remaining[-1].next_payment_due_date if student.remaining_balance > Decimal("0.00") else None
            )

    db.commit()

    AuditService.log_event(
        db=db,
        organization_id=org_id,
        user_id=auth_ctx.user.id,
        action="ACADEMY_PAYMENT_REMOVED",
        entity_type="ACADEMY_PAYMENT_RECEIPT",
        entity_id=receipt_id,
        details={
            "student_ref_masked": _mask_pii(student_ref),
            "invoice_number": removed_invoice_num,
            "removed_amount": str(removed_amt),
            "mock_mode": is_mock_val,
            "student_deleted": student_deleted,
            "remaining_receipts": remaining_count,
        },
    )
    return {
        "status": "deleted",
        "receipt_id": receipt_id,
        "invoice_number": removed_invoice_num,
        "student_deleted": student_deleted,
        "remaining_receipts": remaining_count,
    }


@router.post("/retention/purge", response_model=AcademyRetentionPurgeResponse)
def purge_expired_academy_records(
    req: AcademyRetentionPurgeRequest,
    auth_ctx: AuthenticatedContext = Depends(require_roles(["Admin", "Organization Owner", "Administrator"])),
    db: Session = Depends(get_db),
):
    """Authorized bulk retention purge for expired test or retention-window Academy accounts & PDF blobs."""
    if not req.confirm_purge:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="confirm_purge=true is required to execute retention cleanup.",
        )

    org_id = auth_ctx.organization_id
    cutoff = datetime.now(timezone.utc) - timedelta(days=req.older_than_days)
    students = db.query(StudentFeeAccount).filter(
        StudentFeeAccount.organization_id == org_id,
        StudentFeeAccount.is_mock == req.mock_mode,
        StudentFeeAccount.updated_at <= cutoff,
    ).all()

    deleted_students = 0
    deleted_receipts = 0
    deleted_blobs = 0

    for stu in students:
        rcps = db.query(AcademyPaymentReceipt).filter(
            AcademyPaymentReceipt.student_account_id == stu.id,
            AcademyPaymentReceipt.organization_id == org_id,
        ).all()
        for r in rcps:
            blob_cnt = db.query(AcademyPdfBlob).filter(
                AcademyPdfBlob.receipt_id == r.id,
                AcademyPdfBlob.organization_id == org_id,
            ).count()
            deleted_blobs += blob_cnt
            deleted_receipts += 1
        db.delete(stu)
        deleted_students += 1

    db.commit()

    AuditService.log_event(
        db=db,
        organization_id=org_id,
        user_id=auth_ctx.user.id,
        action="ACADEMY_RETENTION_PURGE_EXECUTED",
        entity_type="ACADEMY_RETENTION",
        entity_id=org_id,
        details={
            "mock_mode": req.mock_mode,
            "older_than_days": req.older_than_days,
            "deleted_students": deleted_students,
            "deleted_receipts": deleted_receipts,
        },
    )
    return AcademyRetentionPurgeResponse(
        status="purged",
        mock_mode=req.mock_mode,
        deleted_students=deleted_students,
        deleted_receipts=deleted_receipts,
        deleted_pdf_blobs=deleted_blobs,
    )
