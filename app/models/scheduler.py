"""A7b heartbeat: one row that the scheduler worker refreshes after every pass, so the app can tell whether it is running.
Holds a name, a timestamp and the worker's own interval. No workspace, user or task data, so nothing here is tenant content."""
from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

WORKER_NAME = "workflow_ticker"
GRACE_PASSES = 3        # a heartbeat may be this many of the worker's own intervals old before it counts as stopped


class SchedulerHeartbeat(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "scheduler_heartbeats"

    name: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    beat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    interval_seconds: Mapped[int] = mapped_column(Integer)
