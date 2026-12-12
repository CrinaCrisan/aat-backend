import enum
from datetime import date, datetime, time

from sqlalchemy import (
    JSON, Boolean, Date, DateTime, Enum, Float, ForeignKey, Index, Integer,
    String, Text, Time, UniqueConstraint, func, text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _enum(e):
    # string în DB (nu tip nativ Postgres), mai simplu la migrări:
    # o valoare nouă în enum nu cere modificarea bazei de date
    return Enum(e, native_enum=False, length=30)


# ---------- Enum-uri ----------
class Role(str, enum.Enum):
    TERAPEUT = "TERAPEUT"
    COORDONATOR = "COORDONATOR"
    CONDUCERE = "CONDUCERE"


class AppointmentStatus(str, enum.Enum):
    PLANIFICAT = "PLANIFICAT"
    EFECTUAT = "EFECTUAT"
    ANULAT_FAMILIE = "ANULAT_FAMILIE"
    ANULAT_ASOCIATIE = "ANULAT_ASOCIATIE"
    ABSENT = "ABSENT"


# programări care nu mai ocupă orarul (nu se fac)
INACTIVE_APPOINTMENT = (
    AppointmentStatus.ANULAT_FAMILIE,
    AppointmentStatus.ANULAT_ASOCIATIE,
    AppointmentStatus.ABSENT,
)


class SessionStatus(str, enum.Enum):
    ACTIVA = "ACTIVA"
    INCHISA = "INCHISA"
    NECESITA_VERIFICARE = "NECESITA_VERIFICARE"
    # respinsă de coordonator: nu se numără ca ședință efectuată
    ANULATA = "ANULATA"


class DayEventType(str, enum.Enum):
    SOSIT = "SOSIT"
    PREDAT = "PREDAT"


class ExceptionType(str, enum.Enum):
    PRELUARE_CONFIRMATA = "PRELUARE_CONFIRMATA"
    START_STOP_RAPID = "START_STOP_RAPID"
    START_AFARA_ORARULUI = "START_AFARA_ORARULUI"
    CORECTIE = "CORECTIE"
    ALTA = "ALTA"


class ExceptionStatus(str, enum.Enum):
    IN_ASTEPTARE = "IN_ASTEPTARE"
    APROBAT = "APROBAT"
    RESPINS = "RESPINS"


class DayOffType(str, enum.Enum):
    CONCEDIU = "CONCEDIU"
    MEDICAL = "MEDICAL"
    NELUCRATOR = "NELUCRATOR"


# ---------- Tabele ----------
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(_enum(Role))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # norma terapeutului (foaia „Reguli demo”): ore contract/zi și ore de terapie/zi
    contract_hours_per_day: Mapped[float | None] = mapped_column(Float)
    therapy_hours_per_day: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Child(Base):
    __tablename__ = "children"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str | None] = mapped_column(Text)


class TherapistAvailability(Base):
    """Intervalul de lucru al terapeutului într-o zi a săptămânii (limitele din orar)."""
    __tablename__ = "therapist_availability"

    id: Mapped[int] = mapped_column(primary_key=True)
    therapist_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    weekday: Mapped[int] = mapped_column(Integer)  # 0 = luni ... 6 = duminică
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)


class TherapistBlock(Base):
    """Interval blocat (celulele roșii din orar). Nu se poate programa nimic peste el."""
    __tablename__ = "therapist_blocks"

    id: Mapped[int] = mapped_column(primary_key=True)
    therapist_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    weekday: Mapped[int] = mapped_column(Integer)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    note: Mapped[str | None] = mapped_column(Text)
    # True = ora nu era scrisă explicit în Excel (dedusă); cere clarificare
    needs_clarification: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str | None] = mapped_column(String(30))  # "import" / "manual"


class ChildAvailability(Base):
    """Când poate veni copilul la centru (implicit luni–vineri 08:00–18:30)."""
    __tablename__ = "child_availability"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    weekday: Mapped[int] = mapped_column(Integer)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)


