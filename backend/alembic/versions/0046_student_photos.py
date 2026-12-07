"""Add a portrait for each student"""
from alembic import op
import sqlalchemy as sa


revision = "0046_student_photos"
down_revision = "0045_school_office"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "student_photos",
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("media_type", sa.String(length=32), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(["institution_id"], ["institutions.id"]),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
        sa.PrimaryKeyConstraint("student_id"),
    )


def downgrade():
    op.drop_table("student_photos")
