from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models import SessionStatus


class StartIn(BaseModel):
    appointment_id: int
    # preluare confirmată: ședința anterioară a copilului a rămas deschisă
    takeover: bool = False
    reason: str | None = None
    # terapeutul confirmă pornirea mult înainte / după intervalul programat
    confirm_outside_schedule: bool = False


class CloseIn(BaseModel):
    reason: str = Field(min_length=3)
    end_real: datetime | None = None  # implicit: acum


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    appointment_id: int | None
    child_id: int
    therapist_id: int
    start_real: datetime
    end_real: datetime | None
    status: SessionStatus
    server_time: datetime | None = None
