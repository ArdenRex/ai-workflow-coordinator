"""email_preferences: per-person switches for approval and allowance alert emails (C10)

Revision ID: 0033
Revises: 0032
"""
from alembic import op
import sqlalchemy as sa


revision = '0033'
down_revision = '0032'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('users') as b:
        b.add_column(sa.Column('email_approvals', sa.Boolean(), nullable=False, server_default=sa.true()))
        b.add_column(sa.Column('email_usage', sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade() -> None:
    with op.batch_alter_table('users') as b:
        b.drop_column('email_usage')
        b.drop_column('email_approvals')
