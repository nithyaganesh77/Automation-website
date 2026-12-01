from datetime import datetime
from decimal import Decimal
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, ConfigDict, Field


# =====================================================================
# Inventory Schemas
# =====================================================================
class InventoryItemCreate(BaseModel):
    name: str
    sku: Optional[str] = None
    hsn_sac: Optional[str] = None
    category: str = "General"
    unit: str = "PCS"
    item_type: str = "GOODS"
    sale_price: Decimal = Decimal("0.00")
    purchase_price: Decimal = Decimal("0.00")
    tax_rate: Decimal = Decimal("18.00")
    current_stock: Decimal = Decimal("0.000")
    low_stock_threshold: Decimal = Decimal("5.000")
    batch_number: Optional[str] = None
    description: Optional[str] = None


class InventoryItemUpdate(BaseModel):
    name: Optional[str] = None
    sku: Optional[str] = None
    hsn_sac: Optional[str] = None
    category: Optional[str] = None
    unit: Optional[str] = None
    item_type: Optional[str] = None
    sale_price: Optional[Decimal] = None
    purchase_price: Optional[Decimal] = None
    tax_rate: Optional[Decimal] = None
    current_stock: Optional[Decimal] = None
    low_stock_threshold: Optional[Decimal] = None
    batch_number: Optional[str] = None
    description: Optional[str] = None


class StockAdjustRequest(BaseModel):
    adjustment: Decimal  # positive to add stock, negative to reduce
    reason: Optional[str] = "Manual stock adjustment"


class InventoryItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    name: str
    sku: Optional[str] = None
    hsn_sac: Optional[str] = None
    category: str
    unit: str
    item_type: str
    sale_price: Decimal
    purchase_price: Decimal
    tax_rate: Decimal
    current_stock: Decimal
    low_stock_threshold: Decimal
    batch_number: Optional[str] = None
    description: Optional[str] = None
    created_at: datetime
    updated_at: datetime


# =====================================================================
# Party & Ledger (Khata) Schemas
# =====================================================================
class PartyCreate(BaseModel):
    name: str
    party_type: str = "CUSTOMER"  # CUSTOMER, SUPPLIER, BOTH
    gstin: Optional[str] = None
    pan: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    pincode: Optional[str] = None
    opening_balance: Decimal = Decimal("0.00")
    credit_limit: Decimal = Decimal("0.00")


class PartyUpdate(BaseModel):
    name: Optional[str] = None
    party_type: Optional[str] = None
    gstin: Optional[str] = None
    pan: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    pincode: Optional[str] = None
    credit_limit: Optional[Decimal] = None


class PartyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    name: str
    party_type: str
    gstin: Optional[str] = None
    pan: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    pincode: Optional[str] = None
    opening_balance: Decimal
    current_balance: Decimal
    credit_limit: Decimal
    created_at: datetime
    updated_at: datetime


class PartyTransactionCreate(BaseModel):
    transaction_type: str  # PAYMENT_IN, PAYMENT_OUT, ADJUSTMENT
    amount: Decimal = Field(gt=0)
    payment_mode: str = "UPI"  # CASH, UPI, BANK_TRANSFER, CHEQUE, CARD
    reference_number: Optional[str] = None
    sales_document_id: Optional[str] = None
    transaction_date: Optional[str] = None
    notes: Optional[str] = None


class PartyTransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    party_id: str
    transaction_type: str
    amount: Decimal
    payment_mode: str
    reference_number: Optional[str] = None
    sales_document_id: Optional[str] = None
    transaction_date: str
    notes: Optional[str] = None
    created_at: datetime


class PartyStatementOut(BaseModel):
    party: PartyOut
    transactions: List[PartyTransactionOut]
    total_billed: Decimal
    total_paid_in: Decimal
    total_paid_out: Decimal


