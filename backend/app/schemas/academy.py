from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


# =====================================================================
# Scoped API Key Schemas
# =====================================================================
class ApiKeyCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    scopes: List[str] = Field(default_factory=lambda: ["academy:write", "academy:read"])
    expires_in_days: Optional[int] = Field(default=None, ge=1, le=3650)


class ApiKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    name: str
    key_prefix: str
    scopes: List[str]
    is_active: bool
    last_used_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    created_at: datetime


class ApiKeyCreateResponse(ApiKeyOut):
    api_key: str  # Returned ONCE on creation


# =====================================================================
# Academy Integration Configuration Schemas
# =====================================================================
class AcademyConfigUpdate(BaseModel):
    academy_name: Optional[str] = None
    academy_gstin: Optional[str] = Field(default=None, max_length=15)
    academy_address: Optional[str] = None
    academy_phone: Optional[str] = None
    academy_email: Optional[str] = None
    gst_enabled: Optional[bool] = None
    default_gst_rate: Optional[Decimal] = Field(default=None, ge=0, le=50)
    sac_code: Optional[str] = None
    acknowledgement_verified: Optional[bool] = None
    production_acknowledgements_enabled: Optional[bool] = None
    accounting_verified: Optional[bool] = None
    production_invoicing_enabled: Optional[bool] = None


class AcademyConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    academy_name: str
    academy_gstin: Optional[str] = None
    academy_address: Optional[str] = None
    academy_phone: Optional[str] = None
    academy_email: Optional[str] = None
    gst_enabled: bool
    default_gst_rate: Decimal
    sac_code: str
    acknowledgement_verified: bool = False
    production_acknowledgements_enabled: bool = False
    accounting_verified: bool
    production_invoicing_enabled: bool
    verified_at: Optional[datetime] = None


