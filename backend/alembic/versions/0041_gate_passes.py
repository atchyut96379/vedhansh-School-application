"""Add gate passes and student pickup requests"""
from alembic import op
import sqlalchemy as sa


revision = "0041_gate_passes"
down_revision = "0040_employee_attendance"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "gate_passes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("request_type", sa.String(length=24), nullable=False),
        sa.Column("person_name", sa.String(length=160), nullable=False),
        sa.Column("relationship", sa.String(length=80), nullable=False),
        sa.Column("contact", sa.String(length=32), nullable=False),
        sa.Column("pickup_on", sa.Date(), nullable=False),
        sa.Column("pickup_minute", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=2000), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("decision_note", sa.String(length=1000), nullable=False),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("credential", sa.String(length=6), nullable=True),
        sa.Column("credential_attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("request_type IN ('Pickup', 'Early departure')", name="ck_gate_pass_type"),
        sa.CheckConstraint(
            "status IN ('Pending', 'Approved', 'Rejected', 'Cancelled', 'Expired', 'Completed')",
            name="ck_gate_pass_status",
        ),
        sa.CheckConstraint("pickup_minute BETWEEN 0 AND 1439", name="ck_gate_pass_minute"),
        sa.CheckConstraint("credential_attempts >= 0", name="ck_gate_pass_attempts"),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
        sa.ForeignKeyConstraint(["requested_by"], ["accounts.id"]),
        sa.ForeignKeyConstraint(["decided_by"], ["accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_gate_passes_school_student", "gate_passes", ["institution_id", "student_id", "pickup_on"])


def downgrade():
    op.drop_index("ix_gate_passes_school_student", table_name="gate_passes")
    op.drop_table("gate_passes")
