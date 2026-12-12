# AAT Backend – tracker ședințe de terapie

API FastAPI + PostgreSQL pentru Asociația Autism Transilvania (Code & Cookies 2026, Tema 1).
Frontend: [aat-tracker](https://github.com/elizaconstantin/aat-tracker).

## Rulare locală

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # completează DATABASE_URL și SECRET_KEY
uvicorn app.main:app --reload --port 8000
```

La pornire aplicația:

1. **aplică singură migrările** lipsă (`alembic upgrade head`, cu lock Postgres) – pe Render nu e nevoie de pași separați;
2. **dacă baza nu are niciun utilizator**, încarcă datele demo (conturi, regulile din „Reguli demo”, orarul din „Demo 10 copii” până la finalul lunii).

Date demo manual (idempotent, nu dublează nimic):

```bash
python seed.py               # conturi + reguli + orarul lunii curente
python seed.py --azi vineri  # în plus pune orarul de vineri pe data de azi (util în weekend)
```

Conturi demo (parola `parola123`): `coordonator@aat.ro`, `conducere@aat.ro`,
`terapeut.aa@aat.ro` (A.A.), `terapeut.l@aat.ro` (L.), `terapeut.s@aat.ro` (Ș.).

### Variabile de mediu

| Variabilă | Implicit | Rol |
|---|---|---|
| `DATABASE_URL` | – | ex. `postgresql+psycopg://user:parola@host/db?sslmode=require` |
| `SECRET_KEY` | – | cheia pentru tokenurile JWT |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 720 | durata sesiunii de login |
| `CORS_ORIGINS` | – | URL-uri suplimentare de frontend, separate prin virgulă |
| `AUTO_MIGRATE` | true | migrări automate la pornire |
| `SEED_IF_EMPTY` | true | date demo dacă baza e goală |

## Teste

Rulează pe o bază Postgres separată, care **se golește**:

```bash
TEST_DATABASE_URL=postgresql+psycopg://user@host/aat_test pytest -q
```

`tests/test_scenarii.py` acoperă scenariile din cerințe: import cu reguli demo, drepturi pe roluri,
predare directă + ședință uitată deschisă (preluare confirmată, corecție cu istoric), părinte întârziat,
anulare / absență, grup de doi copii, start/stop rapid în serie, demonstrația „Tracker” (A.S. vineri:
90 min planificate, 70 reale), export Excel, demonstrația „Planner” (L. lipsește miercuri),
disponibilitatea lui A.S. după 14:00, WebSocket live, plecare mai devreme, demo în weekend.

## Ce face

**Roluri** – Terapeut: orarul propriu, sosit/predat, start/stop. Coordonator: orarele tuturor, vedere live,
modificări de program, aprobări, reguli. Conducere: vedere live + rapoarte și export.

**Ședințe** (`/sessions`)
- start doar pentru programările de azi; pornirea cu mult înainte / după interval cere confirmare și e semnalată;
- un copil nu poate avea două ședințe active (index unic în DB); preluare confirmată cu motiv: ședința uitată
  se închide, cea nouă pornește, cazul ajunge la coordonator;
- grup aprobat: câte o ședință pe copil, start/stop împreună, o singură oră de activitate pentru terapeut;
- semnalare automată: ședință sub 3 minute sau ≥ 3 opriri în 10 minute (start/stop rapid în serie);
- coordonatorul poate închide o ședință uitată (cu motiv).

**Sosit / predat** (`/children/{id}/arrived`, `/handed-over`) – întârzierea sosirii față de prima programare a
zilei și întârzierea părintelui față de finalul ultimei ședințe; se păstrează separat de ora ședinței.

**Programări** (`/appointments`) – creare (individual sau grup), mutare / scurtare / alt terapeut, anulare de
familie sau de asociație, absență, plecare mai devreme. Programarea și terapeutul inițial rămân în istoric
(`audit_log`). Toate verifică regulile de orar.

**Reguli de orar** (`app/services/rules.py`) – relație copil–terapeut, programul terapeutului, intervalele
blocate (celulele roșii din Excel), disponibilitatea copilului, concedii / zile nelucrătoare, suprapuneri,
grupuri aprobate, perechi interzise, terapeuții permiși pe grup, zile lucrate după programul altei zile.

**Aprobări** (`/exceptions`) – aprobă (opțional cu corecția orelor; ora înregistrată rămâne vizibilă),
respinge (ședința nu se mai numără), istoric.

**Live** (`/live`, `/ws/live`) – terapeuți: în ședință / programat dar nepornit / liber / în afara programului /
concediu; copii: în ședință, în centru, predat, nesosit. După orice modificare serverul trimite
`{"type": "live_changed"}` prin WebSocket.

**Import Excel** (`/schedule/import`) – foaia „Demo 10 copii” (sau „Orar general”); moduri: toată luna
(aceeași săptămână se repetă), o săptămână, o singură zi pe o dată aleasă. Celulele roșii = blocaje
(textul din ele nu autorizează ședința), notațiile cu „?” și blocajele fără oră sunt semnalate pentru
clarificare, ședințele imposibil de plasat sunt listate cu motivul.

**Planificator** (`/planner`) – terapeut absent: mută ședințele doar la terapeuți compatibili, în
intervale libere și neblocate (aceeași oră, apoi cea mai apropiată oră liberă); ce nu încape rămâne
vizibil. Lista programărilor care încalcă regulile și replanificare automată.

**Rapoarte** (`/reports/data`, `/reports/export.xlsx`, doar conducere) – filtrare pe copil, terapeut,
perioadă; foi: Sumar, Terapeuți (normă, ore de activitate cu grupul numărat o dată), Copii, Ședințe
(planificat vs. real, corecții, întârzieri, predări), Concedii și zile libere, De verificat.

Documentația interactivă: `/docs`.
