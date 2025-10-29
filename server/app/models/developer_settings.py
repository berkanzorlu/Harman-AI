"""Database model representing global developer-controlled settings."""

from __future__ import annotations

from sqlalchemy import Boolean, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.mixins import IDMixin, TimestampMixin


class DeveloperSettings(Base, IDMixin, TimestampMixin):
    """Stores global configuration toggles managed from the developer portal."""

    __tablename__ = "developer_settings"

    maintenance_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    banned_keywords: Mapped[str] = mapped_column(Text, default="")
    banned_actions: Mapped[str] = mapped_column(Text, default="")
    announcement: Mapped[str | None] = mapped_column(Text, nullable=True)
    planner_provider: Mapped[str] = mapped_column(Text, default="maverick")
    openrouter_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    gemini_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    license_server_url: Mapped[str | None] = mapped_column(Text, nullable=True)
