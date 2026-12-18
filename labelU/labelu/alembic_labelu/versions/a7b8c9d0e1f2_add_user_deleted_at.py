"""add deleted_at to user table for soft delete

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-12-17 16:40:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'a7b8c9d0e1f2'
down_revision = 'f6a7b8c9d0e1'
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    columns = {column['name'] for column in sa.inspect(conn).get_columns('user')}

    if 'deleted_at' not in columns:
        op.add_column('user', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    columns = {column['name'] for column in sa.inspect(conn).get_columns('user')}

    if 'deleted_at' in columns:
        op.drop_column('user', 'deleted_at')
