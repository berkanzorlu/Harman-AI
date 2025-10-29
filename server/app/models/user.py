from typing import Optional

from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.mixins import IDMixin, TimestampMixin


class User(Base, IDMixin, TimestampMixin):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(512))
    display_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    allow_self_update: Mapped[bool] = mapped_column(Boolean, default=True)
    licenses = relationship("License", back_populates="user", cascade="all,delete-orphan")
    devices = relationship("Device", back_populates="user", cascade="all,delete-orphan")
    memory_items = relationship("MemoryItem", back_populates="user")
