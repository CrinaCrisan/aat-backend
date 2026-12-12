from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.models import AuditLog

TZ = ZoneInfo("Europe/Bucharest")


def aware(value: datetime, default=TZ) -> datetime:
    """O oră fără fus orar, trimisă de utilizator, este ora României."""
    return value if value.tzinfo else value.replace(tzinfo=default)


def stored(value: datetime) -> datetime:
    """Postgres întoarce fus orar; ce vine fără el din DB este tratat ca UTC."""
    return aware(value, timezone.utc)


def audit(db, user, entity_type, entity_id, action, old=None, new=None, reason=None):
    db.add(AuditLog(user_id=user.id, entity_type=entity_type, entity_id=entity_id,
                    action=action, old_value=old, new_value=new, reason=reason))
