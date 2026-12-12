# TEMPORAR
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session as DB

from app.database import get_db
from app.models import Role, User


def get_current_user(x_user_id: int = Header(), db: DB = Depends(get_db)) -> User:
    user = db.get(User, x_user_id)
    if not user or user.role != Role.TERAPEUT:
        raise HTTPException(403, "Doar pentru terapeuți")
    return user
