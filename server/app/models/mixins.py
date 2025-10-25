from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, func
from sqlalchemy.orm import Mapped, mapped_column


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=func.now(), onupdate=func.now()
    )


class IDMixin:
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)


class GUIDMixin:
    uid: Mapped[str] = mapped_column(unique=True, index=True)


class NullableStrMixin:
    @staticmethod
    def nullable_str(length: int = 255, *, default: Optional[str] = None):
        from sqlalchemy import String

        return mapped_column(String(length), nullable=True, default=default)
