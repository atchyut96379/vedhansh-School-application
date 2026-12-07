"""Add online payment orders and allow online fee receipts"""
from alembic import op
import sqlalchemy as sa


revision = "0044_payment_orders"
down_revision = "0043_school_operations"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("fee_payments") as batch:
        batch.drop_constraint("ck_fee_payment_method", type_="check")
        batch.create_check_constraint(
            "ck_fee_payment_method",
            "method IN ('Cash', 'Bank transfer', 'Cheque', 'Online')",
        )
    op.create_table(
        "payment_orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("purpose", sa.String(length=8), nullable=False),
        sa.Column("charge_id", sa.Uuid(), nullable=True),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("provider", sa.String(length=16), nullable=False),
        sa.Column("provider_order_id", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=80), nullable=False),
        sa.Column("fee_payment_id", sa.Uuid(), nullable=True),
        sa.Column("other_payment_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("purpose IN ('fee', 'other')", name="ck_payment_purpose"),
        sa.CheckConstraint("status IN ('pending', 'paid', 'failed')", name="ck_payment_status"),
        sa.CheckConstraint("provider IN ('sandbox', 'razorpay')", name="ck_payment_provider"),
        sa.CheckConstraint("amount_paise > 0", name="ck_payment_order_amount"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"]),
        sa.ForeignKeyConstraint(["charge_id"], ["other_charges.id"]),
        sa.ForeignKeyConstraint(["fee_payment_id"], ["fee_payments.id"]),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(["other_payment_id"], ["other_payments.id"]),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "idempotency_key", name="uq_payment_idempotency"),
        sa.UniqueConstraint("provider_order_id", name="uq_provider_order"),
    )
    op.create_table(
        "payment_webhooks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.String(length=80), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["order_id"], ["payment_orders.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id"),
    )


def downgrade():
    op.drop_table("payment_webhooks")
    op.drop_table("payment_orders")
    with op.batch_alter_table("fee_payments") as batch:
        batch.drop_constraint("ck_fee_payment_method", type_="check")
        batch.create_check_constraint(
            "ck_fee_payment_method",
            "method IN ('Cash', 'Bank transfer', 'Cheque')",
        )
