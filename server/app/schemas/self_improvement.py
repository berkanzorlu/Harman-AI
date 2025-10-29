from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class SelfImprovementReport(BaseModel):
    timestamp: Optional[datetime] = Field(default=None, description="Report timestamp in UTC")
    error: Optional[str] = Field(default=None, description="Error message if applicable")
    fix_action: Optional[str] = Field(default=None, description="Summary of the action performed")
    status: str = Field(default="unknown", description="Outcome of the fix attempt")
    module: Optional[str] = Field(default=None, description="Affected module path")
    details: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")

    class Config:
        extra = "ignore"


__all__ = ["SelfImprovementReport"]
