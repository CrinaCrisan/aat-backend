"""Date demo (idempotent, nu dublează nimic).

Rulare:
    python seed.py                 # conturi + reguli demo + orarul din „Demo 10 copii” până la finalul lunii
    python seed.py --azi joi       # în plus, pune orarul de joi din Excel pe data de azi (util în weekend)
    python seed.py --data 2026-12-13 --zi vineri

Conturi (parola: parola123):
    coordonator@aat.ro, conducere@aat.ro,
    terapeut.aa@aat.ro (A.A.), terapeut.l@aat.ro (L.), terapeut.s@aat.ro (Ș.)
"""
import argparse
from datetime import date

from app.database import SessionLocal
from app.migrations import upgrade_database
from app.services.demo_rules import DEFAULT_PASSWORD
from app.services.seed import seed_demo
from app.timeutil import today

ZILE = {"luni": 0, "marti": 1, "marți": 1, "miercuri": 2, "joi": 3, "vineri": 4}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--azi", metavar="ZI", help="pune ziua din Excel (luni..vineri) pe data de azi")
    p.add_argument("--data", type=date.fromisoformat, help="data pe care se pune ziua aleasă (cu --zi)")
    p.add_argument("--zi", metavar="ZI", help="ziua din Excel (luni..vineri), folosită cu --data")
    args = p.parse_args()

    upgrade_database()
    db = SessionLocal()
    try:
        r = seed_demo(db)
        print(f"Orar: {r['import']['appointments_created'] if r['import'] else 0} programări noi.")
        target, day = None, None
        if args.azi:
            target, day = today(), args.azi
        elif args.data and args.zi:
            target, day = args.data, args.zi
        if target:
            wd = ZILE.get(day.lower())
            if wd is None:
                raise SystemExit("Ziua trebuie să fie: luni, marti, miercuri, joi sau vineri")
            r = seed_demo(db, mode="zi", target_date=target, source_weekday=wd)
            print(f"{day} pe {target}: {r['import']['appointments_created']} programări noi.")
    finally:
        db.close()
    print("Gata. Parola tuturor conturilor demo:", DEFAULT_PASSWORD)
    print("coordonator@aat.ro | conducere@aat.ro | terapeut.aa@aat.ro | terapeut.l@aat.ro | terapeut.s@aat.ro")


if __name__ == "__main__":
    main()
