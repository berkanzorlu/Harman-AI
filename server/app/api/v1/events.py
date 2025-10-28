from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.event import EventCreate
from app.security.deps import get_current_user
from app.services.event_service import log_event
from app.models.device import Device

router = APIRouter()


@router.post("/", summary="Record telemetry event")
def create_event(payload: EventCreate, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    device = None
    if payload.device_hwid:
        device = db.query(Device).filter(Device.hwid == payload.device_hwid).first()
    event = log_event(db, event_type=payload.type, payload=payload.payload, user=current_user, device=device)
    return {"id": event.id}
