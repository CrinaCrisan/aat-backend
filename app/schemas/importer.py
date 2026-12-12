from datetime import date, datetime

from pydantic import BaseModel


class PreviewItem(BaseModel):
    therapist: str
    children: list[str]
    start_planned: datetime
    end_planned: datetime


class ImpossibleItem(BaseModel):
    when: str
    therapist: str
    children: list[str]
    source: str
    reasons: list[str]


class AccountOut(BaseModel):
    name: str
    email: str
    password: str


class ImportOut(BaseModel):
    dry_run: bool
    sheet: str
    mode: str
    week_start: date
    date_from: date
    date_to: date
    weeks: int
    dates: list[date]
    therapists_created: list[str]
    accounts: list[AccountOut]
    children_created: list[str]
    groups_created: list[str]
    rules_applied: bool
    blocks_imported: int
    appointments_created: int
    duplicates_skipped: int
    conflicts_skipped: int
    conflicts: list[str]
    impossible: list[ImpossibleItem]
    warnings: list[str]
    preview: list[PreviewItem]
