from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class EventCreate(BaseModel):
    type: str
    payload: Any
    device_hwid: Optional[str] = None


class EventRead(BaseModel):
    id: int
    type: str
    payload: Any
    created_at: datetime

    class Config:
        orm_mode = True
