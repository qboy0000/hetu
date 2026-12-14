"""add yolo_model table

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-12-14 10:30:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'd4e5f6a7b8c9'
down_revision = 'c3d4e5f6a7b8'
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()

    if 'yolo_model' not in tables:
        op.create_table(
            'yolo_model',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('name', sa.String(length=128), nullable=False),
            sa.Column('filename', sa.String(length=256), nullable=False),
            sa.Column('path', sa.Text(), nullable=False),
            sa.Column('size', sa.BigInteger(), nullable=False, server_default='0'),
            sa.Column('format', sa.String(length=16), nullable=False),
            sa.Column('description', sa.Text(), nullable=True),
            sa.Column('created_by', sa.Integer(), nullable=True),
            sa.Column('updated_by', sa.Integer(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('deleted_at', sa.DateTime(), nullable=True),
            sa.ForeignKeyConstraint(['created_by'], ['user.id']),
            sa.ForeignKeyConstraint(['updated_by'], ['user.id']),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_yolo_model_id', 'yolo_model', ['id'])
        op.create_index('ix_yolo_model_created_by', 'yolo_model', ['created_by'])
        op.create_index('ix_yolo_model_deleted_at', 'yolo_model', ['deleted_at'])
        op.create_index('idx_yolo_model_id_deleted_at', 'yolo_model', ['id', 'deleted_at'])


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()

    if 'yolo_model' in tables:
        op.drop_index('idx_yolo_model_id_deleted_at', table_name='yolo_model')
        op.drop_index('ix_yolo_model_deleted_at', table_name='yolo_model')
        op.drop_index('ix_yolo_model_created_by', table_name='yolo_model')
        op.drop_index('ix_yolo_model_id', table_name='yolo_model')
        op.drop_table('yolo_model')
