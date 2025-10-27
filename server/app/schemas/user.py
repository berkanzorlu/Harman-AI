from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr


class UserRead(BaseModel):
    id: int
    email: EmailStr
    display_name: Optional[str]
    is_admin: bool
    allow_self_update: bool
    created_at: datetime

    class Config:
        orm_mode = True


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str
