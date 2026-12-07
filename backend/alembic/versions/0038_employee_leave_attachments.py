"""Add private employee leave attachments."""
from alembic import op
import sqlalchemy as sa

revision = "0038_employee_leave_attachments"
down_revision = "0037_employee_leave"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("employee_leave", sa.Column("attachment_name", sa.String(160), nullable=True))
    op.add_column("employee_leave", sa.Column("attachment_type", sa.String(100), nullable=True))
    op.add_column("employee_leave", sa.Column("attachment_content", sa.LargeBinary(), nullable=True))


def downgrade():
    op.drop_column("employee_leave", "attachment_content")
    op.drop_column("employee_leave", "attachment_type")
    op.drop_column("employee_leave", "attachment_name")
