from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.schemas.user import UserLoginRequest, UserRead
from app.security.jwt import create_access_token
from app.services.auth_service import authenticate_user
from app.security.deps import get_current_user
from app.db.session import get_db

router = APIRouter()
settings = get_settings()


@router.post("/login", response_model=dict, summary="Admin login")
def login(request: UserLoginRequest, db: Session = Depends(get_db)) -> dict:
    user = authenticate_user(db, email=request.email, password=request.password)
    token = create_access_token({"sub": user.id})
    return {"access_token": token, "token_type": "bearer"}


@router.get("/me", response_model=UserRead, summary="Current user")
def read_me(current_user=Depends(get_current_user)):
    return current_user
