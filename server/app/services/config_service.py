"""Helper utilities for reading and mutating developer-controlled settings."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.developer_settings import DeveloperSettings


def _ensure_row(db: Session) -> DeveloperSettings:
    settings = db.query(DeveloperSettings).first()
    if settings is None:
        settings = DeveloperSettings()
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings


def get_settings(db: Session) -> Dict[str, Optional[str] | List[str] | bool]:
    settings = _ensure_row(db)
    return {
        "maintenance_mode": settings.maintenance_mode,
        "banned_keywords": _deserialize_list(settings.banned_keywords),
        "banned_actions": _deserialize_list(settings.banned_actions),
        "announcement": settings.announcement,
        "updated_at": settings.updated_at,
    }


def update_settings(
    db: Session,
    *,
    maintenance_mode: bool,
    banned_keywords: List[str],
    banned_actions: List[str],
    announcement: Optional[str],
) -> DeveloperSettings:
    settings = _ensure_row(db)
    settings.maintenance_mode = maintenance_mode
    settings.banned_keywords = _serialize_list(banned_keywords)
    settings.banned_actions = _serialize_list(banned_actions)
    settings.announcement = announcement
    settings.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(settings)
    return settings


def _serialize_list(values: List[str]) -> str:
    clean = [value.strip() for value in values if value.strip()]
    return json.dumps(clean, ensure_ascii=False)


def _deserialize_list(raw: str) -> List[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [str(item) for item in data]
    except json.JSONDecodeError:
        pass
    # Legacy fallback: newline/comma separated text
    return [segment.strip() for segment in raw.replace("\n", ",").split(",") if segment.strip()]
