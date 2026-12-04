"""add_academy_acknowledgement_and_retention_fields

Revision ID: f2b3c4d5e6a7
Revises: e8f1a2b3c4d5
Create Date: 2026-12-04 19:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f2b3c4d5e6a7"
down_revision: Union[str, Sequence[str], None] = "e8f1a2b3c4d5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _col_names(inspector, table_name: str) -> set[str]:
    return {col["name"] for col in inspector.get_columns(table_name)}


def _uq_names(inspector, table_name: str) -> set[str]:
    return {uq["name"] for uq in inspector.get_unique_constraints(table_name) if uq.get("name")}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "academy_integration_configs" in tables:
        cols = _col_names(inspector, "academy_integration_configs")
        with op.batch_alter_table("academy_integration_configs") as batch:
            if "acknowledgement_verified" not in cols:
                batch.add_column(
                    sa.Column("acknowledgement_verified", sa.Boolean(), nullable=False, server_default=sa.false())
                )
            if "production_acknowledgements_enabled" not in cols:
                batch.add_column(
                    sa.Column(
                        "production_acknowledgements_enabled",
                        sa.Boolean(),
                        nullable=False,
                        server_default=sa.false(),
                    )
                )

    if "student_fee_accounts" in tables:
        cols = _col_names(inspector, "student_fee_accounts")
        with op.batch_alter_table("student_fee_accounts") as batch:
            batch.alter_column("parent_name", existing_type=sa.String(length=255), nullable=True)
            for col_name, col_type in [
                ("roll_number", sa.String(length=100)),
                ("board", sa.String(length=100)),
                ("student_class", sa.String(length=100)),
                ("subjects", sa.String(length=255)),
                ("academic_year", sa.String(length=50)),
            ]:
                if col_name not in cols:
                    batch.add_column(sa.Column(col_name, col_type, nullable=True))

    if "academy_payment_receipts" in tables:
        cols = _col_names(inspector, "academy_payment_receipts")
        uqs = _uq_names(inspector, "academy_payment_receipts")
        with op.batch_alter_table("academy_payment_receipts") as batch:
            batch.alter_column("payment_method", existing_type=sa.String(length=50), nullable=True)
            batch.alter_column("transaction_reference", existing_type=sa.String(length=150), nullable=True)
            batch.alter_column("payment_date", existing_type=sa.String(length=50), nullable=True)
            for col_name, col_type in [
                ("previously_paid_snapshot", sa.Numeric(precision=15, scale=2)),
                ("automation_event_id", sa.String(length=150)),
                ("payment_detection_timestamp", sa.String(length=64)),
                ("verification_status", sa.String(length=150)),
                ("subjects", sa.String(length=255)),
                ("academic_year", sa.String(length=50)),
                ("signature_label", sa.String(length=150)),
            ]:
                if col_name not in cols:
                    batch.add_column(sa.Column(col_name, col_type, nullable=True))
            if "uq_org_auto_event_mock" not in uqs:
                batch.create_unique_constraint(
                    "uq_org_auto_event_mock",
                    ["organization_id", "automation_event_id", "is_mock"],
                )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "academy_payment_receipts" in tables:
        cols = _col_names(inspector, "academy_payment_receipts")
        uqs = _uq_names(inspector, "academy_payment_receipts")
        with op.batch_alter_table("academy_payment_receipts") as batch:
            if "uq_org_auto_event_mock" in uqs:
                batch.drop_constraint("uq_org_auto_event_mock", type_="unique")
            for col_name in [
                "signature_label",
                "academic_year",
                "subjects",
                "verification_status",
                "payment_detection_timestamp",
                "automation_event_id",
                "previously_paid_snapshot",
            ]:
                if col_name in cols:
                    batch.drop_column(col_name)

    if "student_fee_accounts" in tables:
        cols = _col_names(inspector, "student_fee_accounts")
        with op.batch_alter_table("student_fee_accounts") as batch:
            for col_name in ["academic_year", "subjects", "student_class", "board", "roll_number"]:
                if col_name in cols:
                    batch.drop_column(col_name)

    if "academy_integration_configs" in tables:
        cols = _col_names(inspector, "academy_integration_configs")
        with op.batch_alter_table("academy_integration_configs") as batch:
            for col_name in ["production_acknowledgements_enabled", "acknowledgement_verified"]:
                if col_name in cols:
                    batch.drop_column(col_name)
