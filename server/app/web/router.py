"""Developer portal routes exposed via the FastAPI server."""

from __future__ import annotations

import json
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from jose import JWTError, jwt
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models.event import Event
from app.models.license import License, LicenseStatus
from app.models.memory_item import MemoryItem, MemoryScope, MemoryVisibility
from app.models.user import User
from app.services import config_service, user_service
from app.services.auth_service import authenticate_user
from app.services.event_service import log_event
from app.services.license_service import update_license_status
from app.services.memory_service import query_memory
from app.security.jwt import create_access_token

settings = get_settings()
TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))

ADMIN_COOKIE = settings.admin_cookie_name
COOKIE_MAX_AGE = settings.access_token_expire_minutes * 60

router = APIRouter(prefix="/admin", tags=["admin"], include_in_schema=False)


class AdminAuthError(RuntimeError):
    """Raised when the developer portal authentication fails."""


def _login_redirect() -> RedirectResponse:
    return RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)


def _redirect(path: str, **params: Any) -> RedirectResponse:
    if params:
        path = f"{path}?{urlencode(params)}"
    return RedirectResponse(url=path, status_code=status.HTTP_303_SEE_OTHER)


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


def _require_admin(request: Request, db: Session) -> Optional[User]:
    try:
        return _get_admin_from_request(request, db)
    except AdminAuthError:
        return None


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
    except Exception:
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
    trial_licenses = db.query(func.count(License.id)).filter(License.status == LicenseStatus.trial).scalar() or 0
    memory_count = db.query(func.count(MemoryItem.id)).scalar() or 0
    recent_events = db.query(Event).order_by(Event.created_at.desc()).limit(10).all()

    for event in recent_events:
        payload = event.payload or {}
        try:
            event.payload_json = json.dumps(payload, ensure_ascii=False, indent=2)
        except TypeError:
            event.payload_json = json.dumps(str(payload), ensure_ascii=False, indent=2)

    users = db.query(User).order_by(User.created_at.desc()).limit(10).all()
    licenses = db.query(License).order_by(License.updated_at.desc()).limit(10).all()
    memories = db.query(MemoryItem).order_by(MemoryItem.updated_at.desc()).limit(8).all()

    return {
        "stats": {
            "total_users": user_count,
            "active_licenses": active_licenses,
            "trial_licenses": trial_licenses,
            "memory_items": memory_count,
            "recent_events": len(recent_events),
        },
        "users": users,
        "licenses": licenses,
        "memories": memories,
        "events": recent_events,
        "now": datetime.now(timezone.utc),
    }


@router.get("/", response_class=HTMLResponse, name="dashboard")
def dashboard(request: Request, db: Session = Depends(get_db)):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    context = {
        "request": request,
        "admin": admin,
        "active": "dashboard",
        "data": _dashboard_context(db),
        "page_title": "Genel Bakış",
    }
    return templates.TemplateResponse("dashboard.html", context)


@router.get("/licenses", response_class=HTMLResponse, name="licenses")
def licenses_page(request: Request, db: Session = Depends(get_db), status_filter: Optional[str] = None):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    query = db.query(License).order_by(License.created_at.desc())
    if status_filter:
        try:
            status_enum = LicenseStatus(status_filter)
            query = query.filter(License.status == status_enum)
        except ValueError:
            pass
    licenses = query.all()
    users = db.query(User).order_by(User.email.asc()).all()

    return templates.TemplateResponse(
        "licenses.html",
        {
            "request": request,
            "admin": admin,
            "active": "licenses",
            "licenses": licenses,
            "users": users,
            "status_filter": status_filter or "",
        },
    )


