from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.self_improvement import SelfImprovementReport
from app.services.event_service import log_event

router = APIRouter(prefix="/v1/self_improvement", tags=["self_improvement"])


@router.post("/report", status_code=status.HTTP_201_CREATED)
def report_self_improvement(payload: SelfImprovementReport, db: Session = Depends(get_db)) -> dict:
    """Persist self-improvement telemetry sent from Harman clients."""

    data = payload.dict()
    event = log_event(db, event_type="self_improvement", payload=data)
    return {"id": event.id, "status": "received"}


__all__ = ["router"]
