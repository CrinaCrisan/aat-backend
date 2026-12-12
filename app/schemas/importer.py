from datetime import date, datetime

from pydantic import BaseModel


class PreviewItem(BaseModel):
    therapist: str
    children: list[str]
    start_planned: datetime
    end_planned: datetime


class ImportOut(BaseModel):
    dry_run: bool
    sheet: str
    week_start: date
    weeks: int
    therapists_created: list[str]
    children_created: list[str]
    groups_created: list[str]
    appointments_created: int
    duplicates_skipped: int
    conflicts_skipped: int
    conflicts: list[str]
    warnings: list[str]
    preview: list[PreviewItem]