"""add train_job started_at and finished_at

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-12-16 09:50:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'f6a7b8c9d0e1'
down_revision = 'e5f6a7b8c9d0'
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    columns = {column['name'] for column in sa.inspect(conn).get_columns('train_job')}

    if 'started_at' not in columns:
        op.add_column('train_job', sa.Column('started_at', sa.DateTime(timezone=True), nullable=True))
    if 'finished_at' not in columns:
        op.add_column('train_job', sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    columns = {column['name'] for column in sa.inspect(conn).get_columns('train_job')}

    if 'finished_at' in columns:
        op.drop_column('train_job', 'finished_at')
    if 'started_at' in columns:
        op.drop_column('train_job', 'started_at')
