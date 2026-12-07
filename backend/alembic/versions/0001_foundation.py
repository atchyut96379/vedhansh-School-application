"""Create the school workspace schema."""
from alembic import op
import sqlalchemy as sa

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "institutions", sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "accounts", sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "memberships",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id"), primary_key=True),
        sa.Column("institution_id", sa.Uuid(), sa.ForeignKey("institutions.id"), primary_key=True),
        sa.Column("role", sa.String(32), nullable=False),
    )
    op.create_table(
        "login_sessions", sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("institution_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["account_id", "institution_id"], ["memberships.account_id", "memberships.institution_id"]),
    )
    op.create_index("ix_login_sessions_account_id", "login_sessions", ["account_id"])
    op.create_index("ix_login_sessions_expires_at", "login_sessions", ["expires_at"])

    for table in ("branches", "academic_years"):
        op.create_table(
            table, sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("institution_id", sa.Uuid(), sa.ForeignKey("institutions.id"), nullable=False),
            sa.Column("name", sa.String(160), nullable=False),
            sa.UniqueConstraint("institution_id", "name"),
            sa.UniqueConstraint("institution_id", "id"),
        )

    op.create_table(
        "students", sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("institution_id", sa.Uuid(), sa.ForeignKey("institutions.id"), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("admission_number", sa.String(40), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=False),
        sa.Column("year_id", sa.Uuid(), nullable=False),
        sa.UniqueConstraint("institution_id", "admission_number"),
        sa.ForeignKeyConstraint(["institution_id", "branch_id"], ["branches.institution_id", "branches.id"]),
        sa.ForeignKeyConstraint(["institution_id", "year_id"], ["academic_years.institution_id", "academic_years.id"]),
    )


def downgrade():
    for table in ("students", "academic_years", "branches", "login_sessions", "memberships", "accounts", "institutions"):
        op.drop_table(table)
