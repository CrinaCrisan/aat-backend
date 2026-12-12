"""Date demo. Rulare: python seed.py  (poate fi rulat de mai multe ori, nu dublează datele)."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.database import SessionLocal
from app.models import (
    Appointment, Child, Group, GroupMember, Role, TherapistAvailability, User,
)
from app.security import hash_password

TZ = ZoneInfo("Europe/Bucharest")
PASSWORD = "parola123"


def get_or_create_user(db, full_name, email, role):
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        user = User(full_name=full_name, email=email, role=role, password_hash=hash_password(PASSWORD))
        db.add(user)
        db.flush()
    return user


def get_or_create_child(db, name):
    child = db.scalar(select(Child).where(Child.full_name == name))
    if not child:
        child = Child(full_name=name)
        db.add(child)
        db.flush()
    return child


def at(day, hour, minute=0):
    return datetime.combine(day, time(hour, minute), tzinfo=TZ)


def main():
    db = SessionLocal()
    try:
        coord = get_or_create_user(db, "Maria Coordonator", "coordonator@aat.ro", Role.COORDONATOR)
        get_or_create_user(db, "Ion Conducere", "conducere@aat.ro", Role.CONDUCERE)
        t1 = get_or_create_user(db, "Ana Terapeut", "terapeut1@aat.ro", Role.TERAPEUT)
        t2 = get_or_create_user(db, "Bogdan Terapeut", "terapeut2@aat.ro", Role.TERAPEUT)

        a = get_or_create_child(db, "Copil A")
        b = get_or_create_child(db, "Copil B")
        get_or_create_child(db, "Copil C")

        # disponibilitate luni-vineri 08:00-16:00 pentru ambii terapeuți
        if not db.scalar(select(TherapistAvailability.id).limit(1)):
            for t in (t1, t2):
                for wd in range(5):
                    db.add(TherapistAvailability(
                        therapist_id=t.id, weekday=wd, start_time=time(8, 0), end_time=time(16, 0)))

        # grup aprobat: A + B
        group = db.scalar(select(Group).where(Group.name == "Grup A+B"))
        if not group:
            group = Group(name="Grup A+B", approved=True)
            db.add(group)
            db.flush()
            db.add_all([GroupMember(group_id=group.id, child_id=a.id),
                        GroupMember(group_id=group.id, child_id=b.id)])

        # orar pentru AZI, doar dacă nu există deja programări azi
        today = datetime.now(TZ).date()
        day_start = at(today, 0)
        exists = db.scalar(select(Appointment.id).where(
            Appointment.start_planned >= day_start,
            Appointment.start_planned < day_start + timedelta(days=1)).limit(1))
        if not exists:
            plan = [
                # (copil, terapeut, ora start, ora stop, grup)
                (a, t1, 9, 10, None),    # A cu Ana 09-10
                (a, t2, 10, 11, None),   # predare directă: A trece la Bogdan 10-11
                (b, t2, 9, 10, None),    # B cu Bogdan 09-10
                (a, t1, 11, 12, group),  # grup A+B cu Ana 11-12
                (b, t1, 11, 12, group),
            ]
            for child, th, h1, h2, grp in plan:
                s, e = at(today, h1), at(today, h2)
                db.add(Appointment(
                    child_id=child.id, therapist_id=th.id, group_id=grp.id if grp else None,
                    start_planned=s, end_planned=e,
                    original_start_planned=s, original_end_planned=e,
                    created_by=coord.id))

        db.commit()
        print("Seed gata. Parola tuturor utilizatorilor:", PASSWORD)
        print("coordonator@aat.ro | conducere@aat.ro | terapeut1@aat.ro | terapeut2@aat.ro")
    finally:
        db.close()


if __name__ == "__main__":
    main()