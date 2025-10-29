from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class EventCreate(BaseModel):
    type: str
    payload: Any
    device_hwid: Optional[str] = None


class EventRead(BaseModel):
    id: int
    type: str
    payload: Any
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