# =====================================================================
# Sales Document & Billing Schemas (Invoices, Quotes, Challans, E-Way)
# =====================================================================
class SalesDocumentItemInput(BaseModel):
    inventory_item_id: Optional[str] = None
    item_name: str
    hsn_sac: Optional[str] = None
    quantity: Decimal = Field(default=Decimal("1.000"), gt=0)
    unit: str = "PCS"
    unit_price: Decimal = Field(default=Decimal("0.00"), ge=0)
    discount_percent: Decimal = Field(default=Decimal("0.00"), ge=0, le=100)
    tax_rate: Decimal = Field(default=Decimal("18.00"), ge=0, le=50)


class SalesDocumentItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    inventory_item_id: Optional[str] = None
    line_number: int
    item_name: str
    hsn_sac: Optional[str] = None
    quantity: Decimal
    unit: str
    unit_price: Decimal
    discount_percent: Decimal
    tax_rate: Decimal
    taxable_value: Decimal
    cgst_amount: Decimal
    sgst_amount: Decimal
    igst_amount: Decimal
    line_total: Decimal


class SalesDocumentCreate(BaseModel):
    document_type: str = "TAX_INVOICE"
    document_number: Optional[str] = None
    document_date: str
    due_date: Optional[str] = None
    party_id: Optional[str] = None
    party_name: str
    party_gstin: Optional[str] = None
    party_address: Optional[str] = None
    party_state: Optional[str] = None
    party_phone: Optional[str] = None
    place_of_supply: Optional[str] = None
    is_interstate: bool = False
    discount: Decimal = Decimal("0.00")
    amount_paid: Decimal = Decimal("0.00")
    payment_mode: Optional[str] = "UPI"
    notes: Optional[str] = None
    terms: Optional[str] = None
    items: List[SalesDocumentItemInput]


class EWayBillGenerateRequest(BaseModel):
    transporter_name: Optional[str] = None
    vehicle_number: Optional[str] = None
    transport_mode: str = "ROAD"
    from_pincode: str
    to_pincode: str
    distance_km: Optional[int] = None


class SalesDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    document_type: str
    document_number: str
    document_date: str
    due_date: Optional[str] = None
    party_id: Optional[str] = None
    party_name: str
    party_gstin: Optional[str] = None
    party_address: Optional[str] = None
    party_state: Optional[str] = None
    party_phone: Optional[str] = None
    place_of_supply: Optional[str] = None
    is_interstate: bool
    subtotal: Decimal
    discount: Decimal
    taxable_amount: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    total_tax: Decimal
    round_off: Decimal
    grand_total: Decimal
    amount_paid: Decimal
    payment_status: str
    status: str
    converted_from_id: Optional[str] = None
    notes: Optional[str] = None
    terms: Optional[str] = None
    ewb_number: Optional[str] = None
    ewb_date: Optional[str] = None
    ewb_valid_upto: Optional[str] = None
    transporter_name: Optional[str] = None
    vehicle_number: Optional[str] = None
    transport_mode: Optional[str] = None
    distance_km: Optional[int] = None
    from_pincode: Optional[str] = None
    to_pincode: Optional[str] = None
    irn_number: Optional[str] = None
    ack_number: Optional[str] = None
    ack_date: Optional[str] = None
    items: List[SalesDocumentItemOut] = []
    created_at: datetime


# =====================================================================
# Business Expense Schemas (Cashbook / Daybook)
# =====================================================================
class ExpenseCreate(BaseModel):
    title: str
    category: str = "OFFICE_SUPPLIES"
    vendor_name: Optional[str] = None
    vendor_gstin: Optional[str] = None
    expense_date: str
    amount: Decimal = Field(gt=0)
    gst_rate: Decimal = Field(default=Decimal("0.00"), ge=0, le=50)
    is_gst_eligible: bool = False
    payment_mode: str = "UPI"
    reference_no: Optional[str] = None
    notes: Optional[str] = None


class ExpenseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    organization_id: str
    title: str
    category: str
    vendor_name: Optional[str] = None
    vendor_gstin: Optional[str] = None
    expense_date: str
    amount: Decimal
    gst_rate: Decimal
    gst_amount: Decimal
    total_amount: Decimal
    is_gst_eligible: bool
    payment_mode: str
    reference_no: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime
