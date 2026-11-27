"""calendar_schedules: weekday and time-of-day schedules (C8)

Revision ID: 0032
Revises: 0031
"""
from alembic import op
import sqlalchemy as sa


revision = '0032'
down_revision = '0031'
branch_labels = None
depends_on = None

CHECK = ("(weekdays IS NULL AND time_of_day IS NULL AND timezone IS NULL) OR "
         "(weekdays BETWEEN 1 AND 127 AND time_of_day BETWEEN 0 AND 1439 AND timezone IS NOT NULL)")


def upgrade() -> None:
    with op.batch_alter_table('workflow_schedules') as b:
        b.add_column(sa.Column('weekdays', sa.Integer(), nullable=True))
        b.add_column(sa.Column('time_of_day', sa.Integer(), nullable=True))
        b.add_column(sa.Column('timezone', sa.String(length=64), nullable=True))
        b.create_check_constraint('calendar_valid', CHECK)


def downgrade() -> None:
    with op.batch_alter_table('workflow_schedules') as b:
        b.drop_constraint('calendar_valid', type_='check')
        b.drop_column('timezone')
        b.drop_column('time_of_day')
        b.drop_column('weekdays')
