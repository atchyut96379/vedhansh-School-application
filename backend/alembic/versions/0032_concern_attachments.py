"""Add private attachments to concern tickets."""
from alembic import op
import sqlalchemy as sa

revision = "0032_concern_attachments"
down_revision = "0031_school_feedback"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("concern_tickets", sa.Column("attachment_name", sa.String(160), nullable=True))
    op.add_column("concern_tickets", sa.Column("attachment_type", sa.String(100), nullable=True))
    op.add_column("concern_tickets", sa.Column("attachment_content", sa.LargeBinary(), nullable=True))


def downgrade():
    op.drop_column("concern_tickets", "attachment_content")
    op.drop_column("concern_tickets", "attachment_type")
    op.drop_column("concern_tickets", "attachment_name")
