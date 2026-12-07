"""Add publisher attribution and private announcement attachments."""
from alembic import op
import sqlalchemy as sa

revision = "0019_announcement_details"
down_revision = "0018_announcement_feed"
branch_labels = None
depends_on = None


def upgrade():
    if op.get_context().dialect.name == "sqlite":
        op.execute("ALTER TABLE announcements ADD COLUMN publisher_id CHAR(32) REFERENCES accounts (id)")
    else:
        op.add_column("announcements", sa.Column("publisher_id", sa.Uuid(), nullable=True))
        op.create_foreign_key("fk_announcements_publisher", "announcements", "accounts", ["publisher_id"], ["id"])
    op.add_column("announcements", sa.Column("attachment_name", sa.String(160), nullable=True))
    op.add_column("announcements", sa.Column("attachment_type", sa.String(32), nullable=True))
    op.add_column("announcements", sa.Column("attachment_content", sa.LargeBinary(), nullable=True))


def downgrade():
    op.drop_column("announcements", "attachment_content")
    op.drop_column("announcements", "attachment_type")
    op.drop_column("announcements", "attachment_name")
    if op.get_context().dialect.name != "sqlite":
        op.drop_constraint("fk_announcements_publisher", "announcements", type_="foreignkey")
    op.drop_column("announcements", "publisher_id")
