from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class LicenseVerifyRequest(BaseModel):
    license_key: str = Field(..., min_length=4, max_length=128)
    hwid: str = Field(..., min_length=4, max_length=255)
    client_version: Optional[str] = None


class LicenseDeviceSchema(BaseModel):
    hwid: str
    friendly_name: Optional[str] = None
    last_seen_at: Optional[datetime] = None
    last_ip: Optional[str] = None

    class Config:
        orm_mode = True


class LicenseVerifyResponse(BaseModel):
    jwt: str
    user_id: int
    license_id: int
    display_name: Optional[str]
    license_status: str


class LicenseStatusResponse(BaseModel):
    status: str
    expires_at: Optional[datetime]
    devices: list[LicenseDeviceSchema]
