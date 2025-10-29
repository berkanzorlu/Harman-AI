from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import or_, text
from sqlalchemy.orm import Session

from app.models.memory_item import MemoryItem, MemoryScope, MemoryVisibility, MemorySource
from app.models.user import User


_VISIBILITY_NORMALISED = False


def _normalise_visibility(db: Session) -> None:
    global _VISIBILITY_NORMALISED
    if _VISIBILITY_NORMALISED:
        return
    try:
        db.execute(text("UPDATE memory_items SET visibility = UPPER(visibility)"))
        db.commit()
    except Exception:
        db.rollback()
    finally:
        _VISIBILITY_NORMALISED = True


def _base_query(db: Session, *, scope: MemoryScope, user: User):
    query = db.query(MemoryItem).filter(MemoryItem.scope == scope)
    if scope == MemoryScope.USER:
        query = query.filter(MemoryItem.user_id == user.id)
    elif scope == MemoryScope.GLOBAL:
        query = query.filter(MemoryItem.visibility == MemoryVisibility.PUBLIC)
    return query


def query_memory(
    db: Session,
    *,
    scope: MemoryScope,
    user: User,
    keys: Optional[List[str]] = None,
    tags: Optional[List[str]] = None,
    limit: int = 100,
    after: Optional[int] = None,
) -> List[MemoryItem]:
    _normalise_visibility(db)
    query = _base_query(db, scope=scope, user=user)

    if keys:
        query = query.filter(MemoryItem.key.in_(keys))
    if after:
        query = query.filter(MemoryItem.id > after)

    now = datetime.now(timezone.utc)
    query = query.filter(or_(MemoryItem.ttl_at.is_(None), MemoryItem.ttl_at > now))
    query = query.order_by(MemoryItem.id.asc()).limit(min(limit, 500))

    results = query.all()
    if tags:
        results = [item for item in results if set(tags).intersection(set(item.tags or []))]
    return results


def upsert_memory_items(db: Session, *, items: Iterable[MemoryItem], user: User) -> List[MemoryItem]:
    _normalise_visibility(db)
    saved: List[MemoryItem] = []
    for item in items:
        if item.scope == MemoryScope.USER and item.user_id != user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot write for another user")
        if item.scope == MemoryScope.GLOBAL and not user.is_admin and item.source != MemorySource.agent:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed to write global memory")

        existing = (
            db.query(MemoryItem)
            .filter(
                MemoryItem.scope == item.scope,
                MemoryItem.key == item.key,
                MemoryItem.user_id == item.user_id,
            )
            .first()
        )
        if existing:
            existing.value = item.value
            existing.tags = item.tags
            existing.visibility = item.visibility
            existing.ttl_at = item.ttl_at
            existing.source = item.source
            existing.updated_at = datetime.now(timezone.utc)
            saved.append(existing)
        else:
            db.add(item)
            saved.append(item)
    db.commit()
    for item in saved:
        db.refresh(item)
    return saved
