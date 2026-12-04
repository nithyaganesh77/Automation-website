import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, List
from sqlalchemy import (
    Column, String, Text, Integer, Float, Boolean, DateTime,
    ForeignKey, Numeric, JSON, UniqueConstraint, LargeBinary
)
from sqlalchemy.orm import relationship
from app.database.session import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Organization(Base):
    __tablename__ = "organizations"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(255), nullable=False)
    slug = Column(String(100), unique=True, nullable=False, index=True)
    legal_name = Column(String(255), nullable=True)
    gstin = Column(String(15), nullable=True)
    pan = Column(String(10), nullable=True)
    address = Column(Text, nullable=True)
    city = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    pincode = Column(String(10), nullable=True)
    phone = Column(String(20), nullable=True)
    onboarding_completed = Column(Boolean, default=False, nullable=False)
    onboarding_step = Column(String(50), default="PROFILE", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    # Relationships
    members = relationship("OrganizationMember", back_populates="organization", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="organization", cascade="all, delete-orphan")
    invoices = relationship("Invoice", back_populates="organization", cascade="all, delete-orphan")
    suppliers = relationship("Supplier", back_populates="organization", cascade="all, delete-orphan")
    customers = relationship("Customer", back_populates="organization", cascade="all, delete-orphan")
    settings = relationship("OrganizationSetting", back_populates="organization", uselist=False, cascade="all, delete-orphan")
    subscription = relationship("Subscription", back_populates="organization", uselist=False, cascade="all, delete-orphan")
    invitations = relationship("OrganizationInvitation", back_populates="organization", cascade="all, delete-orphan")
    data_rights_requests = relationship("DataRightsRequest", back_populates="organization", cascade="all, delete-orphan")


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_superuser = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    # Relationships
    memberships = relationship("OrganizationMember", back_populates="user", cascade="all, delete-orphan")


class Role(Base):
    __tablename__ = "roles"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(50), nullable=False)
    description = Column(String(255), nullable=True)
    organization_id = Column(String(36), ForeignKey("organizations.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class Permission(Base):
    __tablename__ = "permissions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    code = Column(String(100), unique=True, nullable=False, index=True)
    description = Column(String(255), nullable=True)


class OrganizationMember(Base):
    __tablename__ = "organization_members"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(50), default="Admin", nullable=False)  # Admin, Reviewer, Viewer, Operator
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    organization = relationship("Organization", back_populates="members")
    user = relationship("User", back_populates="memberships")


class Document(Base):
    __tablename__ = "documents"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    file_name = Column(String(255), nullable=False)
    file_path = Column(String(512), nullable=False)
    file_size = Column(Integer, nullable=False)
    mime_type = Column(String(100), nullable=False)
    file_hash_sha256 = Column(String(64), nullable=False, index=True)
    status = Column(String(50), default="UPLOADED", nullable=False, index=True)
    document_type = Column(String(50), default="Other", nullable=False)
    confidence = Column(Float, default=0.0, nullable=False)
    extracted_tokens = Column(Integer, default=0, nullable=False)
    estimated_cost_usd = Column(Numeric(10, 6), default=Decimal("0.000000"), nullable=False)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    # Relationships
    organization = relationship("Organization", back_populates="documents")
    pages = relationship("DocumentPage", back_populates="document", cascade="all, delete-orphan")
    extracted_fields = relationship("ExtractedField", back_populates="document", cascade="all, delete-orphan")
    invoice = relationship("Invoice", back_populates="document", uselist=False, cascade="all, delete-orphan")
    validations = relationship("ValidationResult", back_populates="document", cascade="all, delete-orphan")
    duplicates = relationship("DuplicateMatch", foreign_keys="DuplicateMatch.document_id", back_populates="document", cascade="all, delete-orphan")
    anomalies = relationship("AnomalyFinding", back_populates="document", cascade="all, delete-orphan")
    agent_executions = relationship("AgentExecution", back_populates="document", cascade="all, delete-orphan")
    approval_request = relationship("ApprovalRequest", back_populates="document", uselist=False, cascade="all, delete-orphan")


class DocumentPage(Base):
    __tablename__ = "document_pages"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    page_number = Column(Integer, nullable=False)
    extracted_text = Column(Text, nullable=False)
    ocr_engine = Column(String(50), default="native_pdf", nullable=False)
    confidence = Column(Float, default=1.0, nullable=False)
    page_metadata = Column(JSON, nullable=True)

    document = relationship("Document", back_populates="pages")


class ExtractedField(Base):
    __tablename__ = "extracted_fields"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    field_name = Column(String(100), nullable=False, index=True)
    field_value = Column(Text, nullable=True)
    confidence = Column(Float, default=0.0, nullable=False)
    source_page = Column(Integer, default=1, nullable=False)
    evidence_text = Column(Text, nullable=True)
    is_corrected = Column(Boolean, default=False, nullable=False)
    corrected_by = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    document = relationship("Document", back_populates="extracted_fields")


class Supplier(Base):
    __tablename__ = "suppliers"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False, index=True)
    gstin = Column(String(15), nullable=True, index=True)
    pan = Column(String(10), nullable=True)
    address = Column(Text, nullable=True)
    city = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    postal_code = Column(String(20), nullable=True)
    country = Column(String(100), default="India", nullable=False)
    email = Column(String(255), nullable=True)
    phone = Column(String(50), nullable=True)
    total_spend = Column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    invoice_count = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    organization = relationship("Organization", back_populates="suppliers")
    invoices = relationship("Invoice", back_populates="supplier")


