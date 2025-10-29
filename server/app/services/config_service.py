"""Helper utilities for reading and mutating developer-controlled settings."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Dict, List, Optional

from sqlalchemy import inspect, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.models.developer_settings import DeveloperSettings

DEFAULT_LICENSE_URL = "http://127.0.0.1:8000/"


def _ensure_schema(db: Session) -> None:
    """Patch legacy databases that may be missing newer columns."""

    try:
        inspector = inspect(db.bind)
    except Exception:
        return

    try:
        columns = {col["name"] for col in inspector.get_columns("developer_settings")}
    except Exception:
        return

    statements: list[str] = []
    if "planner_provider" not in columns:
        statements.append(
            "ALTER TABLE developer_settings ADD COLUMN planner_provider TEXT"
        )
        statements.append(
            "UPDATE developer_settings SET planner_provider='maverick' WHERE planner_provider IS NULL"
        )
    if "openrouter_api_key" not in columns:
        statements.append(
            "ALTER TABLE developer_settings ADD COLUMN openrouter_api_key TEXT"
        )
    if "gemini_api_key" not in columns:
        statements.append(
            "ALTER TABLE developer_settings ADD COLUMN gemini_api_key TEXT"
        )
    license_column_added = False
    if "license_server_url" not in columns:
        statements.append(
            "ALTER TABLE developer_settings ADD COLUMN license_server_url TEXT"
        )
        license_column_added = True

    for statement in statements:
        db.execute(text(statement))
    if statements:
        db.commit()

    if license_column_added:
        db.execute(
            text(
                "UPDATE developer_settings SET license_server_url=:url WHERE license_server_url IS NULL OR license_server_url=''"
            ),
            {"url": DEFAULT_LICENSE_URL},
        )
        db.commit()

    _normalise_memory_visibility(db)


def _normalise_memory_visibility(db: Session) -> None:
    bind = db.bind
    if bind is None:
        return
    dialect = getattr(bind.dialect, "name", "")
    try:
        if dialect in {"mysql", "mariadb"}:
            try:
                db.execute(text("ALTER TABLE memory_items MODIFY COLUMN visibility ENUM('PUBLIC','PRIVATE')"))
                db.commit()
            except Exception:
                db.rollback()
        db.execute(
            text(
                "UPDATE memory_items SET visibility=UPPER(visibility) WHERE visibility IN ('public','private')"
            )
        )
        db.commit()
    except Exception:
        db.rollback()


def _ensure_row(db: Session) -> DeveloperSettings:
    _ensure_schema(db)
    try:
        settings = db.query(DeveloperSettings).first()
    except OperationalError as exc:
        db.rollback()
        if "Unknown column" in str(exc):
            _ensure_schema(db)
            settings = db.query(DeveloperSettings).first()
        else:
            raise
    if settings is None:
        settings = DeveloperSettings()
        db.add(settings)
        db.commit()
        db.refresh(settings)
    if not settings.license_server_url:
        settings.license_server_url = DEFAULT_LICENSE_URL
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
        "planner_provider": settings.planner_provider or "maverick",
        "openrouter_api_key": settings.openrouter_api_key or "",
        "gemini_api_key": settings.gemini_api_key or "",
        "license_server_url": settings.license_server_url or DEFAULT_LICENSE_URL,
        "updated_at": settings.updated_at,
    }


def update_settings(
    db: Session,
    *,
    maintenance_mode: bool,
    banned_keywords: List[str],
    banned_actions: List[str],
    announcement: Optional[str],
    planner_provider: str,
    openrouter_api_key: Optional[str],
    gemini_api_key: Optional[str],
    license_server_url: Optional[str],
) -> DeveloperSettings:
    settings = _ensure_row(db)
    settings.maintenance_mode = maintenance_mode
    settings.banned_keywords = _serialize_list(banned_keywords)
    settings.banned_actions = _serialize_list(banned_actions)
    settings.announcement = announcement
    provider = (planner_provider or "maverick").lower()
    if provider not in {"maverick", "gemini"}:
        provider = "maverick"
    settings.planner_provider = provider
    settings.openrouter_api_key = (openrouter_api_key or "").strip() or None
    settings.gemini_api_key = (gemini_api_key or "").strip() or None
    settings.license_server_url = (license_server_url or "").strip() or None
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
