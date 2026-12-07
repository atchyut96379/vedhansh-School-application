"""Add private classwork attachments."""
from alembic import op
import sqlalchemy as sa

revision = "0017_classwork_attachments"
down_revision = "0016_homework_submissions"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("class_posts", sa.Column("attachment_name", sa.String(160), nullable=True))
    op.add_column("class_posts", sa.Column("attachment_type", sa.String(32), nullable=True))
    op.add_column("class_posts", sa.Column("attachment_content", sa.LargeBinary(), nullable=True))


def downgrade():
    op.drop_column("class_posts", "attachment_content")
    op.drop_column("class_posts", "attachment_type")
    op.drop_column("class_posts", "attachment_name")
