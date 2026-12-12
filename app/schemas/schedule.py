from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class SessionBrief(BaseModel):
    id: int
    status: str
    start_real: Optional[datetime] = None
    end_real: Optional[datetime] = None
    # orele înregistrate la apăsare, dacă ulterior s-a făcut o corecție
    start_real_recorded: Optional[datetime] = None
    end_real_recorded: Optional[datetime] = None
    corrected: bool = False
    correction_reason: Optional[str] = None
    real_minutes: Optional[int] = None
    group_activity_key: Optional[str] = None
    pending_review: list[str] = []


class TakeoverInfo(BaseModel):
    exception_id: int
    status: str
    reason: Optional[str] = None
    closed_session_therapist: Optional[str] = None
    closed_session_start: Optional[datetime] = None
    closed_at: Optional[datetime] = None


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
    original_therapist_name: Optional[str] = None
    rescheduled: bool

    status: str
    status_reason: Optional[str] = None

    group_id: Optional[int] = None
    group_name: Optional[str] = None
    is_group: bool = False
    group_children: list[str] = []

    # ședința asociată (dacă există), ca frontend-ul să știe ce buton arată
    session: Optional[SessionBrief] = None
    takeover: Optional[TakeoverInfo] = None

    # ziua copilului (peste toți terapeuții)
    is_first_of_day: bool = False
    is_last_of_day: bool = False
    child_arrived_at: Optional[datetime] = None
    child_arrival_delay_minutes: Optional[int] = None
    child_handed_over_at: Optional[datetime] = None
    parent_delay_minutes: Optional[int] = None


class ScheduleOut(BaseModel):
    date_from: datetime
    date_to: Optional[datetime] = None
    count: int
    server_time: datetime
    items: list[AppointmentOut]
