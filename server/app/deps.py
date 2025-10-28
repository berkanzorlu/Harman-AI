from sqlalchemy.orm import Session

from app.db.session import get_db as _get_db
from app.security.deps import get_current_user


def get_db() -> Session:
    yield from _get_db()


__all__ = ["get_db", "get_current_user"]
