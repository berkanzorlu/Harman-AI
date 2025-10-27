"""Schemas describing assistant configuration responses."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class AssistantConfigResponse(BaseModel):
    maintenance_mode: bool
    banned_keywords: List[str]
    banned_actions: List[str]
    announcement: Optional[str]
    updated_at: Optional[datetime]

    class Config:
        orm_mode = True
