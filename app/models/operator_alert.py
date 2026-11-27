"""C4: platform-wide operator alert state: a row exists while an outage is open. Holds a fixed kind and a timestamp, no tenant or personal data."""
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class OperatorAlert(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "operator_alerts"

    kind: Mapped[str] = mapped_column(String(32), unique=True)
    last_sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
