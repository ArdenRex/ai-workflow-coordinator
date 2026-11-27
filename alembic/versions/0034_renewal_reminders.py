"""renewal_reminders: remember which period end owners were already reminded about (C15)

Revision ID: 0034
Revises: 0033
"""
from alembic import op
import sqlalchemy as sa


revision = '0034'
down_revision = '0033'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('workspace_subscriptions') as b:
        b.add_column(sa.Column('renewal_reminded_for', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('workspace_subscriptions') as b:
        b.drop_column('renewal_reminded_for')
