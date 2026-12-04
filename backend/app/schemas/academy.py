from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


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
    accounting_verified: bool
    production_invoicing_enabled: bool
    verified_at: Optional[datetime] = None


# =====================================================================
# Intellekt Academy Payment & Receipt Schemas
# =====================================================================
class AcademyPaymentRequest(BaseModel):
    academy_name: str = Field(..., min_length=2, max_length=255)
    student_name: str = Field(..., min_length=2, max_length=255)
    parent_name: str = Field(..., min_length=2, max_length=255)
    ia_admission_number: str = Field(..., min_length=2, max_length=100)
    class_board: str = Field(..., min_length=2, max_length=150)
    total_agreed_fee: Decimal = Field(..., gt=0)
    payment_amount: Decimal = Field(..., gt=0)
    total_paid_amount: Decimal = Field(..., gt=0)
    remaining_balance: Decimal = Field(..., ge=0)
    payment_method: str = Field(..., min_length=2, max_length=50)
    transaction_reference: str = Field(..., min_length=2, max_length=150)
    installment_number: Optional[int] = Field(default=None, ge=1)
    payment_date: str = Field(..., min_length=8, max_length=50)
    next_payment_due_date: Optional[str] = None

    # Optional GST / Document / Mock overrides
    document_type: Optional[str] = Field(default=None, description="PAYMENT_ACKNOWLEDGEMENT, FEE_RECEIPT, TAX_INVOICE, or BILL_OF_SUPPLY")
    subjects: Optional[str] = Field(default=None, max_length=255)
    academic_year: Optional[str] = Field(default=None, max_length=50)
    verification_status: Optional[str] = Field(default=None, max_length=150)
    signature_label: Optional[str] = Field(default=None, max_length=150)
    is_gst_applicable: Optional[bool] = None
    gst_rate: Optional[Decimal] = Field(default=None, ge=0, le=50)
    is_interstate: bool = False
    mock_mode: bool = False


class AcademyPaymentResponse(BaseModel):
    status: str
    duplicate: bool = False
    mock_mode: bool = False
    document_id: str
    invoice_number: str
    document_type: str
    student_ia_number: str
    payment_reference: str
    amount_paid: Decimal
    total_paid: Decimal
    remaining_balance: Decimal
    installment_number: int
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
    document_type: str
    installment_number: int
    payment_amount: Decimal
    total_paid_snapshot: Decimal
    remaining_balance_snapshot: Decimal
    payment_method: str
    transaction_reference: str
    payment_date: str
    next_payment_due_date: Optional[str] = None
    is_gst_applicable: bool
    is_mock: bool
    pdf_download_url: str
    created_at: datetime


class StudentFeeAccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    ia_admission_number: str
    academy_name: str
    student_name: str
    parent_name: str
    class_board: str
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
    students: List[StudentFeeAccountOut]
    recent_receipts: List[AcademyReceiptSummaryOut]
