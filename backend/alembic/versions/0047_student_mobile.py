"""Store the parent mobile number used to group siblings"""
from alembic import op
import sqlalchemy as sa


revision = "0047_student_mobile"
down_revision = "0046_student_photos"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("students", sa.Column("mobile", sa.String(length=10), nullable=True))
    op.create_index("ix_students_institution_mobile", "students", ["institution_id", "mobile"])


def downgrade():
    op.drop_index("ix_students_institution_mobile", table_name="students")
    op.drop_column("students", "mobile")
