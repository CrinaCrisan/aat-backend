from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session as DBSession

from app.database import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas.auth import LoginIn, TokenOut, UserOut
from app.security import create_access_token, verify_password

router = APIRouter(tags=["auth"])


def _authenticate(db: DBSession, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if not user or not user.is_active or not verify_password(password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email sau parolă greșite")
    return user


@router.post("/auth/login", response_model=TokenOut)
def login(data: LoginIn, db: DBSession = Depends(get_db)):
    """Login JSON, folosit de frontend."""
    user = _authenticate(db, data.email, data.password)
    return TokenOut(access_token=create_access_token(user.id, user.role.value), role=user.role)


@router.post("/auth/token", response_model=TokenOut, include_in_schema=False)
def login_form(form: OAuth2PasswordRequestForm = Depends(), db: DBSession = Depends(get_db)):
    """Login prin formular, doar pentru butonul Authorize din Swagger."""
    user = _authenticate(db, form.username, form.password)
    return TokenOut(access_token=create_access_token(user.id, user.role.value), role=user.role)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user