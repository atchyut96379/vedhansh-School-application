"""Add private supporting documents to student leave requests."""
from alembic import op
import sqlalchemy as sa

revision = "0035_student_leave_attachments"
down_revision = "0034_student_leave"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("student_leave", sa.Column("attachment_name", sa.String(160), nullable=True))
    op.add_column("student_leave", sa.Column("attachment_type", sa.String(100), nullable=True))
    op.add_column("student_leave", sa.Column("attachment_content", sa.LargeBinary(), nullable=True))


def downgrade():
    op.drop_column("student_leave", "attachment_content")
    op.drop_column("student_leave", "attachment_type")
    op.drop_column("student_leave", "attachment_name")