@router.post("/licenses/create", name="create_license")
def create_license(
    request: Request,
    db: Session = Depends(get_db),
    key: str = Form(""),
    status_value: str = Form("active"),
    user_id: Optional[str] = Form(None),
    max_devices: str = Form("3"),
    expires_in_days: Optional[str] = Form(None),
    notes: Optional[str] = Form(None),
):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    license_key = key.strip() or secrets.token_urlsafe(16)
    try:
        status_enum = LicenseStatus(status_value)
    except ValueError:
        return _redirect("/admin/licenses", error="status")

    assigned_user_id = int(user_id) if user_id else None
    try:
        max_devices_int = max(1, int(max_devices))
    except ValueError:
        return _redirect("/admin/licenses", error="device_limit")
    expires_at = None
    if expires_in_days:
        try:
            days = int(expires_in_days)
            if days > 0:
                expires_at = datetime.now(timezone.utc) + timedelta(days=days)
        except ValueError:
            return _redirect("/admin/licenses", error="expires")

    notes_clean = notes.strip() if notes else None

    license_obj = License(
        key=license_key,
        status=status_enum,
        max_devices=max_devices_int,
        expires_at=expires_at,
        notes=notes_clean,
    )
    if assigned_user_id:
        license_obj.user_id = assigned_user_id

    db.add(license_obj)
    db.commit()
    db.refresh(license_obj)
    log_event(db, event_type="license.create", payload={"key": license_obj.key}, user=admin)
    return _redirect("/admin/licenses", created="true")


@router.post("/licenses/{license_id}/update", name="update_license_details")
def update_license_details(
    license_id: int,
    request: Request,
    db: Session = Depends(get_db),
    status_value: str = Form("active"),
    user_id: Optional[str] = Form(None),
    max_devices: str = Form("3"),
    expires_in_days: Optional[str] = Form(None),
    notes: Optional[str] = Form(None),
):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    license_obj = db.query(License).filter(License.id == license_id).first()
    if not license_obj:
        return _redirect("/admin/licenses", error="missing")

    update_license_status(db, license=license_obj, status_value=status_value)
    try:
        license_obj.max_devices = max(1, int(max_devices))
    except ValueError:
        return _redirect("/admin/licenses", error="device_limit")
    license_obj.notes = notes.strip() if notes else None
    license_obj.user_id = int(user_id) if user_id else None
    if expires_in_days is not None and expires_in_days != "":
        try:
            days = int(expires_in_days)
        except ValueError:
            return _redirect("/admin/licenses", error="expires")
        if days <= 0:
            license_obj.expires_at = None
        else:
            license_obj.expires_at = datetime.now(timezone.utc) + timedelta(days=days)
    db.commit()
    db.refresh(license_obj)
    log_event(db, event_type="license.update", payload={"key": license_obj.key}, user=admin)
    return _redirect("/admin/licenses", updated=str(license_id))


@router.post("/licenses/{license_id}/delete", name="delete_license")
def delete_license_route(license_id: int, request: Request, db: Session = Depends(get_db)):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    license_obj = db.query(License).filter(License.id == license_id).first()
    if license_obj:
        key = license_obj.key
        db.delete(license_obj)
        db.commit()
        log_event(db, event_type="license.delete", payload={"key": key}, user=admin)
    return _redirect("/admin/licenses", deleted=str(license_id))


@router.get("/users", response_class=HTMLResponse, name="users")
def users_page(request: Request, db: Session = Depends(get_db)):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    users = db.query(User).order_by(User.created_at.desc()).all()
    trial_licenses = (
        db.query(License)
        .filter(License.status == LicenseStatus.trial)
        .order_by(License.expires_at.asc())
        .all()
    )
    return templates.TemplateResponse(
        "users.html",
        {
            "request": request,
            "admin": admin,
            "active": "users",
            "users": users,
            "trial_licenses": trial_licenses,
            "now": datetime.now(timezone.utc),
        },
    )


@router.post("/users/create", name="create_user")
def create_user_route(
    request: Request,
    db: Session = Depends(get_db),
    email: str = Form(...),
    password: str = Form(...),
    display_name: Optional[str] = Form(None),
    is_admin: Optional[str] = Form("false"),
    allow_self_update: Optional[str] = Form("true"),
):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    user_service.create_user(
        db,
        email=email,
        password=password,
        display_name=display_name,
        is_admin=(is_admin or "false").lower() == "true",
        allow_self_update=(allow_self_update or "true").lower() == "true",
    )
    log_event(db, event_type="user.create", payload={"email": email}, user=admin)
    return _redirect("/admin/users", created=email)


