"""Index immutable candidate summaries for paged historical queries."""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'


def upgrade():
    op.create_table('candidate_result',
        sa.Column('run_id', sa.Integer, sa.ForeignKey('run.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('candidate_id', sa.Integer, primary_key=True),
        *(sa.Column(key, sa.Integer, nullable=False) for key in ('score', 'tie_rank', 'junior_id')),
        sa.Column('admitted', sa.Boolean, nullable=False),
        sa.Column('batch', sa.Integer), sa.Column('school_id', sa.Integer),
        sa.Column('name', sa.String, nullable=False), sa.Column('exam_no', sa.String, nullable=False),
        sa.Column('summary', sa.JSON, nullable=False))
    op.create_index('ix_candidate_result_rank', 'candidate_result',
                    ['run_id', sa.text('score DESC'), 'tie_rank', 'candidate_id'])


def downgrade():
    op.drop_table('candidate_result')
