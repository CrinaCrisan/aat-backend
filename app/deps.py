from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session as DBSession

from app.database import get_db
from app.models import Role, User
from app.security import decode_access_token

# tokenUrl e folosit de butonul "Authorize" din Swagger (/docs)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: DBSession = Depends(get_db),
) -> User:
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token invalid sau expirat")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Utilizator inexistent sau inactiv")
    return user


def require_role(*roles: Role):
    """Folosire: user: User = Depends(require_role(Role.COORDONATOR, Role.CONDUCERE))"""

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Nu ai drepturi pentru această acțiune")
        return user

    return checker