class Customer(Base):
    __tablename__ = "customers"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    gstin = Column(String(15), nullable=True)
    address = Column(Text, nullable=True)
    email = Column(String(255), nullable=True)
    phone = Column(String(50), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    organization = relationship("Organization", back_populates="customers")
    invoices = relationship("Invoice", back_populates="customer")


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    po_number = Column(String(100), nullable=False, index=True)
    po_date = Column(String(50), nullable=True)
    supplier_id = Column(String(36), ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True)
    total_amount = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    status = Column(String(50), default="OPEN", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class Invoice(Base):
    __tablename__ = "invoices"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_number = Column(String(100), nullable=False, index=True)
    invoice_date = Column(String(50), nullable=False)
    due_date = Column(String(50), nullable=True)
    
    supplier_id = Column(String(36), ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True)
    supplier_name_raw = Column(String(255), nullable=True)
    supplier_gstin_raw = Column(String(15), nullable=True)
    supplier_address_raw = Column(Text, nullable=True)

    customer_id = Column(String(36), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)
    customer_name_raw = Column(String(255), nullable=True)
    customer_gstin_raw = Column(String(15), nullable=True)
    customer_address_raw = Column(Text, nullable=True)

    currency = Column(String(10), default="INR", nullable=False)
    subtotal = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    taxable_amount = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    cgst = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    sgst = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    igst = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    total_tax = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    discount = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    other_charges = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    grand_total = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    payment_terms = Column(String(255), nullable=True)
    purchase_order_number = Column(String(100), nullable=True)
    status = Column(String(50), default="PENDING_APPROVAL", nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    # Relationships
    document = relationship("Document", back_populates="invoice")
    organization = relationship("Organization", back_populates="invoices")
    supplier = relationship("Supplier", back_populates="invoices")
    customer = relationship("Customer", back_populates="invoices")
    line_items = relationship("InvoiceLineItem", back_populates="invoice", cascade="all, delete-orphan")


class InvoiceLineItem(Base):
    __tablename__ = "invoice_line_items"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    invoice_id = Column(String(36), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    line_number = Column(Integer, default=1, nullable=False)
    description = Column(String(500), nullable=False)
    hsn_sac = Column(String(50), nullable=True)
    quantity = Column(Numeric(15, 3), default=Decimal("1.000"), nullable=False)
    unit = Column(String(20), nullable=True)
    unit_price = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    discount = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    tax_rate = Column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    tax_amount = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    line_total = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)

    invoice = relationship("Invoice", back_populates="line_items")


class ValidationResult(Base):
    __tablename__ = "validation_results"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id = Column(String(36), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=True)
    status = Column(String(50), default="PASSED", nullable=False)  # PASSED, WARNING, FAILED
    is_valid = Column(Boolean, default=True, nullable=False)
    errors = Column(JSON, default=list, nullable=False)
    warnings = Column(JSON, default=list, nullable=False)
    field_explanations = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    document = relationship("Document", back_populates="validations")


class DuplicateMatch(Base):
    __tablename__ = "duplicate_matches"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    matched_document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    match_type = Column(String(50), nullable=False)  # EXACT_HASH, SUPPLIER_INVOICE_NUM, FUZZY_DATE_AMOUNT, SIMILAR_CONTENT
    match_score = Column(Float, default=1.0, nullable=False)
    match_details = Column(JSON, default=dict, nullable=False)
    is_confirmed = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    document = relationship("Document", foreign_keys=[document_id], back_populates="duplicates")


class AnomalyFinding(Base):
    __tablename__ = "anomaly_findings"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id = Column(String(36), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=True)
    anomaly_type = Column(String(50), nullable=False)  # UNUSUAL_AMOUNT, REPEATED_NUMBER, TAX_MISMATCH, STATISTICAL_DEVIATION, SUSPICIOUS_PATTERN
    severity = Column(String(20), default="MEDIUM", nullable=False)  # LOW, MEDIUM, HIGH, CRITICAL
    description = Column(String(500), nullable=False)
    details = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    document = relationship("Document", back_populates="anomalies")


class AgentExecution(Base):
    __tablename__ = "agent_executions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name = Column(String(100), nullable=False, index=True)
    status = Column(String(50), default="COMPLETED", nullable=False)
    input_payload = Column(JSON, nullable=True)
    output_payload = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)
    latency_ms = Column(Integer, default=0, nullable=False)
    tokens_used = Column(Integer, default=0, nullable=False)
    cost_usd = Column(Numeric(10, 6), default=Decimal("0.000000"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    document = relationship("Document", back_populates="agent_executions")


class WorkflowCheckpoint(Base):
    __tablename__ = "workflow_checkpoints"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    thread_id = Column(String(100), nullable=False, index=True)
    checkpoint_state = Column(JSON, nullable=False)
    current_node = Column(String(100), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    invoice_id = Column(String(36), ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(50), default="PENDING", nullable=False, index=True)  # PENDING, APPROVED, REJECTED, REPROCESSING_REQUESTED
    assigned_reviewer_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    priority = Column(String(20), default="NORMAL", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    document = relationship("Document", back_populates="approval_request")
    history = relationship("ApprovalHistory", back_populates="approval_request", cascade="all, delete-orphan")


class ApprovalHistory(Base):
    __tablename__ = "approval_history"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    approval_request_id = Column(String(36), ForeignKey("approval_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    action = Column(String(50), nullable=False)  # APPROVE, REJECT, EDIT, REPROCESS
    comments = Column(Text, nullable=True)
    field_changes = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    approval_request = relationship("ApprovalRequest", back_populates="history")
    reviewer = relationship("User")


class ExportRecord(Base):
    __tablename__ = "exports"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    export_type = Column(String(50), nullable=False)  # INVOICES, EXPENSES, TAX_SUMMARY, SUPPLIERS
    format = Column(String(20), nullable=False)  # EXCEL, CSV, PDF, JSON
    file_path = Column(String(512), nullable=False)
    record_count = Column(Integer, default=0, nullable=False)
    filters = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(100), nullable=False, index=True)
    entity_type = Column(String(50), nullable=False)
    entity_id = Column(String(36), nullable=True)
    ip_address = Column(String(50), nullable=True)
    details = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    type = Column(String(20), default="INFO", nullable=False)  # INFO, SUCCESS, WARNING, ERROR
    is_read = Column(Boolean, default=False, nullable=False)
    link = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)


class OrganizationSetting(Base):
    __tablename__ = "organization_settings"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    ai_provider = Column(String(50), default="gemini", nullable=False)
    primary_provider = Column(String(50), default="gemini", nullable=False)
    fallback_provider = Column(String(50), default="groq", nullable=False)
    api_key_configured = Column(Boolean, default=False, nullable=False)
    gemini_api_key_masked = Column(String(100), nullable=True)
    groq_api_key_masked = Column(String(100), nullable=True)
    confidence_threshold = Column(Float, default=0.85, nullable=False)
    tax_tolerance = Column(Float, default=2.00, nullable=False)
    auto_approve_threshold = Column(Float, default=0.98, nullable=False)
    currency = Column(String(10), default="INR", nullable=False)
    monthly_budget_usd = Column(Float, default=100.0, nullable=False)
    tenant_disable_external_ai = Column(Boolean, default=False, nullable=False)
    consent_withdrawn = Column(Boolean, default=False, nullable=False)
    consent_withdrawn_at = Column(DateTime(timezone=True), nullable=True)
    retention_policy_days = Column(Integer, default=365, nullable=False)
    data_rights_contact_email = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    organization = relationship("Organization", back_populates="settings")


class Subscription(Base):
    __tablename__ = "subscriptions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    plan_tier = Column(String(50), default="STARTER", nullable=False)  # STARTER, PROFESSIONAL, ENTERPRISE
    status = Column(String(50), default="TRIAL", nullable=False, index=True)  # TRIAL, ACTIVE, PAST_DUE, CANCELLED, EXPIRED
    monthly_document_limit = Column(Integer, default=50, nullable=False)
    max_users_limit = Column(Integer, default=3, nullable=False)
    current_period_documents_used = Column(Integer, default=0, nullable=False)
    current_period_start = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    current_period_end = Column(DateTime(timezone=True), nullable=True)
    trial_ends_at = Column(DateTime(timezone=True), nullable=True)
    billing_cycle = Column(String(20), default="MONTHLY", nullable=False)
    price_amount = Column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    currency = Column(String(10), default="INR", nullable=False)
    razorpay_customer_id = Column(String(100), nullable=True)
    razorpay_subscription_id = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    organization = relationship("Organization", back_populates="subscription")


class OrganizationInvitation(Base):
    __tablename__ = "organization_invitations"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    email = Column(String(255), nullable=False, index=True)
    role = Column(String(50), default="Reviewer", nullable=False)  # Super Admin, Organization Owner, Administrator, Accountant, Reviewer, Read-only User
    invited_by_user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token = Column(String(100), unique=True, nullable=False, index=True)
    status = Column(String(50), default="PENDING", nullable=False, index=True)  # PENDING, ACCEPTED, EXPIRED, REVOKED
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    organization = relationship("Organization", back_populates="invitations")
    inviter = relationship("User")


class DataRightsRequest(Base):
    __tablename__ = "data_rights_requests"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    request_type = Column(String(50), nullable=False, index=True)  # CONSENT_WITHDRAWAL, CONSENT_GRANTED, DATA_EXPORT, DATA_DELETION, RETENTION_UPDATE
    status = Column(String(50), default="PENDING", nullable=False, index=True)  # PENDING, PROCESSING, COMPLETED, REJECTED
    details = Column(JSON, default=dict, nullable=False)
    requested_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    processed_by = Column(String(36), nullable=True)
    notes = Column(Text, nullable=True)

    organization = relationship("Organization", back_populates="data_rights_requests")
    user = relationship("User")


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    jti = Column(String(64), unique=True, nullable=False, index=True)
    token_type = Column(String(32), default="refresh", nullable=False)  # "refresh", "download_token", etc.
    expires_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


# =====================================================================
# GimBooks Business Suite Models (Billing, Inventory, Parties, Expenses)
# =====================================================================

class InventoryItem(Base):
    __tablename__ = "inventory_items"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False, index=True)
    sku = Column(String(100), nullable=True)
    hsn_sac = Column(String(50), nullable=True)
    category = Column(String(100), default="General", nullable=False)
    unit = Column(String(20), default="PCS", nullable=False)
    item_type = Column(String(20), default="GOODS", nullable=False)  # GOODS, SERVICE
    sale_price = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    purchase_price = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    tax_rate = Column(Numeric(5, 2), default=Decimal("18.00"), nullable=False)
    current_stock = Column(Numeric(15, 3), default=Decimal("0.000"), nullable=False)
    low_stock_threshold = Column(Numeric(15, 3), default=Decimal("5.000"), nullable=False)
    batch_number = Column(String(100), nullable=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class Party(Base):
    __tablename__ = "parties"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(255), nullable=False, index=True)
    party_type = Column(String(20), default="CUSTOMER", nullable=False, index=True)  # CUSTOMER, SUPPLIER, BOTH
    gstin = Column(String(15), nullable=True, index=True)
    pan = Column(String(10), nullable=True)
    phone = Column(String(50), nullable=True)
    email = Column(String(255), nullable=True)
    address = Column(Text, nullable=True)
    city = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    pincode = Column(String(10), nullable=True)
    opening_balance = Column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    current_balance = Column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)  # +ve = Receivable, -ve = Payable
    credit_limit = Column(Numeric(18, 2), default=Decimal("0.00"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    transactions = relationship("PartyTransaction", back_populates="party", cascade="all, delete-orphan")


class SalesDocument(Base):
    __tablename__ = "sales_documents"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    document_type = Column(String(40), default="TAX_INVOICE", nullable=False, index=True)
    # TAX_INVOICE, QUOTATION, PROFORMA_INVOICE, DELIVERY_CHALLAN, PURCHASE_ORDER, CREDIT_NOTE, DEBIT_NOTE, BILL_OF_SUPPLY
    document_number = Column(String(100), nullable=False, index=True)
    document_date = Column(String(50), nullable=False)
    due_date = Column(String(50), nullable=True)

    party_id = Column(String(36), ForeignKey("parties.id", ondelete="SET NULL"), nullable=True, index=True)
    party_name = Column(String(255), nullable=False)
    party_gstin = Column(String(15), nullable=True)
    party_address = Column(Text, nullable=True)
    party_state = Column(String(100), nullable=True)
    party_phone = Column(String(50), nullable=True)
    place_of_supply = Column(String(100), nullable=True)
    is_interstate = Column(Boolean, default=False, nullable=False)

    subtotal = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    discount = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    taxable_amount = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    cgst = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    sgst = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    igst = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    total_tax = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    round_off = Column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    grand_total = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    amount_paid = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    payment_status = Column(String(20), default="UNPAID", nullable=False)  # UNPAID, PARTIAL, PAID
    status = Column(String(30), default="ISSUED", nullable=False)  # DRAFT, ISSUED, CONVERTED, CANCELLED
    converted_from_id = Column(String(36), nullable=True)
    notes = Column(Text, nullable=True)
    terms = Column(Text, nullable=True)

    # E-Way Bill & E-Invoice Fields
    ewb_number = Column(String(50), nullable=True)
    ewb_date = Column(String(50), nullable=True)
    ewb_valid_upto = Column(String(50), nullable=True)
    transporter_name = Column(String(255), nullable=True)
    vehicle_number = Column(String(50), nullable=True)
    transport_mode = Column(String(20), nullable=True)  # ROAD, RAIL, AIR, SHIP
    distance_km = Column(Integer, nullable=True)
    from_pincode = Column(String(10), nullable=True)
    to_pincode = Column(String(10), nullable=True)
    irn_number = Column(String(128), nullable=True)
    ack_number = Column(String(50), nullable=True)
    ack_date = Column(String(50), nullable=True)

    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    items = relationship("SalesDocumentItem", back_populates="sales_document", cascade="all, delete-orphan")


class SalesDocumentItem(Base):
    __tablename__ = "sales_document_items"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    sales_document_id = Column(String(36), ForeignKey("sales_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    inventory_item_id = Column(String(36), ForeignKey("inventory_items.id", ondelete="SET NULL"), nullable=True)
    line_number = Column(Integer, default=1, nullable=False)
    item_name = Column(String(255), nullable=False)
    hsn_sac = Column(String(50), nullable=True)
    quantity = Column(Numeric(15, 3), default=Decimal("1.000"), nullable=False)
    unit = Column(String(20), default="PCS", nullable=False)
    unit_price = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    discount_percent = Column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    tax_rate = Column(Numeric(5, 2), default=Decimal("18.00"), nullable=False)
    taxable_value = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    cgst_amount = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    sgst_amount = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    igst_amount = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    line_total = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)

    sales_document = relationship("SalesDocument", back_populates="items")


class PartyTransaction(Base):
    __tablename__ = "party_transactions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    party_id = Column(String(36), ForeignKey("parties.id", ondelete="CASCADE"), nullable=False, index=True)
    transaction_type = Column(String(30), nullable=False, index=True)  # PAYMENT_IN, PAYMENT_OUT, SALE_INVOICE, PURCHASE_BILL, ADJUSTMENT
    amount = Column(Numeric(15, 2), nullable=False)
    payment_mode = Column(String(30), default="UPI", nullable=False)  # CASH, UPI, BANK_TRANSFER, CHEQUE, CARD, INVOICE
    reference_number = Column(String(100), nullable=True)
    sales_document_id = Column(String(36), ForeignKey("sales_documents.id", ondelete="SET NULL"), nullable=True)
    transaction_date = Column(String(50), nullable=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    party = relationship("Party", back_populates="transactions")


class BusinessExpense(Base):
    __tablename__ = "business_expenses"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(255), nullable=False)
    category = Column(String(50), default="OFFICE_SUPPLIES", nullable=False, index=True)
    vendor_name = Column(String(255), nullable=True)
    vendor_gstin = Column(String(15), nullable=True)
    expense_date = Column(String(50), nullable=False, index=True)
    amount = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    gst_rate = Column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    gst_amount = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    total_amount = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    is_gst_eligible = Column(Boolean, default=False, nullable=False)
    payment_mode = Column(String(30), default="UPI", nullable=False)  # CASH, UPI, BANK_TRANSFER, CARD
    reference_no = Column(String(100), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


# =====================================================================
# External Integrations & Intellekt Academy Fee Billing Models
# =====================================================================

class ApiKey(Base):
    __tablename__ = "api_keys"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    key_prefix = Column(String(20), nullable=False)
    key_hash = Column(String(64), unique=True, nullable=False, index=True)
    scopes = Column(JSON, default=list, nullable=False)  # e.g. ["academy:write", "academy:read"]
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_by_user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class InvoiceSequence(Base):
    __tablename__ = "invoice_sequences"
    __table_args__ = (
        UniqueConstraint("organization_id", "series_key", name="uq_org_series_key"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    series_key = Column(String(60), nullable=False, index=True)  # e.g. IA-RCP-2026, IA-INV-2026, MOCK-RCP-2026
    last_number = Column(Integer, default=0, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class AcademyIntegrationConfig(Base):
    __tablename__ = "academy_integration_configs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    academy_name = Column(String(255), default="Intellekt Academy", nullable=False)
    academy_gstin = Column(String(15), nullable=True)
    academy_address = Column(Text, nullable=True)
    academy_phone = Column(String(50), nullable=True)
    academy_email = Column(String(255), nullable=True)
    gst_enabled = Column(Boolean, default=False, nullable=False)
    default_gst_rate = Column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    sac_code = Column(String(20), default="999293", nullable=False)
    acknowledgement_verified = Column(Boolean, default=False, nullable=False)
    production_acknowledgements_enabled = Column(Boolean, default=False, nullable=False)
    accounting_verified = Column(Boolean, default=False, nullable=False)
    production_invoicing_enabled = Column(Boolean, default=False, nullable=False)
    verified_by_user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    verified_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class StudentFeeAccount(Base):
    __tablename__ = "student_fee_accounts"
    __table_args__ = (
        UniqueConstraint("organization_id", "ia_admission_number", "is_mock", name="uq_org_student_mock"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    ia_admission_number = Column(String(100), nullable=False, index=True)
    roll_number = Column(String(100), nullable=True, index=True)
    is_mock = Column(Boolean, default=False, nullable=False, index=True)
    academy_name = Column(String(255), nullable=False)
    student_name = Column(String(255), nullable=False)
    parent_name = Column(String(255), nullable=True)
    class_board = Column(String(150), nullable=False)
    board = Column(String(100), nullable=True)
    student_class = Column(String(100), nullable=True)
    subjects = Column(String(255), nullable=True)
    academic_year = Column(String(50), nullable=True)
    total_agreed_fee = Column(Numeric(15, 2), nullable=False)
    total_paid_amount = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    remaining_balance = Column(Numeric(15, 2), nullable=False)
    last_installment_number = Column(Integer, default=0, nullable=False)
    next_payment_due_date = Column(String(50), nullable=True)
    primary_sales_document_id = Column(String(36), ForeignKey("sales_documents.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    receipts = relationship("AcademyPaymentReceipt", back_populates="student_account", cascade="all, delete-orphan")


class AcademyPaymentReceipt(Base):
    __tablename__ = "academy_payment_receipts"
    __table_args__ = (
        UniqueConstraint("organization_id", "invoice_number", name="uq_org_academy_invoice_num"),
        UniqueConstraint("organization_id", "transaction_reference", "is_mock", name="uq_org_txn_ref_mock"),
        UniqueConstraint("organization_id", "automation_event_id", "is_mock", name="uq_org_auto_event_mock"),
        UniqueConstraint("organization_id", "idempotency_key", "is_mock", name="uq_org_idemp_key_mock"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    student_account_id = Column(String(36), ForeignKey("student_fee_accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    sales_document_id = Column(String(36), ForeignKey("sales_documents.id", ondelete="SET NULL"), nullable=True)
    invoice_number = Column(String(100), nullable=False, index=True)
    document_type = Column(String(40), default="FEE_RECEIPT", nullable=False)  # PAYMENT_ACKNOWLEDGEMENT, FEE_RECEIPT, TAX_INVOICE, BILL_OF_SUPPLY, TEST_RECEIPT
    is_gst_applicable = Column(Boolean, default=False, nullable=False)
    gst_rate = Column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    is_interstate = Column(Boolean, default=False, nullable=False)
    taxable_amount = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    cgst = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    sgst = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    igst = Column(Numeric(15, 2), default=Decimal("0.00"), nullable=False)
    previously_paid_snapshot = Column(Numeric(15, 2), nullable=True)
    payment_amount = Column(Numeric(15, 2), nullable=False)
    total_paid_snapshot = Column(Numeric(15, 2), nullable=False)
    remaining_balance_snapshot = Column(Numeric(15, 2), nullable=False)
    payment_method = Column(String(50), nullable=True)
    transaction_reference = Column(String(150), nullable=True, index=True)
    automation_event_id = Column(String(150), nullable=True, index=True)
    idempotency_key = Column(String(150), nullable=False, index=True)
    payload_fingerprint = Column(String(64), nullable=False)
    installment_number = Column(Integer, nullable=False)
    payment_date = Column(String(50), nullable=True)
    payment_detection_timestamp = Column(String(64), nullable=True)
    next_payment_due_date = Column(String(50), nullable=True)
    verification_status = Column(String(150), nullable=True)
    subjects = Column(String(255), nullable=True)
    academic_year = Column(String(50), nullable=True)
    signature_label = Column(String(150), nullable=True)
    pdf_storage_path = Column(String(512), nullable=False)
    pdf_sha256 = Column(String(64), nullable=False)
    is_mock = Column(Boolean, default=False, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    student_account = relationship("StudentFeeAccount", back_populates="receipts")
    pdf_blob = relationship("AcademyPdfBlob", back_populates="receipt", uselist=False, cascade="all, delete-orphan")


class AcademyPdfBlob(Base):
    __tablename__ = "academy_pdf_blobs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    receipt_id = Column(String(36), ForeignKey("academy_payment_receipts.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    file_name = Column(String(255), nullable=False)
    content_type = Column(String(100), default="application/pdf", nullable=False)
    pdf_bytes = Column(LargeBinary, nullable=False)  # Stored as PostgreSQL BYTEA
    sha256 = Column(String(64), nullable=False)
    byte_size = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    receipt = relationship("AcademyPaymentReceipt", back_populates="pdf_blob")





