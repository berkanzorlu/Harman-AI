from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class LicenseVerifyRequest(BaseModel):
    license_key: str = Field(..., min_length=4, max_length=128)
    hwid: str = Field(..., min_length=4, max_length=255)
    client_version: Optional[str] = None


class LicenseTrialRequest(BaseModel):
    hwid: str = Field(..., min_length=4, max_length=255)
    client_version: Optional[str] = None
    display_name: Optional[str] = None


class LicenseDeviceSchema(BaseModel):
    hwid: str
    friendly_name: Optional[str] = None
    last_seen_at: Optional[datetime] = None
    last_ip: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class LicenseUserSchema(BaseModel):
    id: int
    email: Optional[str] = None
    display_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class LicenseInfoSchema(BaseModel):
    id: int
    status: str
    max_devices: int
    expires_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    notes: Optional[str] = None
    key: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class LicenseVerifyResponse(BaseModel):
    jwt: str
    verified_at: datetime
    user: LicenseUserSchema
    license: LicenseInfoSchema
    device: LicenseDeviceSchema
    # Geriye dönük uyumluluk alanları
    user_id: Optional[int] = None
    license_id: Optional[int] = None
    display_name: Optional[str] = None
    license_status: Optional[str] = None


class LicenseStatusResponse(BaseModel):
    status: str
    expires_at: Optional[datetime]
    devices: list[LicenseDeviceSchema]
