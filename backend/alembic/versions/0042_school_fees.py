"""Add school fee charges and offline receipts"""
from alembic import op
import sqlalchemy as sa


revision = "0042_school_fees"
down_revision = "0041_gate_passes"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "fee_charges",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("year_id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(length=24), nullable=False),
        sa.Column("label", sa.String(length=160), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "category IN ('Admission', 'Tuition', 'Term', 'Examination', 'Transport', 'Library', 'Activity', 'Hostel', 'Uniform', 'Books', 'Other')",
            name="ck_fee_charge_category",
        ),
        sa.CheckConstraint("amount_paise > 0", name="ck_fee_charge_amount"),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_fee_charges_student", "fee_charges", ["institution_id", "student_id", "due_on"])
    op.create_table(
        "fee_payments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("year_id", sa.Uuid(), nullable=False),
        sa.Column("amount_paise", sa.Integer(), nullable=False),
        sa.Column("method", sa.String(length=24), nullable=False),
        sa.Column("reference", sa.String(length=160), nullable=False),
        sa.Column("receipt_number", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(length=1000), nullable=False),
        sa.Column("recorded_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("method IN ('Cash', 'Bank transfer', 'Cheque')", name="ck_fee_payment_method"),
        sa.CheckConstraint("amount_paise > 0", name="ck_fee_payment_amount"),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
        sa.ForeignKeyConstraint(["recorded_by"], ["accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("institution_id", "receipt_number", name="uq_fee_receipt_number"),
    )
    op.create_index("ix_fee_payments_student", "fee_payments", ["institution_id", "student_id"])


def downgrade():
    op.drop_index("ix_fee_payments_student", table_name="fee_payments")
    op.drop_table("fee_payments")
    op.drop_index("ix_fee_charges_student", table_name="fee_charges")
    op.drop_table("fee_charges")
