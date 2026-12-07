"""Add school event attachments and reminder settings."""
from alembic import op
import sqlalchemy as sa

revision = "0028_calendar_reminders"
down_revision = "0027_event_responses"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("school_events", sa.Column("show_reminder", sa.Boolean(), server_default=sa.true(), nullable=False))
    op.add_column("school_events", sa.Column("attachment_name", sa.String(160), nullable=True))
    op.add_column("school_events", sa.Column("attachment_type", sa.String(100), nullable=True))
    op.add_column("school_events", sa.Column("attachment_content", sa.LargeBinary(), nullable=True))


def downgrade():
    op.drop_column("school_events", "attachment_content")
    op.drop_column("school_events", "attachment_type")
    op.drop_column("school_events", "attachment_name")
    op.drop_column("school_events", "show_reminder")
