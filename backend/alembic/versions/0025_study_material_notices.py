"""Track study material publication and read notices."""
from alembic import op
import sqlalchemy as sa

revision = "0025_study_material_notices"
down_revision = "0024_study_materials"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("study_materials", sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "study_material_reads",
        sa.Column("material_id", sa.Uuid(), sa.ForeignKey("study_materials.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("study_material_reads")
    op.drop_column("study_materials", "published_at")
