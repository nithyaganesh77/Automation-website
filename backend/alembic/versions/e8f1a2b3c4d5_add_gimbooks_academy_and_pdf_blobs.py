"""add_gimbooks_academy_and_pdf_blobs

Revision ID: e8f1a2b3c4d5
Revises: cf29860092de
Create Date: 2026-12-02 12:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e8f1a2b3c4d5'
down_revision: Union[str, Sequence[str], None] = 'cf29860092de'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create persistent security, GimBooks, Academy integration, and BYTEA PDF tables."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if 'revoked_tokens' not in existing:
        op.create_table(
            'revoked_tokens',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('jti', sa.String(length=64), nullable=False),
            sa.Column('token_type', sa.String(length=32), nullable=False),
            sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('jti'),
        )
        op.create_index('ix_revoked_tokens_jti', 'revoked_tokens', ['jti'], unique=True)

    if 'inventory_items' not in existing:
        op.create_table(
            'inventory_items',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('organization_id', sa.String(length=36), nullable=False),
            sa.Column('name', sa.String(length=255), nullable=False),
            sa.Column('sku', sa.String(length=100), nullable=True),
            sa.Column('hsn_sac', sa.String(length=50), nullable=True),
            sa.Column('category', sa.String(length=100), nullable=False),
            sa.Column('unit', sa.String(length=20), nullable=False),
            sa.Column('item_type', sa.String(length=20), nullable=False),
            sa.Column('sale_price', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('purchase_price', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('tax_rate', sa.Numeric(precision=5, scale=2), nullable=False),
            sa.Column('current_stock', sa.Numeric(precision=15, scale=3), nullable=False),
            sa.Column('low_stock_threshold', sa.Numeric(precision=15, scale=3), nullable=False),
            sa.Column('batch_number', sa.String(length=100), nullable=True),
            sa.Column('description', sa.Text(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_inventory_items_organization_id', 'inventory_items', ['organization_id'])

    if 'parties' not in existing:
        op.create_table(
            'parties',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('organization_id', sa.String(length=36), nullable=False),
            sa.Column('name', sa.String(length=255), nullable=False),
            sa.Column('party_type', sa.String(length=20), nullable=False),
            sa.Column('gstin', sa.String(length=15), nullable=True),
            sa.Column('pan', sa.String(length=10), nullable=True),
            sa.Column('phone', sa.String(length=50), nullable=True),
            sa.Column('email', sa.String(length=255), nullable=True),
            sa.Column('address', sa.Text(), nullable=True),
            sa.Column('city', sa.String(length=100), nullable=True),
            sa.Column('state', sa.String(length=100), nullable=True),
            sa.Column('pincode', sa.String(length=10), nullable=True),
            sa.Column('opening_balance', sa.Numeric(precision=18, scale=2), nullable=False),
            sa.Column('current_balance', sa.Numeric(precision=18, scale=2), nullable=False),
            sa.Column('credit_limit', sa.Numeric(precision=18, scale=2), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_parties_organization_id', 'parties', ['organization_id'])

    if 'sales_documents' not in existing:
        op.create_table(
            'sales_documents',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('organization_id', sa.String(length=36), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=True),
            sa.Column('document_type', sa.String(length=40), nullable=False),
            sa.Column('document_number', sa.String(length=100), nullable=False),
            sa.Column('document_date', sa.String(length=50), nullable=False),
            sa.Column('due_date', sa.String(length=50), nullable=True),
            sa.Column('party_id', sa.String(length=36), nullable=True),
            sa.Column('party_name', sa.String(length=255), nullable=False),
            sa.Column('party_gstin', sa.String(length=15), nullable=True),
            sa.Column('party_address', sa.Text(), nullable=True),
            sa.Column('party_state', sa.String(length=100), nullable=True),
            sa.Column('party_phone', sa.String(length=50), nullable=True),
            sa.Column('place_of_supply', sa.String(length=100), nullable=True),
            sa.Column('is_interstate', sa.Boolean(), nullable=False),
            sa.Column('subtotal', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('discount', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('taxable_amount', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('cgst', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('sgst', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('igst', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('total_tax', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('round_off', sa.Numeric(precision=10, scale=2), nullable=False),
            sa.Column('grand_total', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('amount_paid', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('payment_status', sa.String(length=20), nullable=False),
            sa.Column('status', sa.String(length=30), nullable=False),
            sa.Column('converted_from_id', sa.String(length=36), nullable=True),
            sa.Column('notes', sa.Text(), nullable=True),
            sa.Column('terms', sa.Text(), nullable=True),
            sa.Column('ewb_number', sa.String(length=50), nullable=True),
            sa.Column('ewb_date', sa.String(length=50), nullable=True),
            sa.Column('ewb_valid_upto', sa.String(length=50), nullable=True),
            sa.Column('transporter_name', sa.String(length=255), nullable=True),
            sa.Column('vehicle_number', sa.String(length=50), nullable=True),
            sa.Column('transport_mode', sa.String(length=20), nullable=True),
            sa.Column('distance_km', sa.Integer(), nullable=True),
            sa.Column('from_pincode', sa.String(length=10), nullable=True),
            sa.Column('to_pincode', sa.String(length=10), nullable=True),
            sa.Column('irn_number', sa.String(length=128), nullable=True),
            sa.Column('ack_number', sa.String(length=50), nullable=True),
            sa.Column('ack_date', sa.String(length=50), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['party_id'], ['parties.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_sales_documents_organization_id', 'sales_documents', ['organization_id'])

    if 'sales_document_items' not in existing:
        op.create_table(
            'sales_document_items',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('sales_document_id', sa.String(length=36), nullable=False),
            sa.Column('inventory_item_id', sa.String(length=36), nullable=True),
            sa.Column('line_number', sa.Integer(), nullable=False),
            sa.Column('item_name', sa.String(length=255), nullable=False),
            sa.Column('hsn_sac', sa.String(length=50), nullable=True),
            sa.Column('quantity', sa.Numeric(precision=15, scale=3), nullable=False),
            sa.Column('unit', sa.String(length=20), nullable=False),
            sa.Column('unit_price', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('discount_percent', sa.Numeric(precision=5, scale=2), nullable=False),
            sa.Column('tax_rate', sa.Numeric(precision=5, scale=2), nullable=False),
            sa.Column('taxable_value', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('cgst_amount', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('sgst_amount', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('igst_amount', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('line_total', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.ForeignKeyConstraint(['inventory_item_id'], ['inventory_items.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['sales_document_id'], ['sales_documents.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'party_transactions' not in existing:
        op.create_table(
            'party_transactions',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('organization_id', sa.String(length=36), nullable=False),
            sa.Column('party_id', sa.String(length=36), nullable=False),
            sa.Column('transaction_type', sa.String(length=30), nullable=False),
            sa.Column('amount', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('payment_mode', sa.String(length=30), nullable=False),
            sa.Column('reference_number', sa.String(length=100), nullable=True),
            sa.Column('sales_document_id', sa.String(length=36), nullable=True),
            sa.Column('transaction_date', sa.String(length=50), nullable=False),
            sa.Column('notes', sa.Text(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['party_id'], ['parties.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['sales_document_id'], ['sales_documents.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'business_expenses' not in existing:
        op.create_table(
            'business_expenses',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('organization_id', sa.String(length=36), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=True),
            sa.Column('title', sa.String(length=255), nullable=False),
            sa.Column('category', sa.String(length=50), nullable=False),
            sa.Column('vendor_name', sa.String(length=255), nullable=True),
            sa.Column('vendor_gstin', sa.String(length=15), nullable=True),
            sa.Column('expense_date', sa.String(length=50), nullable=False),
            sa.Column('amount', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('gst_rate', sa.Numeric(precision=5, scale=2), nullable=False),
            sa.Column('gst_amount', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('total_amount', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('is_gst_eligible', sa.Boolean(), nullable=False),
            sa.Column('payment_mode', sa.String(length=30), nullable=False),
            sa.Column('reference_no', sa.String(length=100), nullable=True),
            sa.Column('notes', sa.Text(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'api_keys' not in existing:
        op.create_table(
            'api_keys',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('organization_id', sa.String(length=36), nullable=False),
            sa.Column('name', sa.String(length=150), nullable=False),
            sa.Column('key_prefix', sa.String(length=20), nullable=False),
            sa.Column('key_hash', sa.String(length=64), nullable=False),
            sa.Column('scopes', sa.JSON(), nullable=False),
            sa.Column('is_active', sa.Boolean(), nullable=False),
            sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('created_by_user_id', sa.String(length=36), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('key_hash'),
        )
        op.create_index('ix_api_keys_organization_id', 'api_keys', ['organization_id'])
        op.create_index('ix_api_keys_key_hash', 'api_keys', ['key_hash'], unique=True)

    if 'invoice_sequences' not in existing:
        op.create_table(
            'invoice_sequences',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('organization_id', sa.String(length=36), nullable=False),
            sa.Column('series_key', sa.String(length=60), nullable=False),
            sa.Column('last_number', sa.Integer(), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('organization_id', 'series_key', name='uq_org_series_key'),
        )

    if 'academy_integration_configs' not in existing:
        op.create_table(
            'academy_integration_configs',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('organization_id', sa.String(length=36), nullable=False),
            sa.Column('academy_name', sa.String(length=255), nullable=False),
            sa.Column('academy_gstin', sa.String(length=15), nullable=True),
            sa.Column('academy_address', sa.Text(), nullable=True),
            sa.Column('academy_phone', sa.String(length=50), nullable=True),
            sa.Column('academy_email', sa.String(length=255), nullable=True),
            sa.Column('gst_enabled', sa.Boolean(), nullable=False),
            sa.Column('default_gst_rate', sa.Numeric(precision=5, scale=2), nullable=False),
            sa.Column('sac_code', sa.String(length=20), nullable=False),
            sa.Column('accounting_verified', sa.Boolean(), nullable=False),
            sa.Column('production_invoicing_enabled', sa.Boolean(), nullable=False),
            sa.Column('verified_by_user_id', sa.String(length=36), nullable=True),
            sa.Column('verified_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['verified_by_user_id'], ['users.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('organization_id'),
        )

    if 'student_fee_accounts' not in existing:
        op.create_table(
            'student_fee_accounts',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('organization_id', sa.String(length=36), nullable=False),
            sa.Column('ia_admission_number', sa.String(length=100), nullable=False),
            sa.Column('is_mock', sa.Boolean(), nullable=False),
            sa.Column('academy_name', sa.String(length=255), nullable=False),
            sa.Column('student_name', sa.String(length=255), nullable=False),
            sa.Column('parent_name', sa.String(length=255), nullable=False),
            sa.Column('class_board', sa.String(length=150), nullable=False),
            sa.Column('total_agreed_fee', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('total_paid_amount', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('remaining_balance', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('last_installment_number', sa.Integer(), nullable=False),
            sa.Column('next_payment_due_date', sa.String(length=50), nullable=True),
            sa.Column('primary_sales_document_id', sa.String(length=36), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['primary_sales_document_id'], ['sales_documents.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('organization_id', 'ia_admission_number', 'is_mock', name='uq_org_student_mock'),
        )
        op.create_index('ix_student_fee_accounts_organization_id', 'student_fee_accounts', ['organization_id'])
        op.create_index('ix_student_fee_accounts_ia_admission_number', 'student_fee_accounts', ['ia_admission_number'])

    if 'academy_payment_receipts' not in existing:
        op.create_table(
            'academy_payment_receipts',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('organization_id', sa.String(length=36), nullable=False),
            sa.Column('student_account_id', sa.String(length=36), nullable=False),
            sa.Column('sales_document_id', sa.String(length=36), nullable=True),
            sa.Column('invoice_number', sa.String(length=100), nullable=False),
            sa.Column('document_type', sa.String(length=40), nullable=False),
            sa.Column('is_gst_applicable', sa.Boolean(), nullable=False),
            sa.Column('gst_rate', sa.Numeric(precision=5, scale=2), nullable=False),
            sa.Column('is_interstate', sa.Boolean(), nullable=False),
            sa.Column('taxable_amount', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('cgst', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('sgst', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('igst', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('payment_amount', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('total_paid_snapshot', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('remaining_balance_snapshot', sa.Numeric(precision=15, scale=2), nullable=False),
            sa.Column('payment_method', sa.String(length=50), nullable=False),
            sa.Column('transaction_reference', sa.String(length=150), nullable=False),
            sa.Column('idempotency_key', sa.String(length=150), nullable=False),
            sa.Column('payload_fingerprint', sa.String(length=64), nullable=False),
            sa.Column('installment_number', sa.Integer(), nullable=False),
            sa.Column('payment_date', sa.String(length=50), nullable=False),
            sa.Column('next_payment_due_date', sa.String(length=50), nullable=True),
            sa.Column('pdf_storage_path', sa.String(length=512), nullable=False),
            sa.Column('pdf_sha256', sa.String(length=64), nullable=False),
            sa.Column('is_mock', sa.Boolean(), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['sales_document_id'], ['sales_documents.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['student_account_id'], ['student_fee_accounts.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('organization_id', 'idempotency_key', 'is_mock', name='uq_org_idemp_key_mock'),
            sa.UniqueConstraint('organization_id', 'invoice_number', name='uq_org_academy_invoice_num'),
            sa.UniqueConstraint('organization_id', 'transaction_reference', 'is_mock', name='uq_org_txn_ref_mock'),
        )
        op.create_index('ix_academy_payment_receipts_organization_id', 'academy_payment_receipts', ['organization_id'])
        op.create_index('ix_academy_payment_receipts_txn_ref', 'academy_payment_receipts', ['transaction_reference'])

    if 'academy_pdf_blobs' not in existing:
        op.create_table(
            'academy_pdf_blobs',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('organization_id', sa.String(length=36), nullable=False),
            sa.Column('receipt_id', sa.String(length=36), nullable=False),
            sa.Column('file_name', sa.String(length=255), nullable=False),
            sa.Column('content_type', sa.String(length=100), nullable=False),
            sa.Column('pdf_bytes', sa.LargeBinary(), nullable=False),
            sa.Column('sha256', sa.String(length=64), nullable=False),
            sa.Column('byte_size', sa.Integer(), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['receipt_id'], ['academy_payment_receipts.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('receipt_id'),
        )
        op.create_index('ix_academy_pdf_blobs_organization_id', 'academy_pdf_blobs', ['organization_id'])
        op.create_index('ix_academy_pdf_blobs_receipt_id', 'academy_pdf_blobs', ['receipt_id'], unique=True)


def downgrade() -> None:
    """Rollback tables introduced in this revision."""
    for tbl in [
        'academy_pdf_blobs',
        'academy_payment_receipts',
        'student_fee_accounts',
        'academy_integration_configs',
        'invoice_sequences',
        'api_keys',
        'business_expenses',
        'party_transactions',
        'sales_document_items',
        'sales_documents',
        'parties',
        'inventory_items',
        'revoked_tokens',
    ]:
        op.drop_table(tbl)
