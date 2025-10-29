from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.mixins import IDMixin, TimestampMixin


class Device(Base, IDMixin, TimestampMixin):
    __tablename__ = "devices"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    license_id: Mapped[int] = mapped_column(ForeignKey("licenses.id"))
    hwid: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    friendly_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    last_ip: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user = relationship("User", back_populates="devices")
    license = relationship("License", back_populates="devices")
    events = relationship("Event", back_populates="device")
