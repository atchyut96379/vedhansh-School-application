"""Add concern resolution ratings."""
from alembic import op
import sqlalchemy as sa

revision = "0030_concern_ratings"
down_revision = "0029_concerns"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("concern_tickets", sa.Column("resolution_rating", sa.Integer(), nullable=True))
    op.add_column("concern_updates", sa.Column("rating", sa.Integer(), nullable=True))


def downgrade():
    op.drop_column("concern_updates", "rating")
    op.drop_column("concern_tickets", "resolution_rating")
