"""workspace_subscriptions: per-workspace Polar subscription state (B4)

Revision ID: 0025
Revises: 0024
"""
from alembic import op
import sqlalchemy as sa


revision = '0025'
down_revision = '0024'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('workspace_subscriptions',
    sa.Column('workspace_id', sa.String(length=36), nullable=False),
    sa.Column('polar_customer_id', sa.String(length=64), nullable=True),
    sa.Column('polar_subscription_id', sa.String(length=64), nullable=True),
    sa.Column('status', sa.String(length=24), nullable=False),
    sa.Column('current_period_end', sa.DateTime(timezone=True), nullable=True),
    sa.Column('cancel_at_period_end', sa.Boolean(), nullable=False),
    sa.Column('source_modified_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name=op.f('fk_workspace_subscriptions_workspace_id_workspaces')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_workspace_subscriptions'))
    )
    with op.batch_alter_table('workspace_subscriptions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_workspace_subscriptions_workspace_id'), ['workspace_id'], unique=True)


def downgrade() -> None:
    with op.batch_alter_table('workspace_subscriptions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_workspace_subscriptions_workspace_id'))
    op.drop_table('workspace_subscriptions')
