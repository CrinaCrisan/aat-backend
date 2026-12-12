"""Rapoarte doar pentru conducere: filtrare pe copil, terapeut și perioadă + export Excel."""
from datetime import date, datetime
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session as DB

from app.database import get_db
from app.deps import require_role
from app.models import Role, User
from app.services.report import build
from app.timeutil import WEEKDAYS, local

router = APIRouter(prefix="/reports", tags=["reports"])
management = require_role(Role.CONDUCERE)

HEADER_FILL = PatternFill("solid", fgColor="FF0F172A")
HEADER_FONT = Font(bold=True, color="FFFFFFFF")
REVIEW_FILL = PatternFill("solid", fgColor="FFFFF4E5")
DATE_FMT = "dd.mm.yyyy"
TIME_FMT = "hh:mm"
DT_FMT = "dd.mm.yyyy hh:mm"


def _period(date_from: date, date_to: date):
    if date_to < date_from:
        raise HTTPException(422, "Data de final este înainte de data de început")
    if (date_to - date_from).days > 400:
        raise HTTPException(422, "Intervalul maxim este de un an")


@router.get("/data")
def report_data(date_from: date = Query(alias="from"), date_to: date = Query(alias="to"),
                child: int | None = None, therapist: int | None = None,
                db: DB = Depends(get_db), user: User = Depends(management)):
    """Aceleași cifre ca în exportul Excel, pentru ecranul de rapoarte."""
    _period(date_from, date_to)
    return build(db, date_from, date_to, child, therapist)


def _xl(value):
    """Excel nu acceptă fus orar: ora României, fără tzinfo."""
    if isinstance(value, datetime):
        return local(value).replace(tzinfo=None)
    return value


def _sheet(wb, title, header, rows, formats=None, widths=None, highlight=None):
    ws = wb.create_sheet(title)
    ws.append(header)
    for cell in ws[1]:
        cell.font, cell.fill = HEADER_FONT, HEADER_FILL
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for i, row in enumerate(rows):
        ws.append([_xl(v) for v in row])
        if highlight and highlight(i):
            for cell in ws[ws.max_row]:
                cell.fill = REVIEW_FILL
    for col, fmt in (formats or {}).items():
        for cell in ws[col][1:]:
            cell.number_format = fmt
    for i, _ in enumerate(header, start=1):
        ws.column_dimensions[get_column_letter(i)].width = (widths or {}).get(i, 16)
    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = ws.dimensions
    return ws


def _h(minutes):
    return round(minutes / 60, 2) if minutes is not None else None


