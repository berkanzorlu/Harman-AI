from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models.memory_item import MemoryScope, MemoryVisibility, MemorySource


class MemoryItemBase(BaseModel):
    scope: MemoryScope
    key: str
    value: Any
    tags: List[str] = Field(default_factory=list)
    visibility: MemoryVisibility = MemoryVisibility.PUBLIC
    ttl_at: Optional[datetime] = None
    source: MemorySource = MemorySource.agent


class MemoryItemCreate(MemoryItemBase):
    pass


class MemoryItemRead(MemoryItemBase):
    id: int
    created_at: datetime
    updated_at: datetime
    user_id: Optional[int]

    model_config = ConfigDict(from_attributes=True)


class MemoryQueryResponse(BaseModel):
    items: List[MemoryItemRead]
    next_cursor: Optional[int] = None
