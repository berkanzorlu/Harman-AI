"""Schemas describing assistant configuration responses."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class AssistantConfigResponse(BaseModel):
    maintenance_mode: bool
    banned_keywords: List[str]
    banned_actions: List[str]
    announcement: Optional[str]
    updated_at: Optional[datetime]
    planner_provider: str
    openrouter_api_key: Optional[str] = None
    gemini_api_key: Optional[str] = None
    license_server_url: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