class TherapistChild(Base):
    """Relație copil–terapeut permisă. Dacă terapeutul nu are nicio relație, nu se restricționează."""
    __tablename__ = "therapist_children"
    __table_args__ = (UniqueConstraint("therapist_id", "child_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    therapist_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)


class ForbiddenPair(Base):
    """Doi copii care nu pot fi niciodată în același grup (ex. D.B. + D.C.)."""
    __tablename__ = "forbidden_pairs"
    __table_args__ = (UniqueConstraint("child_a_id", "child_b_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    child_a_id: Mapped[int] = mapped_column(ForeignKey("children.id"))
    child_b_id: Mapped[int] = mapped_column(ForeignKey("children.id"))
    note: Mapped[str | None] = mapped_column(Text)


class Group(Base):
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    approved: Mapped[bool] = mapped_column(Boolean, default=True)
    members: Mapped[list["GroupMember"]] = relationship(back_populates="group", cascade="all, delete-orphan")
    therapists: Mapped[list["GroupTherapist"]] = relationship(back_populates="group", cascade="all, delete-orphan")


class GroupMember(Base):
    __tablename__ = "group_members"
    __table_args__ = (UniqueConstraint("group_id", "child_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    group: Mapped["Group"] = relationship(back_populates="members")


class GroupTherapist(Base):
    """Terapeuții care pot lucra cu grupul. Fără înregistrări = orice terapeut compatibil."""
    __tablename__ = "group_therapists"
    __table_args__ = (UniqueConstraint("group_id", "therapist_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"), index=True)
    therapist_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    group: Mapped["Group"] = relationship(back_populates="therapists")


class Appointment(Base):
    __tablename__ = "appointments"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    therapist_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    group_id: Mapped[int | None] = mapped_column(ForeignKey("groups.id"))

    # programarea curentă (poate fi mutată de coordonator)
    start_planned: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    end_planned: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    # programarea inițială, nu se modifică niciodată
    original_start_planned: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    original_end_planned: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # terapeutul inițial (dacă programarea a fost mutată la alt terapeut)
    original_therapist_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    status: Mapped[AppointmentStatus] = mapped_column(_enum(AppointmentStatus), default=AppointmentStatus.PLANIFICAT)
    status_reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Session(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        # un copil NU poate avea două ședințe active în același timp
        Index(
            "uq_one_active_session_per_child",
            "child_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVA'"),
            sqlite_where=text("status = 'ACTIVA'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    appointment_id: Mapped[int | None] = mapped_column(ForeignKey("appointments.id"), index=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    therapist_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    group_id: Mapped[int | None] = mapped_column(ForeignKey("groups.id"))
    # aceeași valoare pentru toți copiii dintr-o ședință de grup, ca terapeutul
    # să fie numărat o singură oră de activitate (NULL = ședință individuală)
    group_activity_key: Mapped[str | None] = mapped_column(String(64), index=True)

    # orele efective (după eventuala corecție a coordonatorului)
    start_real: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_real: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # orele înregistrate la apăsare, păstrate dacă s-a făcut o corecție
    start_real_recorded: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_real_recorded: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    correction_reason: Mapped[str | None] = mapped_column(Text)
    corrected_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    corrected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    status: Mapped[SessionStatus] = mapped_column(_enum(SessionStatus), default=SessionStatus.ACTIVA)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ChildDayEvent(Base):
    __tablename__ = "child_day_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id"), index=True)
    therapist_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    type: Mapped[DayEventType] = mapped_column(_enum(DayEventType))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # SOSIT: minute de întârziere față de prima programare a zilei
    # PREDAT: minute între finalul ultimei ședințe și predarea către părinte
    parent_delay_minutes: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(Text)


class ExceptionCase(Base):
    __tablename__ = "exceptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[ExceptionType] = mapped_column(_enum(ExceptionType))
    session_id: Mapped[int | None] = mapped_column(ForeignKey("sessions.id"), index=True)
    related_session_id: Mapped[int | None] = mapped_column(ForeignKey("sessions.id"))
    reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ExceptionStatus] = mapped_column(_enum(ExceptionStatus), default=ExceptionStatus.IN_ASTEPTARE)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    entity_type: Mapped[str] = mapped_column(String(50), index=True)
    entity_id: Mapped[int | None] = mapped_column(Integer, index=True)
    action: Mapped[str] = mapped_column(String(50))
    old_value: Mapped[dict | None] = mapped_column(JSON)
    new_value: Mapped[dict | None] = mapped_column(JSON)
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DayOverride(Base):
    """O zi lucrată după programul altei zile (ex. recuperare sâmbătă după programul de vineri,
    sau ziua demo copiată din Excel). Regulile de orar folosesc ziua săptămânii indicată."""
    __tablename__ = "day_overrides"

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(Date, unique=True)
    as_weekday: Mapped[int] = mapped_column(Integer)  # 0 = luni ... 4 = vineri
    note: Mapped[str | None] = mapped_column(Text)


class DayOff(Base):
    __tablename__ = "days_off"

    id: Mapped[int] = mapped_column(primary_key=True)
    # NULL = zi nelucrătoare pentru toată asociația
    therapist_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    date_from: Mapped[date] = mapped_column(Date)
    date_to: Mapped[date] = mapped_column(Date)
    type: Mapped[DayOffType] = mapped_column(_enum(DayOffType))
    note: Mapped[str | None] = mapped_column(Text)
