from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session as DB

from app.database import get_db
from app.deps import require_role
from app.models import Role, User
from app.schemas.sessions import CloseIn, SessionOut, StartIn
from app.services import sessions as service
from app.timeutil import aware

router = APIRouter(prefix="/sessions", tags=["sessions"])


def out(s):
    result = SessionOut.model_validate(s)
    result.server_time = service.now()
    return result


@router.post("/start", response_model=SessionOut)
def start(body: StartIn, db: DB = Depends(get_db),
          user: User = Depends(require_role(Role.TERAPEUT))):
    """Pornește ședința (la grup: pentru toți copiii). 409 cu `code` explică de ce nu se poate."""
    return out(service.start(db, user, body.appointment_id, body.takeover, body.reason,
                             body.confirm_outside_schedule))


@router.post("/{session_id}/stop", response_model=SessionOut)
def stop(session_id: int, db: DB = Depends(get_db),
         user: User = Depends(require_role(Role.TERAPEUT))):
    """Oprește ședința (la grup: pentru toți copiii, o singură oră de activitate)."""
    return out(service.stop(db, user, session_id))


@router.post("/{session_id}/close", response_model=SessionOut)
def close(session_id: int, body: CloseIn, db: DB = Depends(get_db),
          user: User = Depends(require_role(Role.COORDONATOR))):
    """Coordonatorul închide o ședință uitată deschisă (cu motiv, rămâne în istoric)."""
    end = aware(body.end_real) if body.end_real else None
    return out(service.close_by_coordinator(db, user, session_id, end, body.reason.strip()))
