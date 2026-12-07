"""Add branch and class audiences for announcements."""
from alembic import op
import sqlalchemy as sa

revision = "0020_announcement_audiences"
down_revision = "0019_announcement_details"
branch_labels = None
depends_on = None

targets = (("target_branch_id", "branches"), ("target_class_id", "school_classes"))


def upgrade():
    for column, table in targets:
        if op.get_context().dialect.name == "sqlite":
            op.execute(f"ALTER TABLE announcements ADD COLUMN {column} CHAR(32) REFERENCES {table} (id)")
        else:
            op.add_column("announcements", sa.Column(column, sa.Uuid(), nullable=True))
            op.create_foreign_key(f"fk_announcements_{column}", "announcements", table, [column], ["id"])


def downgrade():
    for column, _ in reversed(targets):
        if op.get_context().dialect.name != "sqlite":
            op.drop_constraint(f"fk_announcements_{column}", "announcements", type_="foreignkey")
        op.drop_column("announcements", column)
