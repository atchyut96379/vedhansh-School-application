"""Add lesson period attendance"""
from alembic import op
import sqlalchemy as sa


revision = '0014_period_attendance'
down_revision = '0013_admission_documents'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('timetable_lessons', sa.Column('archived', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_index('ix_timetable_lesson_scope', 'timetable_lessons',
                    ['institution_id', 'branch_id', 'year_id', 'section_id', 'id'], unique=True)
    op.create_table('period_attendance',
    sa.Column('lesson_id', sa.Uuid(), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('student_id', sa.Uuid(), nullable=False),
    sa.Column('institution_id', sa.Uuid(), nullable=False),
    sa.Column('branch_id', sa.Uuid(), nullable=False),
    sa.Column('year_id', sa.Uuid(), nullable=False),
    sa.Column('section_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('marked_by', sa.Uuid(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("status IN ('present', 'absent', 'late', 'half_day', 'leave')", name='ck_period_attendance_status'),
    sa.ForeignKeyConstraint(['institution_id', 'branch_id', 'year_id', 'section_id', 'lesson_id'], ['timetable_lessons.institution_id', 'timetable_lessons.branch_id', 'timetable_lessons.year_id', 'timetable_lessons.section_id', 'timetable_lessons.id'], ),
    sa.ForeignKeyConstraint(['institution_id', 'branch_id', 'year_id', 'student_id'], ['students.institution_id', 'students.branch_id', 'students.year_id', 'students.id'], ),
    sa.ForeignKeyConstraint(['marked_by', 'institution_id'], ['memberships.account_id', 'memberships.institution_id'], ),
    sa.PrimaryKeyConstraint('lesson_id', 'day', 'student_id')
    )


def downgrade():
    op.drop_table('period_attendance')
    op.drop_index('ix_timetable_lesson_scope', table_name='timetable_lessons')
    op.drop_column('timetable_lessons', 'archived')
