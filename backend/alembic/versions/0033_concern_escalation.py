"""Track concern escalation and its history."""
from alembic import op
import sqlalchemy as sa

revision = "0033_concern_escalation"
down_revision = "0032_concern_attachments"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("concern_tickets", sa.Column("escalation_level", sa.Integer(), server_default="0", nullable=False))
    op.add_column("concern_updates", sa.Column("escalated", sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade():
    op.drop_column("concern_updates", "escalated")
    op.drop_column("concern_tickets", "escalation_level")
