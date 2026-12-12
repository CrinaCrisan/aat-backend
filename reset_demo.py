from sqlalchemy import delete, or_, select, update

from app.database import SessionLocal
from app.models import (Appointment, AppointmentStatus, ChildDayEvent,
                        ExceptionCase, Session)

db = SessionLocal()
extra = db.scalars(select(Appointment).where(Appointment.created_by.is_(None))).all()

print("Sedinte de sters:", len(db.scalars(select(Session.id)).all()))
print("Programari de sters:")
for a in extra:
    print("  id", a.id, "copil", a.child_id, "terapeut", a.therapist_id, a.start_planned)

if input("Scrie DA ca sa stergi: ") == "DA":
    db.execute(delete(ExceptionCase).where(or_(
        ExceptionCase.session_id.is_not(None),
        ExceptionCase.related_session_id.is_not(None))))
    db.execute(delete(Session))
    db.execute(delete(ChildDayEvent))
    db.execute(delete(Appointment).where(Appointment.created_by.is_(None)))
    db.execute(update(Appointment)
               .where(Appointment.status == AppointmentStatus.EFECTUAT)
               .values(status=AppointmentStatus.PLANIFICAT))
    db.commit()
    print("Gata.")
else:
    print("Nu am sters nimic.")