# =====================================================================
# Intellekt Academy Payment & Acknowledgement Schemas
# =====================================================================
class AcademyPaymentRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    academy_name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    student_name: str = Field(..., min_length=2, max_length=255)
    parent_name: Optional[str] = Field(default=None, max_length=255)

    # Identifiers (legacy ia_admission_number OR roll_number)
    ia_admission_number: Optional[str] = Field(default=None, min_length=2, max_length=100)
    roll_number: Optional[str] = Field(default=None, min_length=2, max_length=100)

    # Academic info (legacy class_board OR split class + board)
    class_board: Optional[str] = Field(default=None, min_length=2, max_length=150)
    board: Optional[str] = Field(default=None, max_length=100)
    student_class: Optional[str] = Field(default=None, max_length=100)
    subjects: Optional[str] = Field(default=None, max_length=255)
    academic_year: Optional[str] = Field(default=None, max_length=50)

    # Amounts (supports both cumulative fee_paid fields and legacy fields)
    total_agreed_fee: Decimal = Field(..., gt=0)
    previously_paid_amount: Optional[Decimal] = Field(default=None, ge=0)
    payment_amount: Decimal = Field(..., gt=0)
    total_paid_amount: Decimal = Field(..., gt=0)
    remaining_balance: Decimal = Field(..., ge=0)

    # Payment / automation event metadata (optional for Payment Acknowledgements)
    payment_method: Optional[str] = Field(default=None, max_length=50)
    transaction_reference: Optional[str] = Field(default=None, max_length=150)
    automation_event_id: Optional[str] = Field(default=None, max_length=150)
    installment_number: Optional[int] = Field(default=None, ge=1)
    payment_date: Optional[str] = Field(default=None, max_length=50)
    payment_detection_timestamp: Optional[str] = Field(default=None, max_length=64)
    next_payment_due_date: Optional[str] = None

    # Document classification & verification
    document_type: Optional[str] = Field(
        default=None,
        description="PAYMENT_ACKNOWLEDGEMENT, FEE_RECEIPT, VERIFIED_OFFICIAL_RECEIPT, TAX_INVOICE, BILL_OF_SUPPLY, or TEST_RECEIPT",
    )
    verification_status: Optional[str] = Field(default=None, max_length=150)
    signature_label: Optional[str] = Field(default=None, max_length=150)
    is_gst_applicable: Optional[bool] = None
    gst_rate: Optional[Decimal] = Field(default=None, ge=0, le=50)
    is_interstate: bool = False
    mock_mode: bool = False

    @model_validator(mode="before")
    @classmethod
    def _normalize_inputs(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        d: Dict[str, Any] = dict(data)

        # Normalize fee field aliases from cumulative fee_paid integration
        if d.get("payment_amount") is None and d.get("newly_detected_payment_amount") is not None:
            d["payment_amount"] = d["newly_detected_payment_amount"]
        if d.get("total_paid_amount") is None and d.get("cumulative_paid_amount") is not None:
            d["total_paid_amount"] = d["cumulative_paid_amount"]
        if d.get("remaining_balance") is None and d.get("pending_balance") is not None:
            d["remaining_balance"] = d["pending_balance"]
        if d.get("next_payment_due_date") is None and d.get("next_due_date") is not None:
            d["next_payment_due_date"] = d["next_due_date"]

        # Normalize student_class alias ('class' / 'class_name')
        if not d.get("student_class"):
            d["student_class"] = d.get("class") or d.get("class_name")

        # Normalize Indian academic board aliases (Section 8)
        def _norm_board(val: Optional[str]) -> Optional[str]:
            if not isinstance(val, str) or not val.strip():
                return None
            clean = val.strip()
            key = clean.lower().replace("-", " ").replace("_", " ")
            key = " ".join(key.split())
            board_map = {
                "cbse": "CBSE",
                "icse": "ICSE",
                "isc": "ISC",
                "tn state board": "TN State Board",
                "state board": "TN State Board",
                "stateboard": "TN State Board",
                "tn state": "TN State Board",
                "tamil nadu state board": "TN State Board",
            }
            return board_map.get(key, clean)

        if d.get("board"):
            d["board"] = _norm_board(d["board"])

        # Never treat placeholder 'Regular Batch' as an academic year
        if isinstance(d.get("academic_year"), str):
            ay = d["academic_year"].strip()
            if not ay or ay.lower() in ("regular batch", "regular", "n/a", "none"):
                d["academic_year"] = None
            else:
                d["academic_year"] = ay

        # Require roll_number or ia_admission_number
        if not d.get("ia_admission_number") and d.get("roll_number"):
            d["ia_admission_number"] = d["roll_number"]
        elif not d.get("roll_number") and d.get("ia_admission_number"):
            d["roll_number"] = d["ia_admission_number"]

        if not d.get("ia_admission_number"):
            raise ValueError("Either ia_admission_number or roll_number is required.")

        # Build or normalize class_board when split class + board are supplied
        if not d.get("class_board"):
            cls_part = d.get("student_class")
            if isinstance(cls_part, str) and cls_part.strip():
                cls_clean = cls_part.strip()
                if cls_clean.isdigit():
                    cls_clean = f"Class {cls_clean}"
            else:
                cls_clean = None
            parts = [p for p in (cls_clean, d.get("board")) if isinstance(p, str) and p.strip()]
            if parts:
                d["class_board"] = " - ".join(parts)
            else:
                raise ValueError("Either class_board or student_class/board is required.")
        elif isinstance(d.get("class_board"), str):
            cb = d["class_board"].strip()
            for alias in ("State_Board", "Stateboard", "TN_State", "State Board"):
                if alias.lower() in cb.lower() and "tn state board" not in cb.lower():
                    import re
                    cb = re.sub(re.escape(alias), "TN State Board", cb, flags=re.IGNORECASE)
            d["class_board"] = cb

        # Normalize human-readable document_type strings cleanly
        raw_dt = d.get("document_type")
        if isinstance(raw_dt, str) and raw_dt.strip():
            norm = raw_dt.strip().upper().replace(" ", "_").replace("-", "_")
            alias_map = {
                "PAYMENT_ACKNOWLEDGEMENT": "PAYMENT_ACKNOWLEDGEMENT",
                "ACKNOWLEDGEMENT": "PAYMENT_ACKNOWLEDGEMENT",
                "VERIFIED_OFFICIAL_PAYMENT_RECEIPT": "FEE_RECEIPT",
                "VERIFIED_OFFICIAL_RECEIPT": "FEE_RECEIPT",
                "OFFICIAL_RECEIPT": "FEE_RECEIPT",
                "FEE_RECEIPT": "FEE_RECEIPT",
                "TAX_INVOICE": "TAX_INVOICE",
                "BILL_OF_SUPPLY": "BILL_OF_SUPPLY",
                "TEST_RECEIPT": "TEST_RECEIPT",
            }
            d["document_type"] = alias_map.get(norm, norm)
            if d["document_type"] == "TEST_RECEIPT":
                d["mock_mode"] = True

        # Treat blank optional strings as None (never fabricate placeholders)
        for opt_field in (
            "parent_name",
            "payment_method",
            "transaction_reference",
            "automation_event_id",
            "payment_date",
            "payment_detection_timestamp",
            "next_payment_due_date",
        ):
            if isinstance(d.get(opt_field), str) and not d[opt_field].strip():
                d[opt_field] = None

        return d


class AcademyPaymentResponse(BaseModel):
    status: str
    duplicate: bool = False
    mock_mode: bool = False
    document_id: str
    invoice_number: str
    receipt_number: Optional[str] = None
    document_type: str
    student_ia_number: str
    roll_number: Optional[str] = None
    payment_reference: Optional[str] = None
    automation_event_id: Optional[str] = None
    previously_paid_amount: Optional[Decimal] = None
    amount_paid: Decimal
    total_paid: Decimal
    remaining_balance: Decimal
    installment_number: int
    verification_status: Optional[str] = None
    payment_detection_timestamp: Optional[str] = None
    is_gst_applicable: bool
    taxable_amount: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    pdf_download_url: str
    pdf_expires_in_seconds: int
    created_at: datetime


class AcademyReceiptSummaryOut(BaseModel):
    id: str
    invoice_number: str
    receipt_number: Optional[str] = None
    document_type: str
    student_name: Optional[str] = None
    student_ia_number: Optional[str] = None
    installment_number: int
    previously_paid_amount: Optional[Decimal] = None
    payment_amount: Decimal
    total_paid_snapshot: Decimal
    remaining_balance_snapshot: Decimal
    payment_method: Optional[str] = None
    transaction_reference: Optional[str] = None
    automation_event_id: Optional[str] = None
    payment_date: Optional[str] = None
    payment_detection_timestamp: Optional[str] = None
    next_payment_due_date: Optional[str] = None
    verification_status: Optional[str] = None
    subjects: Optional[str] = None
    academic_year: Optional[str] = None
    is_gst_applicable: bool
    is_mock: bool
    pdf_download_url: str
    created_at: datetime


class StudentFeeAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    ia_admission_number: str
    roll_number: Optional[str] = None
    academy_name: str
    student_name: str
    parent_name: Optional[str] = None
    class_board: str
    board: Optional[str] = None
    student_class: Optional[str] = None
    subjects: Optional[str] = None
    academic_year: Optional[str] = None
    total_agreed_fee: Decimal
    total_paid_amount: Decimal
    remaining_balance: Decimal
    last_installment_number: int
    next_payment_due_date: Optional[str] = None
    is_mock: bool
    created_at: datetime
    updated_at: datetime


class StudentHistoryResponse(BaseModel):
    student: StudentFeeAccountOut
    receipts: List[AcademyReceiptSummaryOut]


class AcademyDashboardResponse(BaseModel):
    mock_mode: bool
    total_students: int
    total_agreed_fees: Decimal
    total_collected: Decimal
    total_outstanding: Decimal
    receipt_count: int
    excluded_synthetic_students: int = 0
    excluded_synthetic_receipts: int = 0
    students: List[StudentFeeAccountOut]
    recent_receipts: List[AcademyReceiptSummaryOut]


class AcademyRetentionPurgeRequest(BaseModel):
    mock_mode: bool = True
    older_than_days: int = Field(default=30, ge=0, le=3650)
    confirm_purge: bool = False


class AcademyRetentionPurgeResponse(BaseModel):
    status: str
    mock_mode: bool
    deleted_students: int
    deleted_receipts: int
    deleted_pdf_blobs: int
