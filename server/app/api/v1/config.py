"""Public API for assistant runtime configuration."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.security.deps import get_current_user
from app.services.config_service import get_settings
from app.schemas.config import AssistantConfigResponse

router = APIRouter()


@router.get("/assistant", response_model=AssistantConfigResponse, summary="Assistant runtime configuration")
def assistant_config(db: Session = Depends(get_db), current_user=Depends(get_current_user)) -> AssistantConfigResponse:  # noqa: B008
    settings = get_settings(db)
    return AssistantConfigResponse(
        maintenance_mode=bool(settings["maintenance_mode"]),
        banned_keywords=list(settings["banned_keywords"]),
        banned_actions=list(settings["banned_actions"]),
        announcement=settings["announcement"],
        updated_at=settings["updated_at"],
        planner_provider=str(settings.get("planner_provider", "maverick")),
        openrouter_api_key=str(settings.get("openrouter_api_key", "")) or None,
        gemini_api_key=str(settings.get("gemini_api_key", "")) or None,
        license_server_url=str(settings.get("license_server_url", "")) or None,
    )
