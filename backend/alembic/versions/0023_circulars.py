"""Add numbered circulars to the school publication feed."""
from alembic import op
import sqlalchemy as sa

revision = "0023_circulars"
down_revision = "0022_announcement_roles"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("announcements", sa.Column("circular_number", sa.String(40), nullable=True))
    op.create_index("ux_circular_number", "announcements", ["institution_id", "circular_number"], unique=True)


def downgrade():
    op.drop_index("ux_circular_number", table_name="announcements")
    op.drop_column("announcements", "circular_number")
