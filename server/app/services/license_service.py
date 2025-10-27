from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.device import Device
from app.models.license import License, LicenseStatus
from app.models.user import User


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
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="License not assigned")

    device = db.query(Device).filter(Device.hwid == hwid).first()
    if device and device.license_id != license.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Device bound to another license")

    if device is None:
        device_count = db.query(Device).filter(Device.license_id == license.id).count()
        if device_count >= license.max_devices:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="device_limit_exceeded")
        device = Device(user_id=user.id, license_id=license.id, hwid=hwid)
        db.add(device)

    device.last_ip = ip
    device.last_seen_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(device)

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
