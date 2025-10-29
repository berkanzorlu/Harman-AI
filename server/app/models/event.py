from typing import Any, Optional

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.mixins import IDMixin, TimestampMixin


class Event(Base, IDMixin, TimestampMixin):
    __tablename__ = "events"

    type: Mapped[str] = mapped_column(String(120))
    payload: Mapped[Any] = mapped_column(JSON, default=dict)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    device_id: Mapped[Optional[int]] = mapped_column(ForeignKey("devices.id"), nullable=True)

    user = relationship("User")
    device = relationship("Device", back_populates="events")
