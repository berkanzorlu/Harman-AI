from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.device import Device
from app.models.license import License, LicenseStatus
from app.models.user import User
from app.utils.security import get_password_hash


def _provision_user_for_license(db: Session, license: License) -> User:
    """Create and attach a user to the provided license if missing."""

    if license.user is not None:
        return license.user

    key_fragment = (license.key or "license").lower().replace(" ", "")
    filtered = "".join(ch for ch in key_fragment if ch.isalnum()) or "license"
    base_local_part = filtered[:40] or "license"
    domain = "license.harman"
    candidate = f"{base_local_part}@{domain}"
    counter = 1
    while db.query(User).filter(User.email == candidate).first():
        counter += 1
        candidate = f"{base_local_part}-{counter}@{domain}"

    display_name = f"Harman Kullanıcısı {license.key[:6]}" if license.key else "Harman Kullanıcısı"
    user = User(
        email=candidate,
        password_hash=get_password_hash(token_urlsafe(16)),
        display_name=display_name,
        is_active=True,
        is_admin=False,
        allow_self_update=True,
    )
    db.add(user)
    db.flush()
    license.user = user
    db.add(license)
    return user


class LicenseVerificationResult:
    def __init__(self, *, license: License, user: User, device: Device) -> None:
        self.license = license
        self.user = user
        self.device = device


def verify_license(db: Session, *, license_key: str, hwid: str, ip: Optional[str]) -> LicenseVerificationResult:
    license = db.query(License).filter(License.key == license_key).first()
    if not license:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="License not found")

    if license.status == LicenseStatus.revoked:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="License revoked")

    if license.expires_at and license.expires_at < datetime.now(timezone.utc):
        license.status = LicenseStatus.expired
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="License expired: Lisans süreniz sona ermiştir.",
        )

    user = license.user
    if user is None:
        user = _provision_user_for_license(db, license)
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="License assigned to inactive user")

    device = db.query(Device).filter(Device.hwid == hwid).first()
    if device and device.license_id != license.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Device bound to another license")

    if device is None:
        device_count = db.query(Device).filter(Device.license_id == license.id).count()
        if device_count >= license.max_devices:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="device_limit_exceeded")
        device = Device(user_id=user.id, license_id=license.id, hwid=hwid)
        db.add(device)
    else:
        if device.user_id != user.id:
            device.user_id = user.id

    device.last_ip = ip
    device.last_seen_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(device)
    db.refresh(license)

    return LicenseVerificationResult(license=license, user=user, device=device)


def list_devices(db: Session, *, license: License) -> list[Device]:
    return db.query(Device).filter(Device.license_id == license.id).all()


def revoke_device(db: Session, *, license: License, hwid: str) -> None:
    device = db.query(Device).filter(Device.license_id == license.id, Device.hwid == hwid).first()
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")
    db.delete(device)
    db.commit()


def update_license_status(db: Session, *, license: License, status_value: str) -> License:
    """Update the status of a license from the developer portal."""

    try:
        status = LicenseStatus(status_value)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid status") from exc

    license.status = status
    db.commit()
    db.refresh(license)
    return license


def start_trial(
    db: Session,
    *,
    hwid: str,
    ip: Optional[str],
    client_version: Optional[str] = None,
    display_name: Optional[str] = None,
) -> LicenseVerificationResult:
    """Provision or refresh a trial license for the requesting device."""

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=30)

    device = db.query(Device).filter(Device.hwid == hwid).first()
    if device and device.license:
        license = device.license
        user = license.user
        if license.status != LicenseStatus.trial:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Existing license bound to device",
            )
        # Refresh expiry and metadata for an existing trial
        license.expires_at = expires_at
        license.status = LicenseStatus.trial
        license.notes = "Trial license renewed"
        device.last_ip = ip
        device.last_seen_at = now
        db.commit()
        db.refresh(license)
        db.refresh(device)
        if user is None:
            user = _ensure_trial_user(db, display_name)
            license.user = user
            device.user = user
            db.commit()
            db.refresh(license)
            db.refresh(device)
        return LicenseVerificationResult(license=license, user=user, device=device)

    user = _ensure_trial_user(db, display_name)
    license_key = f"TRIAL-{token_urlsafe(8)}"
    license = License(
        key=license_key,
        status=LicenseStatus.trial,
        user=user,
        max_devices=1,
        expires_at=expires_at,
        notes=f"Trial activated via {client_version or 'unknown'}",
    )
    db.add(license)
    db.flush()
    device = Device(
        user_id=user.id,
        license_id=license.id,
        hwid=hwid,
        last_ip=ip,
        last_seen_at=now,
    )
    db.add(device)
    db.commit()
    db.refresh(license)
    db.refresh(device)
    return LicenseVerificationResult(license=license, user=user, device=device)


def _ensure_trial_user(db: Session, display_name: Optional[str]) -> User:
    """Return an existing trial user or create a new one on demand."""

    email = "trial@harman.local"
    user = db.query(User).filter(User.email == email).first()
    if user:
        return user

    user = User(
        email=email,
        password_hash=get_password_hash(token_urlsafe(16)),
        display_name=display_name or "Harman Trial",
        is_active=True,
        is_admin=False,
        allow_self_update=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
