"""Add scheduled publication times for announcements."""
from alembic import op
import sqlalchemy as sa

revision = "0021_announcement_publish_time"
down_revision = "0020_announcement_audiences"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("announcements", sa.Column("publish_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("announcements", "publish_at")
