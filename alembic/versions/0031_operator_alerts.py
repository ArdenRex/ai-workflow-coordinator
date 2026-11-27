"""operator_alerts: open-outage state for the scheduler watchdog (C4)

Revision ID: 0031
Revises: 0030
"""
from alembic import op
import sqlalchemy as sa


revision = '0031'
down_revision = '0030'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('operator_alerts',
    sa.Column('kind', sa.String(length=32), nullable=False),
    sa.Column('last_sent_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_operator_alerts')),
    sa.UniqueConstraint('kind', name=op.f('uq_operator_alerts_kind'))
    )


def downgrade() -> None:
    op.drop_table('operator_alerts')
