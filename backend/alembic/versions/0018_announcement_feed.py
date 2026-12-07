"""Add announcement categories, expiry and read receipts."""
from alembic import op
import sqlalchemy as sa

revision = "0018_announcement_feed"
down_revision = "0017_classwork_attachments"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("announcements", sa.Column("category", sa.String(24), nullable=False, server_default="General"))
    op.add_column("announcements", sa.Column("priority", sa.String(12), nullable=False, server_default="Normal"))
    op.add_column("announcements", sa.Column("expires_on", sa.Date(), nullable=True))
    op.create_table(
        "announcement_reads",
        sa.Column("announcement_id", sa.Uuid(), sa.ForeignKey("announcements.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("announcement_reads")
    op.drop_column("announcements", "expires_on")
    op.drop_column("announcements", "priority")
    op.drop_column("announcements", "category")
