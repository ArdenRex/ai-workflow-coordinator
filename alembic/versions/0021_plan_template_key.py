"""orchestration_plans.template_key: fixed ready-made-goal label (content-free)

Revision ID: 0021
Revises: 0020
"""
from alembic import op
import sqlalchemy as sa


revision = '0021'
down_revision = '0020'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('orchestration_plans', sa.Column('template_key', sa.String(length=32), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('orchestration_plans') as b:
        b.drop_column('template_key')
