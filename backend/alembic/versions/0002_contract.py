"""Persist self-recruit eligibility, invariant results and enforce one transfer per source."""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'


def upgrade():
    op.add_column('school', sa.Column('self_recruit_flag', sa.Boolean()))
    op.add_column('run', sa.Column('invariants', sa.JSON()))
    for name, extra, predicate in [('pool', [], 'IS NULL'), ('junior', ['from_junior_id'], 'IS NOT NULL')]:
        where = sa.text('from_junior_id ' + predicate)
        op.create_index('uq_transfer_' + name, 'transfer_log', ['run_id', 'from_plan_id', *extra],
                        unique=True, sqlite_where=where, postgresql_where=where)


def downgrade():
    for name in ('pool', 'junior'):
        op.drop_index('uq_transfer_' + name, table_name='transfer_log')
    op.drop_column('run', 'invariants')
    op.drop_column('school', 'self_recruit_flag')
