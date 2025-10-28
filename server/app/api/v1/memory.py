from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models.memory_item import MemoryItem, MemoryScope
from app.schemas.memory import MemoryItemCreate, MemoryItemRead, MemoryQueryResponse
from app.security.deps import get_current_user
from app.services.memory_service import query_memory, upsert_memory_items
from app.utils.rate_limiter import get_rate_limiter

router = APIRouter()
settings = get_settings()
rate_limiter = get_rate_limiter()


@router.get("/query", response_model=MemoryQueryResponse, summary="Query memory store")
def memory_query(
    scope: MemoryScope,
    limit: int = 100,
    keys: str | None = Query(default=None, description="Comma separated keys"),
    tags: str | None = Query(default=None, description="Comma separated tags"),
    after: int | None = Query(default=None, description="Return items after id"),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    rate_limiter.check(f"memory:{current_user.id}", settings.rate_limit_memory_per_minute)
    key_list = keys.split(",") if keys else None
    tag_list = tags.split(",") if tags else None
    items = query_memory(
        db,
        scope=scope,
        user=current_user,
        keys=key_list,
        tags=tag_list,
        limit=limit,
        after=after,
    )
    next_cursor = items[-1].id if len(items) == limit else None
    return MemoryQueryResponse(items=[MemoryItemRead.from_orm(item) for item in items], next_cursor=next_cursor)


@router.post("/upsert", response_model=list[MemoryItemRead], summary="Upsert memory items")
def memory_upsert(payload: dict[str, Any], db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    item_payloads = payload.get("items", [])
    if not isinstance(item_payloads, list):
        raise ValueError("items must be a list")

    memory_items: list[MemoryItem] = []
    for data in item_payloads:
        item_model = MemoryItemCreate(**data)
        memory_items.append(
            MemoryItem(
                scope=item_model.scope,
                key=item_model.key,
                value=item_model.value,
                tags=item_model.tags,
                visibility=item_model.visibility,
                ttl_at=item_model.ttl_at,
                source=item_model.source,
                user_id=current_user.id if item_model.scope == MemoryScope.USER else None,
            )
        )

    saved = upsert_memory_items(db, items=memory_items, user=current_user)
    return [MemoryItemRead.from_orm(item) for item in saved]


@router.delete("/item/{item_id}", summary="Delete memory item")
def delete_memory_item(item_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    item = db.query(MemoryItem).filter(MemoryItem.id == item_id).first()
    if not item:
        return {"detail": "not_found"}
    if item.scope == MemoryScope.USER and item.user_id != current_user.id:
        return {"detail": "forbidden"}
    if item.scope == MemoryScope.GLOBAL and not current_user.is_admin:
        return {"detail": "forbidden"}
    db.delete(item)
    db.commit()
    return {"detail": "deleted"}
