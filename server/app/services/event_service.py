from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.device import Device
from app.models.event import Event
from app.models.user import User


def log_event(db: Session, *, event_type: str, payload: Any, user: Optional[User] = None, device: Optional[Device] = None) -> Event:
    event = Event(type=event_type, payload=payload, user=user, device=device)
    db.add(event)
    db.commit()
    db.refresh(event)
    return event
