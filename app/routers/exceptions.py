from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session as DB

from app.database import get_db
from app.deps import require_role
from app.models import (Child, ExceptionCase, ExceptionStatus, Role, Session,
                        SessionStatus, User)
from app.services.audit import audit, aware, stored

router = APIRouter(prefix="/exceptions", tags=["exceptions"])


class ResolveIn(BaseModel):
    note: str | None = None
    end_real: datetime | None = None  # corecție opțională, doar la aprobare


@router.get("")
def list_exceptions(status: ExceptionStatus | None = ExceptionStatus.IN_ASTEPTARE,
                    db: DB = Depends(get_db),
                    user: User = Depends(require_role(Role.COORDONATOR, Role.CONDUCERE))):
    q = select(ExceptionCase).order_by(ExceptionCase.id.desc())
    if status:
        q = q.where(ExceptionCase.status == status)
    result = []
    for e in db.scalars(q):
        s = db.get(Session, e.session_id) if e.session_id else None
        result.append({
            "id": e.id, "type": e.type.value, "status": e.status.value,
            "reason": e.reason, "created_at": e.created_at,
            "session_id": e.session_id, "related_session_id": e.related_session_id,
            "child": db.get(Child, s.child_id).full_name if s else None,
            "therapist": db.get(User, s.therapist_id).full_name if s else None,
            "start_real": s.start_real if s else None,
            "end_real": s.end_real if s else None})
    return result


def resolve(db, user, exception_id, decision, body):
    e = db.get(ExceptionCase, exception_id, with_for_update=True)
    if not e:
        raise HTTPException(404, "Excepție inexistentă")
    if e.status != ExceptionStatus.IN_ASTEPTARE:
        raise HTTPException(409, "Excepția a fost deja rezolvată")
    s = db.get(Session, e.session_id) if e.session_id else None

    if body.end_real:
        if decision != ExceptionStatus.APROBAT or not s:
            raise HTTPException(422, "Ora se corectează doar la aprobare")
        if not (body.note or "").strip():
            raise HTTPException(422, "Corecția necesită motiv")
        new_end = aware(body.end_real)
        if new_end <= stored(s.start_real):
            raise HTTPException(422, "Stop-ul trebuie să fie după start")
        audit(db, user, "session", s.id, "CORRECT_END",
              {"end_real": s.end_real.isoformat() if s.end_real else None},
              {"end_real": new_end.isoformat()}, body.note)
        s.end_real = new_end

    e.status = decision
    e.resolved_by, e.resolved_at = user.id, datetime.now().astimezone()
    db.flush()
    if s and decision == ExceptionStatus.APROBAT and s.status == SessionStatus.NECESITA_VERIFICARE:
        pending = db.scalar(select(ExceptionCase.id).where(
            ExceptionCase.session_id == s.id,
            ExceptionCase.status == ExceptionStatus.IN_ASTEPTARE).limit(1))
        if not pending:
            s.status = SessionStatus.INCHISA
    audit(db, user, "exception", e.id, decision.value, reason=body.note)
    db.commit()
    return {"id": e.id, "status": e.status.value}


@router.post("/{exception_id}/approve")
def approve(exception_id: int, body: ResolveIn, db: DB = Depends(get_db),
            user: User = Depends(require_role(Role.COORDONATOR))):
    return resolve(db, user, exception_id, ExceptionStatus.APROBAT, body)


@router.post("/{exception_id}/reject")
def reject(exception_id: int, body: ResolveIn, db: DB = Depends(get_db),
           user: User = Depends(require_role(Role.COORDONATOR))):
    return resolve(db, user, exception_id, ExceptionStatus.RESPINS, body)
