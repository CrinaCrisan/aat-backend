from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session as DbSession

import app.models as m
from app.database import get_db
from app.deps import require_role
from app.schemas.importer import ImportOut
from app.services.audit import audit
from app.services.excel_import import parse_schedule
from app.services.schedule_import import run_import

router = APIRouter(prefix="/schedule", tags=["schedule"])


@router.post("/import", response_model=ImportOut)
def import_schedule(
    file: UploadFile = File(..., description="Fișier .xlsx cu orarul"),
    sheet: str = Query("Demo 10 copii", description="Numele foii din Excel"),
    mode: Literal["luna", "saptamani", "zi"] = Query(
        "luna", description="luna = săptămâna se repetă în fiecare săptămână a lunii; "
        "saptamani = de 'weeks' ori; zi = o singură zi din Excel pusă pe 'target_date'"),
    week_start: Optional[date] = Query(
        None, description="O dată din prima săptămână (se ia luni). Implicit: săptămâna curentă "
        "(sau cea viitoare, în weekend). La 'luna' se completează până la finalul lunii acestei date."),
    weeks: int = Query(1, ge=1, le=8, description="Pentru mode=saptamani"),
    source_weekday: Optional[int] = Query(None, ge=0, le=4, description="Pentru mode=zi: 0 = luni ... 4 = vineri"),
    target_date: Optional[date] = Query(None, description="Pentru mode=zi: data pe care se pune ziua"),
    skip_past: bool = Query(True, description="Nu creează programări în zilele trecute"),
    apply_demo_rules: Optional[bool] = Query(
        None, description="Aplică regulile din foaia „Reguli demo” (implicit da pentru 'Demo 10 copii')"),
    dry_run: bool = Query(True, description="True = doar previzualizare, nu salvează nimic"),
    db: DbSession = Depends(get_db),
    user=Depends(require_role(m.Role.COORDONATOR)),
):
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(400, "Fișierul trebuie să fie .xlsx")
    try:
        parsed = parse_schedule(file.file.read(), sheet)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # fișier corupt etc.
        raise HTTPException(400, f"Nu am putut citi fișierul: {e}")

    apply_rules = (sheet == "Demo 10 copii") if apply_demo_rules is None else apply_demo_rules
    try:
        result = run_import(db, parsed, user_id=user.id, sheet=sheet, mode=mode,
                            week_start=week_start, weeks=weeks, source_weekday=source_weekday,
                            target_date=target_date, apply_rules=apply_rules, skip_past=skip_past)
    except ValueError as e:
        db.rollback()
        raise HTTPException(422, str(e))
    except Exception:
        db.rollback()
        raise

    if dry_run:
        db.rollback()
    else:
        audit(db, user, "schedule", None, "IMPORT", new={
            "file": file.filename, "sheet": sheet, "mode": mode,
            "dates": [d.isoformat() for d in result["dates"]],
            "appointments_created": result["appointments_created"],
            "duplicates_skipped": result["duplicates_skipped"],
            "conflicts_skipped": result["conflicts_skipped"],
        }, reason="Import orar din Excel")
        db.commit()
    return ImportOut(dry_run=dry_run, **result)
