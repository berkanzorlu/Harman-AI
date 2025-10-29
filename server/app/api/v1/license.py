from datetime import datetime, timedelta, timezone
from typing import Optional

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models.license import License, LicenseStatus
from app.schemas.license import (
    LicenseDeviceSchema,
    LicenseInfoSchema,
    LicenseStatusResponse,
    LicenseTrialRequest,
    LicenseUserSchema,
    LicenseVerifyRequest,
    LicenseVerifyResponse,
)
from app.security.deps import get_current_user
from app.security.jwt import create_access_token
from app.services import license_service
from app.services.event_service import log_event
from app.utils.rate_limiter import get_rate_limiter

router = APIRouter()
settings = get_settings()
rate_limiter = get_rate_limiter()
LOGGER = logging.getLogger(__name__)


def _client_ip(request: Request) -> Optional[str]:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


@router.post("/verify", response_model=LicenseVerifyResponse, summary="Verify license and register device")
def verify_license(request: Request, payload: LicenseVerifyRequest, db: Session = Depends(get_db)) -> LicenseVerifyResponse:
    rate_limiter.check(f"license:{payload.license_key}", settings.rate_limit_license_per_minute)
    try:
        result = license_service.verify_license(
            db,
            license_key=payload.license_key,
            hwid=payload.hwid,
            ip=_client_ip(request),
        )
    except HTTPException:
        raise
    except Exception as exc:  # pragma: no cover - runtime guard
        LOGGER.exception("License verification failed: %s", exc)
        raise HTTPException(status_code=500, detail="Lisans doğrulaması tamamlanamadı.") from exc
    token = create_access_token(
        {
            "sub": str(result.user.id),
            "license_id": result.license.id,
            "scopes": ["memory:read", "memory:write"],
        },
        expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
    )
    log_event(
        db,
        event_type="license.verify",
        payload={"client_version": payload.client_version or "unknown"},
        user=result.user,
        device=result.device,
    )
    verified_at = datetime.now(timezone.utc)
    status_value = (
        result.license.status.value
        if isinstance(result.license.status, LicenseStatus)
        else str(result.license.status)
    )
    license_schema = LicenseInfoSchema(
        id=result.license.id,
        status=status_value,
        max_devices=result.license.max_devices,
        expires_at=result.license.expires_at,
        created_at=result.license.created_at,
        notes=result.license.notes,
        key=result.license.key,
    )
    user_schema = LicenseUserSchema(
        id=result.user.id,
        email=result.user.email,
        display_name=result.user.display_name,
    )
    device_schema = LicenseDeviceSchema.from_orm(result.device)

    return LicenseVerifyResponse(
        jwt=token,
        verified_at=verified_at,
        user=user_schema,
        license=license_schema,
        device=device_schema,
        user_id=result.user.id,
        license_id=result.license.id,
        display_name=result.user.display_name,
        license_status=status_value,
    )


@router.post("/trial", response_model=LicenseVerifyResponse, summary="Start a time-limited trial")
def start_trial(request: Request, payload: LicenseTrialRequest, db: Session = Depends(get_db)) -> LicenseVerifyResponse:
    rate_limiter.check(f"trial:{payload.hwid}", settings.rate_limit_license_per_minute)
    try:
        result = license_service.start_trial(
            db,
            hwid=payload.hwid,
            ip=_client_ip(request),
            client_version=payload.client_version,
            display_name=payload.display_name,
        )
    except HTTPException:
        raise
    except Exception as exc:  # pragma: no cover - runtime guard
        LOGGER.exception("Trial activation failed: %s", exc)
        raise HTTPException(status_code=500, detail="Deneme lisansı başlatılamadı.") from exc
    token = create_access_token(
        {
            "sub": str(result.user.id),
            "license_id": result.license.id,
            "scopes": ["memory:read", "memory:write"],
        },
        expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
    )
    log_event(
        db,
        event_type="license.trial",
        payload={"status": "trial", "display_name": payload.display_name},
        user=result.user,
        device=result.device,
    )
    verified_at = datetime.now(timezone.utc)
    status_value = (
        result.license.status.value
        if isinstance(result.license.status, LicenseStatus)
        else str(result.license.status)
    )
    license_schema = LicenseInfoSchema(
        id=result.license.id,
        status=status_value,
        max_devices=result.license.max_devices,
        expires_at=result.license.expires_at,
        created_at=result.license.created_at,
        notes=result.license.notes,
        key=result.license.key,
    )
    user_schema = LicenseUserSchema(
        id=result.user.id,
        email=result.user.email,
        display_name=result.user.display_name,
    )
    device_schema = LicenseDeviceSchema.from_orm(result.device)
    return LicenseVerifyResponse(
        jwt=token,
        verified_at=verified_at,
        user=user_schema,
        license=license_schema,
        device=device_schema,
        user_id=result.user.id,
        license_id=result.license.id,
        display_name=result.user.display_name,
        license_status=status_value,
    )


@router.get("/status", response_model=LicenseStatusResponse, summary="License status and devices")
def license_status(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    license_id = current_user.licenses[0].id if current_user.licenses else None
    if not license_id:
        return LicenseStatusResponse(status="unassigned", expires_at=None, devices=[])
    license_obj = db.query(License).filter(License.id == license_id).first()
    devices = [LicenseDeviceSchema.from_orm(device) for device in license_service.list_devices(db, license=license_obj)]
    return LicenseStatusResponse(
        status=license_obj.status.value,
        expires_at=license_obj.expires_at,
        devices=devices,
    )


@router.delete("/device/{hwid}", summary="Revoke device access")
def revoke_device(hwid: str, current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    if not current_user.licenses:
        return {"detail": "No license bound"}
    license_service.revoke_device(db, license=current_user.licenses[0], hwid=hwid)
    return {"detail": "revoked"}
