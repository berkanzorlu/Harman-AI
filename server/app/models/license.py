from datetime import datetime
from enum import Enum as PyEnum
from typing import Optional

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.mixins import IDMixin, TimestampMixin


class LicenseStatus(str, PyEnum):
    active = "active"
    revoked = "revoked"
    expired = "expired"
    trial = "trial"


class License(Base, IDMixin, TimestampMixin):
    __tablename__ = "licenses"

    key: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    status: Mapped[LicenseStatus] = mapped_column(Enum(LicenseStatus), default=LicenseStatus.active)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    max_devices: Mapped[int] = mapped_column(Integer, default=3)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    user = relationship("User", back_populates="licenses")
    devices = relationship("Device", back_populates="license", cascade="all,delete-orphan")