@router.post("/users/{user_id}/update", name="update_user")
def update_user_route(
    user_id: int,
    request: Request,
    db: Session = Depends(get_db),
    display_name: Optional[str] = Form(None),
    password: Optional[str] = Form(None),
    is_active: Optional[str] = Form("true"),
    is_admin: Optional[str] = Form("false"),
    allow_self_update: Optional[str] = Form("true"),
):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        return _redirect("/admin/users", error="missing")

    user_service.update_user(
        db,
        user=user,
        display_name=display_name,
        password=password if password else None,
        is_active=(is_active or "true").lower() == "true",
        is_admin=(is_admin or "false").lower() == "true",
        allow_self_update=(allow_self_update or "true").lower() == "true",
    )
    log_event(db, event_type="user.update", payload={"user_id": user_id}, user=admin)
    return _redirect("/admin/users", updated=str(user_id))


@router.post("/users/{user_id}/delete", name="delete_user")
def delete_user_route(user_id: int, request: Request, db: Session = Depends(get_db)):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    user = db.query(User).filter(User.id == user_id).first()
    if user:
        user_service.delete_user(db, user=user)
        log_event(db, event_type="user.delete", payload={"user_id": user_id}, user=admin)
    return _redirect("/admin/users", deleted=str(user_id))


@router.get("/memory", response_class=HTMLResponse, name="memory")
def memory_page(
    request: Request,
    db: Session = Depends(get_db),
    scope: str = "USER",
    user_id: Optional[int] = None,
):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    scope_enum = MemoryScope.USER
    try:
        scope_enum = MemoryScope[scope.upper()]
    except KeyError:
        scope_enum = MemoryScope.USER

    user = None
    if user_id:
        user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        user = admin

    memories = query_memory(db, scope=scope_enum, user=user, limit=200)
    for item in memories:
        payload = item.value
        try:
            item.value_json = json.dumps(payload, ensure_ascii=False, indent=2)
        except TypeError:
            item.value_json = json.dumps(str(payload), ensure_ascii=False, indent=2)

    return templates.TemplateResponse(
        "memory.html",
        {
            "request": request,
            "admin": admin,
            "active": "memory",
            "memories": memories,
            "scope": scope_enum.value,
            "users": db.query(User).order_by(User.email.asc()).all(),
            "selected_user_id": user.id,
        },
    )


@router.post("/memory/{memory_id}/update", name="update_memory")
def update_memory_route(
    memory_id: int,
    request: Request,
    db: Session = Depends(get_db),
    value: str = Form(...),
    tags: Optional[str] = Form(None),
    visibility: str = Form(MemoryVisibility.PRIVATE.value),
):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    memory_obj = db.query(MemoryItem).filter(MemoryItem.id == memory_id).first()
    if memory_obj is None:
        return _redirect("/admin/memory", error="missing")

    try:
        parsed_value = json.loads(value)
    except json.JSONDecodeError:
        return _redirect("/admin/memory", error="invalid_json")

    memory_obj.value = parsed_value
    memory_obj.tags = [tag.strip() for tag in (tags or "").split(",") if tag.strip()]
    memory_obj.visibility = MemoryVisibility(visibility)
    memory_obj.updated_at = datetime.now(timezone.utc)
    db.commit()
    log_event(db, event_type="memory.update", payload={"memory_id": memory_id}, user=admin)
    return _redirect("/admin/memory", updated=str(memory_id))


@router.post("/memory/{memory_id}/delete", name="delete_memory")
def delete_memory_route(memory_id: int, request: Request, db: Session = Depends(get_db)):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    memory_obj = db.query(MemoryItem).filter(MemoryItem.id == memory_id).first()
    if memory_obj:
        db.delete(memory_obj)
        db.commit()
        log_event(db, event_type="memory.delete", payload={"memory_id": memory_id}, user=admin)
    return _redirect("/admin/memory", deleted=str(memory_id))


@router.get("/events", response_class=HTMLResponse, name="events")
def events_page(request: Request, db: Session = Depends(get_db), limit: int = 200):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    limit = max(10, min(limit, 500))
    events = db.query(Event).order_by(Event.created_at.desc()).limit(limit).all()
    for event in events:
        payload = event.payload or {}
        try:
            event.payload_json = json.dumps(payload, ensure_ascii=False, indent=2)
        except TypeError:
            event.payload_json = json.dumps(str(payload), ensure_ascii=False, indent=2)
    return templates.TemplateResponse(
        "events.html",
        {
            "request": request,
            "admin": admin,
            "active": "events",
            "events": events,
            "limit": limit,
        },
    )


