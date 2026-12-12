"""Ora României și conversii. Toate orele se salvează cu fus orar (UTC în DB)."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Bucharest")

# ziua de lucru a centrului (copiii sunt disponibili 08:00–18:30 în demo)
DAY_START = time(8, 0)
DAY_END = time(18, 30)

WEEKDAYS = ["luni", "marți", "miercuri", "joi", "vineri", "sâmbătă", "duminică"]


_frozen: datetime | None = None


def freeze(value: datetime | None) -> None:
    """Doar pentru teste: fixează ora curentă (None = ora reală)."""
    global _frozen
    _frozen = value


def now() -> datetime:
    return _frozen.astimezone(timezone.utc) if _frozen else datetime.now(timezone.utc)


def today() -> date:
    return now().astimezone(TZ).date()


def aware(value: datetime, default=TZ) -> datetime:
    """O oră fără fus orar, trimisă de utilizator, este ora României."""
    return value if value.tzinfo else value.replace(tzinfo=default)


def stored(value: datetime | None) -> datetime | None:
    """Postgres întoarce fus orar; ce vine fără el din DB este tratat ca UTC."""
    if value is None:
        return None
    return aware(value, timezone.utc)


def local(value: datetime | None) -> datetime | None:
    return stored(value).astimezone(TZ) if value else None


def local_date(value: datetime) -> date:
    return local(value).date()


def day_bounds(d: date) -> tuple[datetime, datetime]:
    return (datetime.combine(d, time.min, tzinfo=TZ),
            datetime.combine(d + timedelta(days=1), time.min, tzinfo=TZ))


def at(d: date, t: time) -> datetime:
    return datetime.combine(d, t, tzinfo=TZ)


def hm(value) -> str:
    if value is None:
        return "–"
    if isinstance(value, datetime):
        value = local(value)
    return f"{value.hour:02d}:{value.minute:02d}"


def minutes_between(start: datetime | None, end: datetime | None) -> int | None:
    if not start or not end:
        return None
    return round((stored(end) - stored(start)).total_seconds() / 60)
