"""Developer portal routes exposed via the FastAPI server."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from jose import JWTError, jwt
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models.license import License, LicenseStatus
from app.models.memory_item import MemoryItem
from app.models.user import User
from app.models.event import Event
from app.services.auth_service import authenticate_user
from app.services.license_service import update_license_status
from app.security.jwt import create_access_token

settings = get_settings()
TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))

ADMIN_COOKIE = settings.admin_cookie_name
COOKIE_MAX_AGE = settings.access_token_expire_minutes * 60


class AdminAuthError(RuntimeError):
    """Raised when the developer portal authentication fails."""


router = APIRouter(prefix="/admin", tags=["admin"], include_in_schema=False)


def _get_admin_from_request(request: Request, db: Session) -> User:
    token = request.cookies.get(ADMIN_COOKIE)
    if not token:
        raise AdminAuthError("missing token")

    try:
        payload = jwt.decode(token, settings.server_secret_key, algorithms=["HS256"])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError) as exc:
        raise AdminAuthError("invalid token") from exc

    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active or not user.is_admin:
        raise AdminAuthError("not permitted")
    return user


@router.get("/login", response_class=HTMLResponse, name="login_form")
def login_form(request: Request) -> HTMLResponse:
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@router.post("/login", name="login_submit")
def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    try:
        user = authenticate_user(db, email=email, password=password)
    except Exception:  # pragma: no cover - FastAPI converts to HTTP response
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "E-posta veya parola hatalı."},
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_admin:
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Bu arayüze yalnızca geliştirici hesapları erişebilir."},
            status_code=status.HTTP_403_FORBIDDEN,
        )

    token = create_access_token({"sub": str(user.id)})
    redirect = RedirectResponse(url="/admin", status_code=status.HTTP_303_SEE_OTHER)
    redirect.set_cookie(
        ADMIN_COOKIE,
        token,
        httponly=True,
        max_age=COOKIE_MAX_AGE,
        samesite="lax",
        secure=False,
    )
    return redirect


@router.post("/logout", name="logout")
def logout(request: Request):
    redirect = RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)
    redirect.delete_cookie(ADMIN_COOKIE)
    return redirect


def _dashboard_context(db: Session) -> Dict[str, Any]:
    user_count = db.query(func.count(User.id)).scalar() or 0
    active_licenses = db.query(func.count(License.id)).filter(License.status == LicenseStatus.active).scalar() or 0
    memory_count = db.query(func.count(MemoryItem.id)).scalar() or 0
    recent_events = (
        db.query(Event)
        .order_by(Event.created_at.desc())
        .limit(5)
        .all()
    )

    users = db.query(User).order_by(User.created_at.desc()).limit(20).all()
    licenses = (
        db.query(License)
        .order_by(License.created_at.desc())
        .limit(20)
        .all()
    )
    memories = (
        db.query(MemoryItem)
        .order_by(MemoryItem.created_at.desc())
        .limit(10)
        .all()
    )

    return {
        "stats": {
            "total_users": user_count,
            "active_licenses": active_licenses,
            "memory_items": memory_count,
            "recent_events": len(recent_events),
        },
        "users": users,
        "licenses": licenses,
        "memories": memories,
        "events": recent_events,
        "now": datetime.utcnow(),
    }


@router.get("/", response_class=HTMLResponse, name="dashboard")
def dashboard(request: Request, db: Session = Depends(get_db)):
    try:
        admin = _get_admin_from_request(request, db)
    except AdminAuthError:
        return RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)

    context = {
        "request": request,
        "admin": admin,
        "active": "dashboard",
        "data": _dashboard_context(db),
    }
    return templates.TemplateResponse("dashboard.html", context)


@router.post("/users/{user_id}/self-update", name="toggle_self_update")
def toggle_self_update(
    user_id: int,
    request: Request,
    allow: str = Form(...),
    db: Session = Depends(get_db),
):
    try:
        _get_admin_from_request(request, db)
    except AdminAuthError:
        return RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return RedirectResponse(url="/admin?error=user", status_code=status.HTTP_303_SEE_OTHER)

    user.allow_self_update = allow.lower() == "true"
    db.commit()
    return RedirectResponse(url="/admin?updated=self_update", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/licenses/{license_id}/status", name="update_license")
def update_license(
    license_id: int,
    request: Request,
    status_value: str = Form(...),
    db: Session = Depends(get_db),
):
    try:
        _get_admin_from_request(request, db)
    except AdminAuthError:
        return RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)

    license_obj = db.query(License).filter(License.id == license_id).first()
    if not license_obj:
        return RedirectResponse(url="/admin?error=license", status_code=status.HTTP_303_SEE_OTHER)

    update_license_status(db, license=license_obj, status_value=status_value)
    return RedirectResponse(url="/admin?updated=license", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/memory/{item_id}/delete", name="delete_memory_item")
def delete_memory_item(
    item_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    try:
        _get_admin_from_request(request, db)
    except AdminAuthError:
        return RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)

    item = db.query(MemoryItem).filter(MemoryItem.id == item_id).first()
    if item:
        db.delete(item)
        db.commit()
    return RedirectResponse(url="/admin?updated=memory", status_code=status.HTTP_303_SEE_OTHER)
