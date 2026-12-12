from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session as DB

from app.database import get_db
from app.deps import require_role
from app.models import Role, User
from app.schemas.sessions import SessionOut, StartIn
from app.services import sessions as service

router = APIRouter(prefix="/sessions", tags=["sessions"])


def out(s):
    result = SessionOut.model_validate(s)
    result.server_time = service.now()
    return result


@router.post("/start", response_model=SessionOut)
def start(body: StartIn, db: DB = Depends(get_db),
          user: User = Depends(require_role(Role.TERAPEUT))):
    return out(service.start(db, user, body.appointment_id,
                             body.takeover, body.reason))


@router.post("/{session_id}/stop", response_model=SessionOut)
def stop(session_id: int, db: DB = Depends(get_db),
         user: User = Depends(require_role(Role.TERAPEUT))):
    return out(service.stop(db, user, session_id))

