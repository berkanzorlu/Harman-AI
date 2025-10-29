from datetime import datetime
from enum import Enum as PyEnum
from typing import Any, List, Optional

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.mixins import IDMixin, TimestampMixin


class MemoryScope(str, PyEnum):
    GLOBAL = "GLOBAL"
    USER = "USER"
    ORG = "ORG"


class MemoryVisibility(str, PyEnum):
    PUBLIC = "PUBLIC"
    PRIVATE = "PRIVATE"

    @classmethod
    def _missing_(cls, value: object):  # type: ignore[override]
        if isinstance(value, str):
            candidate = value.strip().upper()
            return cls.__members__.get(candidate)
        return None


class MemorySource(str, PyEnum):
    agent = "agent"
    user = "user"
    system = "system"


class MemoryItem(Base, IDMixin, TimestampMixin):
    __tablename__ = "memory_items"

    scope: Mapped[MemoryScope] = mapped_column(Enum(MemoryScope))
    key: Mapped[str] = mapped_column(String(200), index=True)
    value: Mapped[Any] = mapped_column(JSON)
    tags: Mapped[List[str]] = mapped_column(JSON, default=list)
    visibility: Mapped[MemoryVisibility] = mapped_column(
        Enum(MemoryVisibility), default=MemoryVisibility.PUBLIC
    )
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    org_id: Mapped[Optional[int]] = mapped_column(ForeignKey("orgs.id"), nullable=True)
    ttl_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    source: Mapped[MemorySource] = mapped_column(Enum(MemorySource), default=MemorySource.agent)

    user = relationship("User", back_populates="memory_items")
    org = relationship("Org", back_populates="memory_items")


for _visibility_member in list(MemoryVisibility):
    MemoryVisibility._value2member_map_.setdefault(  # type: ignore[attr-defined]
        _visibility_member.value.lower(), _visibility_member
    )
