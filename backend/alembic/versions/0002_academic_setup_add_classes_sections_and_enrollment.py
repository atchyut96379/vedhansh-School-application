"""Add classes, sections and enrollment"""
from alembic import op
import sqlalchemy as sa


revision = '0002_academic_setup'
down_revision = '0001_foundation'
branch_labels = None
depends_on = None


def upgrade():
    op.create_index('ix_students_scope_id', 'students', ['institution_id', 'branch_id', 'year_id', 'id'], unique=True)
    op.create_table('school_classes',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('institution_id', sa.Uuid(), nullable=False),
    sa.Column('branch_id', sa.Uuid(), nullable=False),
    sa.Column('year_id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=160), nullable=False),
    sa.ForeignKeyConstraint(['institution_id', 'branch_id'], ['branches.institution_id', 'branches.id'], ),
    sa.ForeignKeyConstraint(['institution_id', 'year_id'], ['academic_years.institution_id', 'academic_years.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('institution_id', 'branch_id', 'year_id', 'id'),
    sa.UniqueConstraint('institution_id', 'branch_id', 'year_id', 'name')
    )
    op.create_table('sections',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('institution_id', sa.Uuid(), nullable=False),
    sa.Column('branch_id', sa.Uuid(), nullable=False),
    sa.Column('year_id', sa.Uuid(), nullable=False),
    sa.Column('class_id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=160), nullable=False),
    sa.ForeignKeyConstraint(['institution_id', 'branch_id', 'year_id', 'class_id'], ['school_classes.institution_id', 'school_classes.branch_id', 'school_classes.year_id', 'school_classes.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('class_id', 'name'),
    sa.UniqueConstraint('institution_id', 'branch_id', 'year_id', 'id')
    )
    op.create_table('enrollments',
    sa.Column('student_id', sa.Uuid(), nullable=False),
    sa.Column('institution_id', sa.Uuid(), nullable=False),
    sa.Column('branch_id', sa.Uuid(), nullable=False),
    sa.Column('year_id', sa.Uuid(), nullable=False),
    sa.Column('section_id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['institution_id', 'branch_id', 'year_id', 'section_id'], ['sections.institution_id', 'sections.branch_id', 'sections.year_id', 'sections.id'], ),
    sa.ForeignKeyConstraint(['institution_id', 'branch_id', 'year_id', 'student_id'], ['students.institution_id', 'students.branch_id', 'students.year_id', 'students.id'], ),
    sa.PrimaryKeyConstraint('student_id')
    )
    op.create_index('ix_enrollments_section_id', 'enrollments', ['section_id'], unique=False)


def downgrade():
    op.drop_index('ix_enrollments_section_id', table_name='enrollments')
    op.drop_table('enrollments')
    op.drop_index('ix_students_scope_id', table_name='students')
    op.drop_table('sections')
    op.drop_table('school_classes')
