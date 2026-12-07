"""Add individual and role-based announcement audiences."""
from alembic import op
import sqlalchemy as sa

revision = "0022_announcement_roles"
down_revision = "0021_announcement_publish_time"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("announcements", sa.Column("target_group", sa.String(12), nullable=True))
    if op.get_context().dialect.name == "sqlite":
        op.execute("ALTER TABLE announcements ADD COLUMN target_student_id CHAR(32) REFERENCES students (id)")
    else:
        op.add_column("announcements", sa.Column("target_student_id", sa.Uuid(), nullable=True))
        op.create_foreign_key("fk_announcements_target_student", "announcements", "students", ["target_student_id"], ["id"])


def downgrade():
    if op.get_context().dialect.name != "sqlite":
        op.drop_constraint("fk_announcements_target_student", "announcements", type_="foreignkey")
    op.drop_column("announcements", "target_student_id")
    op.drop_column("announcements", "target_group")
