from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models import SessionStatus


class StartIn(BaseModel):
    appointment_id: int
    takeover: bool = False
    reason: str | None = None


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