@router.get("/export.xlsx")
def export(date_from: date = Query(alias="from"), date_to: date = Query(alias="to"),
           child: int | None = None, therapist: int | None = None,
           db: DB = Depends(get_db), user: User = Depends(management)):
    _period(date_from, date_to)
    data = build(db, date_from, date_to, child, therapist)
    t = data["totals"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Sumar"
    info = [
        ("Raport ședințe de terapie – Asociația Autism Transilvania", None),
        ("Perioada", f"{date_from:%d.%m.%Y} – {date_to:%d.%m.%Y}"),
        ("Copil", data["child"] or "Toți"),
        ("Terapeut", data["therapist"] or "Toți"),
        ("Generat la", data["generated_at"]),
        (None, None),
        ("Programări", t["appointments"]),
        ("Ședințe efectuate (câte una pe copil)", t["done"]),
        ("  din care de verificat de coordonator", t["needs_review"]),
        ("Anulări de familie", t["cancelled_family"]),
        ("Anulări de asociație", t["cancelled_association"]),
        ("Absențe", t["absent"]),
        ("Neefectuate (fără start, nemarcate)", t["not_done"]),
        ("Minute planificate (ședințe efectuate)", t["planned_minutes_done"]),
        ("Minute reale (ședințe efectuate)", t["real_minutes"]),
        ("Minute planificate (toate programările active)", t["planned_minutes"]),
        ("Minute de activitate terapeuți (grupul se numără o dată)", t["therapist_activity_minutes"]),
        ("Zile de concediu / medical / nelucrătoare", t["days_off"]),
    ]
    for row in info:
        ws.append([_xl(v) for v in row])
    ws["A1"].font = Font(bold=True, size=14)
    ws["B5"].number_format = DT_FMT
    ws.column_dimensions["A"].width = 58
    ws.column_dimensions["B"].width = 26

    _sheet(wb, "Terapeuți",
           ["Terapeut", "Programări", "Ședințe efectuate", "De verificat", "Ședințe de grup",
            "Ore de activitate (grup = 1 oră)", "Minute planificate (efectuate)", "Minute reale",
            "Minute activitate terapeut", "Minute planificate terapeut", "Anulări familie",
            "Anulări asociație", "Absențe", "Neefectuate", "Normă terapie (ore/zi)",
            "Zile lucrătoare în perioadă", "Țintă terapie (ore)", "Ore activitate realizate"],
           [[x["name"], x["appointments"], x["done"], x["needs_review"], x["group_sessions"],
             x["activities_done"], x["planned_minutes_done"], x["real_minutes"],
             x["activity_minutes"], x["planned_activity_minutes"], x["cancelled_family"],
             x["cancelled_association"], x["absent"], x["not_done"], x["therapy_hours_per_day"],
             x["working_days"], _h(x["target_therapy_minutes"]), _h(x["activity_minutes"])]
            for x in data["therapists"]],
           widths={1: 18})

    _sheet(wb, "Copii",
           ["Copil", "Programări", "Ședințe efectuate", "De verificat", "Minute planificate (efectuate)",
            "Minute reale", "Anulări familie", "Anulări asociație", "Absențe", "Neefectuate"],
           [[x["name"], x["appointments"], x["done"], x["needs_review"], x["planned_minutes_done"],
             x["real_minutes"], x["cancelled_family"], x["cancelled_association"], x["absent"], x["not_done"]]
            for x in data["children"]],
           widths={1: 18})

    rows = data["rows"]
    _sheet(wb, "Ședințe",
           ["Data", "Zi", "Început planificat", "Final planificat", "Copil", "Terapeut", "Tip",
            "Status programare", "Motiv / modificare", "Minute planificate", "Efectuată",
            "Start real", "Stop real", "Minute reale", "Status ședință", "De verificat",
            "Start înregistrat (înainte de corecție)", "Stop înregistrat (înainte de corecție)",
            "Motiv corecție", "Programare inițială", "Terapeut inițial", "Sosire copil",
            "Întârziere sosire (min)", "Întârziere start (min)", "Cauza întârzierii",
            "Predat părintelui", "Întârziere părinte (min)"],
           [[_xl(r["planned_start"]).date(), WEEKDAYS[_xl(r["planned_start"]).weekday()],
             r["planned_start"], r["planned_end"], r["child"], r["therapist"], r["type"],
             r["status_label"], r["reason"], r["planned_minutes"], "da" if r["done"] else "nu",
             r["start_real"], r["end_real"], r["real_minutes"], r["session_status"],
             "; ".join(r["review_reasons"]) if r["needs_review"] else None,
             r["start_real_recorded"], r["end_real_recorded"], r["correction_reason"],
             (f"{_xl(r['original_start']):%d.%m %H:%M}–{_xl(r['original_end']):%H:%M}"
              if r["original_start"] else None),
             r["original_therapist"], r["arrived_at"], r["arrival_delay"], r["start_delay"],
             r["start_delay_cause"], r["handed_over_at"], r["parent_delay"]]
            for r in rows],
           formats={"A": DATE_FMT, "C": TIME_FMT, "D": TIME_FMT, "L": TIME_FMT, "M": TIME_FMT,
                    "Q": TIME_FMT, "R": TIME_FMT, "V": TIME_FMT, "Z": TIME_FMT},
           widths={1: 12, 2: 10, 5: 10, 6: 12, 7: 22, 8: 22, 9: 30, 16: 30, 19: 28, 25: 36},
           highlight=lambda i: rows[i]["needs_review"])

    _sheet(wb, "Concedii și zile libere", ["Data", "Zi", "Tip", "Terapeut", "Notă"],
           [[date.fromisoformat(d["date"]), WEEKDAYS[d["weekday"]], d["type_label"],
             d["therapist"] or "Toată asociația", d["note"]] for d in data["days_off"]],
           formats={"A": DATE_FMT}, widths={3: 20, 4: 20, 5: 40})

    _sheet(wb, "De verificat", ["Data", "Copil", "Terapeut", "Tip", "Motiv", "Status", "Notă coordonator",
                                "Semnalat la", "Rezolvat la"],
           [[date.fromisoformat(e["date"]) if e["date"] else None, e["child"], e["therapist"], e["type"],
             e["reason"], e["status"], e["resolution_note"], e["created_at"], e["resolved_at"]]
            for e in data["exceptions"]],
           formats={"A": DATE_FMT, "H": DT_FMT, "I": DT_FMT}, widths={4: 24, 5: 40, 7: 30})

    file = BytesIO()
    wb.save(file)
    file.seek(0)
    name = f"raport_aat_{date_from}_{date_to}.xlsx"
    return StreamingResponse(
        file,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{name}"'})
