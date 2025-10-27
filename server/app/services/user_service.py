"""Service helpers for managing user records from the developer portal."""

from __future__ import annotations

from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.user import User
from app.utils.security import get_password_hash


def create_user(
    db: Session,
    *,
    email: str,
    password: str,
    display_name: Optional[str],
    is_admin: bool,
    allow_self_update: bool,
) -> User:
    user = User(
        email=email.lower(),
        password_hash=get_password_hash(password),
        display_name=display_name,
        is_admin=is_admin,
        allow_self_update=allow_self_update,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already exists") from exc
    db.refresh(user)
    return user


def update_user(
    db: Session,
    *,
    user: User,
    display_name: Optional[str],
    is_active: bool,
    is_admin: bool,
    allow_self_update: bool,
    password: Optional[str] = None,
) -> User:
    user.display_name = display_name
    user.is_active = is_active
    user.is_admin = is_admin
    user.allow_self_update = allow_self_update
    if password:
        user.password_hash = get_password_hash(password)
    db.commit()
    db.refresh(user)
    return user


def delete_user(db: Session, *, user: User) -> None:
    db.delete(user)
    db.commit()
