from app.models import AuditLog


def audit(db, user, entity_type, entity_id, action, old=None, new=None, reason=None):
    db.add(AuditLog(user_id=user.id if user else None, entity_type=entity_type,
                    entity_id=entity_id, action=action, old_value=old,
                    new_value=new, reason=reason))
