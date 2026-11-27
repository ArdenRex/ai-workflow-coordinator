"""ai_usage_daily and workspace_ai_limits: AI usage metering and caps (B3)

Revision ID: 0024
Revises: 0023
"""
from alembic import op
import sqlalchemy as sa


revision = '0024'
down_revision = '0023'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('ai_usage_daily',
    sa.Column('workspace_id', sa.String(length=36), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('source', sa.String(length=16), nullable=False),
    sa.Column('calls', sa.Integer(), nullable=False),
    sa.Column('failed_calls', sa.Integer(), nullable=False),
    sa.Column('input_units', sa.BigInteger(), nullable=False),
    sa.Column('output_units', sa.BigInteger(), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_ai_usage_daily_workspace_id_workspaces')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ai_usage_daily')),
    sa.UniqueConstraint('workspace_id', 'day', 'source', name='uq_ai_usage_daily_ws_day_source')
    )
    with op.batch_alter_table('ai_usage_daily', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_ai_usage_daily_workspace_id'), ['workspace_id'], unique=False)

    op.create_table('workspace_ai_limits',
    sa.Column('workspace_id', sa.String(length=36), nullable=False),
    sa.Column('monthly_cap_units', sa.BigInteger(), nullable=True),
    sa.Column('updated_by', sa.String(length=36), nullable=True),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_workspace_ai_limits_workspace_id_workspaces')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_workspace_ai_limits'))
    )
    with op.batch_alter_table('workspace_ai_limits', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_workspace_ai_limits_workspace_id'), ['workspace_id'], unique=True)


def downgrade() -> None:
    with op.batch_alter_table('workspace_ai_limits', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_workspace_ai_limits_workspace_id'))
    op.drop_table('workspace_ai_limits')
    with op.batch_alter_table('ai_usage_daily', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_ai_usage_daily_workspace_id'))
    op.drop_table('ai_usage_daily')
