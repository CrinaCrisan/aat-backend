from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class SessionBrief(BaseModel):
    id: int
    status: str
    start_real: Optional[datetime] = None
    end_real: Optional[datetime] = None


class AppointmentOut(BaseModel):
    id: int
    child_id: int
    child_name: str
    therapist_id: int
    therapist_name: str

    # programarea curentă
    start_planned: datetime
    end_planned: datetime
    planned_minutes: int

    # programarea inițială (nu se modifică niciodată)
    original_start_planned: datetime
    original_end_planned: datetime
    rescheduled: bool

    status: str
    status_reason: Optional[str] = None

    group_id: Optional[int] = None
    is_group: bool = False

    # ședința asociată (dacă există), ca frontend-ul să știe ce buton arată
    session: Optional[SessionBrief] = None


class ScheduleOut(BaseModel):
    date_from: datetime
    date_to: Optional[datetime] = None
    count: int
    items: list[AppointmentOut]