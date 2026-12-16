"""add train_job table

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-15 16:30:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'e5f6a7b8c9d0'
down_revision = 'd4e5f6a7b8c9'
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()

    if 'train_job' not in tables:
        op.create_table(
            'train_job',
            sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
            sa.Column('task_id', sa.Integer(), nullable=False),
            sa.Column('name', sa.String(length=128), nullable=False),
            sa.Column('base_model_id', sa.Integer(), nullable=True),
            sa.Column('task_mode', sa.String(length=16), nullable=False),
            sa.Column('status', sa.String(length=32), nullable=False),
            sa.Column('params', sa.Text(), nullable=True),
            sa.Column('sample_count', sa.Integer(), nullable=True),
            sa.Column('train_count', sa.Integer(), nullable=True),
            sa.Column('val_count', sa.Integer(), nullable=True),
            sa.Column('epoch', sa.Integer(), nullable=True),
            sa.Column('total_epochs', sa.Integer(), nullable=True),
            sa.Column('progress', sa.Integer(), nullable=True),
            sa.Column('metrics', sa.Text(), nullable=True),
            sa.Column('history', sa.Text(), nullable=True),
            sa.Column('log_tail', sa.Text(), nullable=True),
            sa.Column('output_model_id', sa.Integer(), nullable=True),
            sa.Column('external_job_id', sa.String(length=64), nullable=True),
            sa.Column('error_message', sa.Text(), nullable=True),
            sa.Column('created_by', sa.Integer(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(['task_id'], ['task.id']),
            sa.ForeignKeyConstraint(['created_by'], ['user.id']),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_train_job_id', 'train_job', ['id'])
        op.create_index('ix_train_job_task_id', 'train_job', ['task_id'])
        op.create_index('ix_train_job_status', 'train_job', ['status'])
        op.create_index('ix_train_job_created_by', 'train_job', ['created_by'])
        op.create_index('idx_train_job_task_id_status', 'train_job', ['task_id', 'status'])


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()

    if 'train_job' in tables:
        op.drop_index('idx_train_job_task_id_status', table_name='train_job')
        op.drop_index('ix_train_job_created_by', table_name='train_job')
        op.drop_index('ix_train_job_status', table_name='train_job')
        op.drop_index('ix_train_job_task_id', table_name='train_job')
        op.drop_index('ix_train_job_id', table_name='train_job')
        op.drop_table('train_job')