@router.get("/self-improvement", response_class=HTMLResponse, name="self_improvement")
def self_improvement_page(request: Request, db: Session = Depends(get_db), limit: int = 200):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    limit = max(10, min(limit, 500))
    reports = (
        db.query(Event)
        .filter(Event.type == "self_improvement")
        .order_by(Event.created_at.desc())
        .limit(limit)
        .all()
    )
    for report in reports:
        payload = report.payload or {}
        try:
            report.payload_json = json.dumps(payload, ensure_ascii=False, indent=2)
        except TypeError:
            report.payload_json = json.dumps(str(payload), ensure_ascii=False, indent=2)

    return templates.TemplateResponse(
        "self_improvement.html",
        {
            "request": request,
            "admin": admin,
            "active": "self_improvement",
            "reports": reports,
            "limit": limit,
            "page_title": "Otomatik Öğrenim",
        },
    )


@router.get("/errors", response_class=HTMLResponse, name="errors")
def errors_page(request: Request, db: Session = Depends(get_db), limit: int = 200):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    limit = max(10, min(limit, 500))
    events = (
        db.query(Event)
        .filter(Event.type.in_(["assistant.command_error"]))
        .order_by(Event.created_at.desc())
        .limit(limit)
        .all()
    )
    for event in events:
        payload = event.payload or {}
        try:
            event.payload_json = json.dumps(payload, ensure_ascii=False, indent=2)
            event.command = payload.get("command", "")
            event.attempted_command = payload.get("attempted_command", "")
            event.error_message = payload.get("error_message", "")
            event.auto_fix_success = payload.get("auto_fix_success", False)
        except TypeError:
            event.payload_json = json.dumps(str(payload), ensure_ascii=False, indent=2)
            event.command = ""
            event.attempted_command = ""
            event.error_message = ""
            event.auto_fix_success = False

    return templates.TemplateResponse(
        "errors.html",
        {
            "request": request,
            "admin": admin,
            "active": "errors",
            "events": events,
            "limit": limit,
        },
    )


@router.get("/settings", response_class=HTMLResponse, name="developer_settings")
def developer_settings_page(request: Request, db: Session = Depends(get_db)):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    settings_payload = config_service.get_settings(db)
    return templates.TemplateResponse(
        "settings.html",
        {
            "request": request,
            "admin": admin,
            "active": "settings",
            "settings": settings_payload,
        },
    )


@router.post("/settings", name="update_developer_settings")
def update_developer_settings(
    request: Request,
    db: Session = Depends(get_db),
    maintenance_mode: Optional[str] = Form("false"),
    banned_keywords: Optional[str] = Form(""),
    banned_actions: Optional[str] = Form(""),
    announcement: Optional[str] = Form(""),
    planner_provider: Optional[str] = Form("maverick"),
    openrouter_api_key: Optional[str] = Form(""),
    gemini_api_key: Optional[str] = Form(""),
    license_server_url: Optional[str] = Form(""),
):
    admin = _require_admin(request, db)
    if admin is None:
        return _login_redirect()

    keywords = [item.strip() for item in (banned_keywords or "").splitlines() if item.strip()]
    actions = [item.strip() for item in (banned_actions or "").splitlines() if item.strip()]
    announcement_value = announcement.strip() if announcement else None

    config_service.update_settings(
        db,
        maintenance_mode=(maintenance_mode or "false").lower() == "true",
        banned_keywords=keywords,
        banned_actions=actions,
        announcement=announcement_value,
        planner_provider=(planner_provider or "maverick"),
        openrouter_api_key=openrouter_api_key,
        gemini_api_key=gemini_api_key,
        license_server_url=license_server_url,
    )
    log_event(
        db,
        event_type="settings.update",
        payload={
            "maintenance": maintenance_mode,
            "planner_provider": (planner_provider or "maverick"),
            "license_server_url": (license_server_url or "").strip(),
        },
        user=admin,
    )
    return _redirect("/admin/settings", updated="true")
