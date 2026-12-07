"""Add private employee leave decision notices."""
from alembic import op
import sqlalchemy as sa

revision = "0039_employee_leave_notices"
down_revision = "0038_employee_leave_attachments"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("employee_leave", sa.Column("last_decision", sa.String(24), nullable=True))
    op.add_column("employee_leave", sa.Column("decision_version", sa.Integer(), server_default="0", nullable=False))
    op.add_column("employee_leave", sa.Column("read_version", sa.Integer(), server_default="0", nullable=False))


def downgrade():
    op.drop_column("employee_leave", "read_version")
    op.drop_column("employee_leave", "decision_version")
    op.drop_column("employee_leave", "last_decision")
