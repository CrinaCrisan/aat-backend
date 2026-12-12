from datetime import date, datetime, time, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy import select
from sqlalchemy.orm import Session as DB

from app.database import get_db
from app.deps import require_role
from app.models import Appointment, Child, DayOff, Role, Session, User

router = APIRouter(prefix="/reports", tags=["reports"])
TZ = ZoneInfo("Europe/Bucharest")


def local(value):
    # Excel nu acceptă fus orar
    return value.astimezone(TZ).replace(tzinfo=None) if value else None


def minutes(intervals):
    # intervalele suprapuse (grupuri) se numără o singură dată
    total, last_end = timedelta(), None
    for start, end in sorted(intervals):
        if last_end and start < last_end:
            start = last_end
        if end > start:
            total += end - start
            last_end = end
    return round(total.total_seconds() / 60)


def sheet(wb, title, header, rows):
    ws = wb.create_sheet(title)
    ws.append(header)
    for row in rows:
        ws.append(row)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for column in ws.columns:
        ws.column_dimensions[column[0].column_letter].width = 22


@router.get("/export.xlsx")
def export(date_from: date = Query(alias="from"), date_to: date = Query(alias="to"),
           child: int | None = None, therapist: int | None = None,
           db: DB = Depends(get_db),
           user: User = Depends(require_role(Role.CONDUCERE))):
    q = (select(Appointment, Child.full_name, User.full_name)
         .join(Child, Child.id == Appointment.child_id)
         .join(User, User.id == Appointment.therapist_id)
         .where(Appointment.start_planned >= datetime.combine(date_from, time.min, TZ),
                Appointment.start_planned < datetime.combine(date_to + timedelta(days=1), time.min, TZ))
         .order_by(Appointment.start_planned))
    if child:
        q = q.where(Appointment.child_id == child)
    if therapist:
        q = q.where(Appointment.therapist_id == therapist)

    detail, summary = [], {}
    for a, child_name, therapist_name in db.execute(q).all():
        total = summary.setdefault(therapist_name, {
            "planned": [], "real": [], "done": 0, "cancelled": 0, "absent": 0})
        total["planned"].append((a.start_planned, a.end_planned))
        total["cancelled"] += a.status.value == "ANULAT_FAMILIE"
        total["absent"] += a.status.value == "ABSENT"

        sessions = db.scalars(select(Session).where(
            Session.appointment_id == a.id).order_by(Session.start_real)).all()
        for i, s in enumerate(sessions or [None]):
            real = None
            if s and s.end_real:
                real = minutes([(s.start_real, s.end_real)])
                total["real"].append((s.start_real, s.end_real))
                total["done"] += 1
            detail.append([
                local(a.start_planned), child_name, therapist_name,
                a.status.value, a.status_reason,
                minutes([(a.start_planned, a.end_planned)]) if i == 0 else None,
                local(s.start_real) if s else None,
                local(s.end_real) if s else None,
                real, s.status.value if s else None,
                "da" if a.group_id else "nu"])

    wb = Workbook()
    wb.remove(wb.active)
    sheet(wb, "Sumar",
          ["Terapeut", "Minute planificate", "Minute reale", "Ședințe efectuate",
           "Anulări", "Absențe"],
          [[name, minutes(t["planned"]), minutes(t["real"]), t["done"],
            t["cancelled"], t["absent"]] for name, t in summary.items()])
    sheet(wb, "Detaliu",
          ["Programare", "Copil", "Terapeut", "Status programare", "Motiv",
           "Minute planificate", "Start real", "Stop real", "Minute reale",
           "Status ședință", "Grup"], detail)

    days = select(DayOff, User.full_name).outerjoin(
        User, User.id == DayOff.therapist_id).where(
        DayOff.date_from <= date_to, DayOff.date_to >= date_from)
    if therapist:
        days = days.where((DayOff.therapist_id == therapist) | DayOff.therapist_id.is_(None))
    sheet(wb, "Concedii și libere", ["De la", "Până la", "Tip", "Terapeut", "Notă"],
          [[d.date_from, d.date_to, d.type.value, name or "Toată asociația", d.note]
           for d, name in db.execute(days)])

    file = BytesIO()
    wb.save(file)
    file.seek(0)
    return StreamingResponse(
        file,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="raport_{date_from}_{date_to}.xlsx"'})
