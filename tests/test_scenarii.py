"""Scenariile din cerințe și din foaia „Reguli demo”, în ordine cronologică (14–23 decembrie 2026).

Orarul vine din foaia „Demo 10 copii”; terapeuții sunt A.A., L. și Ș.
"""
from io import BytesIO

import pytest

from openpyxl import load_workbook

from app import timeutil
from tests.conftest import DEMO_XLSX, at

COORD, CONDUCERE = "coordonator@aat.ro", "conducere@aat.ro"
AA, L, S = "terapeut.aa@aat.ro", "terapeut.l@aat.ro", "terapeut.s@aat.ro"


def freeze(*args):
    timeutil.freeze(at(*args))


def find(items, child, hour, minute=0):
    for it in items:
        st = timeutil.local(timeutil.stored(__import__("datetime").datetime.fromisoformat(it["start_planned"])))
        if it["child_name"] == child and (st.hour, st.minute) == (hour, minute):
            return it
    raise AssertionError(f"nu găsesc {child} la {hour}:{minute:02d}")


def my_day(api, day):
    r = api.get("/schedule/me", params={"date_from": day, "date_to": day})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def upload(api, **params):
    with open(DEMO_XLSX, "rb") as f:
        return api.post("/schedule/import", files={"file": ("Date_Demo_Hackaton_AAT.xlsx", f)}, params=params)


# ---------- 1. coordonatorul încarcă orarul ----------
def test_01_import_orar_cu_reguli_demo(login):
    freeze(2026, 12, 13, 10)  # duminică
    coord = login(COORD)
    r = upload(coord, week_start="2026-12-14", mode="luna", dry_run=True)
    assert r.status_code == 200, r.text
    preview = r.json()
    # aceeași săptămână se repetă în fiecare săptămână a lunii: 41 + 41 + 34 (28–31 dec, luni–joi)
    assert preview["appointments_created"] == 116
    assert preview["conflicts_skipped"] == 0
    assert preview["blocks_imported"] == 5
    assert preview["rules_applied"] is True
    assert {a["email"] for a in preview["accounts"]} == {AA, L, S}
    assert any("cere clarificare" in w for w in preview["warnings"])
    # previzualizarea nu salvează nimic
    assert coord.get("/schedule", params={"day": "2026-12-14"}).json()["count"] == 0

    r = upload(coord, week_start="2026-12-14", mode="luna", dry_run=False)
    assert r.json()["appointments_created"] == 116
    assert coord.get("/schedule", params={"day": "2026-12-14"}).json()["count"] == 9
    # reimportul nu dublează
    r = upload(coord, week_start="2026-12-14", mode="luna", dry_run=False)
    assert r.json()["appointments_created"] == 0 and r.json()["duplicates_skipped"] == 116

    therapists = {t["full_name"]: t for t in coord.get("/therapists", params={"details": True}).json()}
    assert therapists["L."]["contract_hours_per_day"] == 6 and therapists["L."]["therapy_hours_per_day"] == 5
    assert any(b["weekday"] == 3 and b["start_time"] == "16:00" for b in therapists["A.A."]["blocks"])
    groups = {g["name"]: g for g in coord.get("/groups").json()}
    assert groups["Grup A.C. + A.S."]["approved"] and not groups["Grup A.C. + A.S. + N.D."]["approved"]
    assert sorted(groups["Grup A.C. + A.S."]["therapists"]) == ["A.A.", "L."]


def test_02_drepturi_pe_roluri(login):
    assert login(AA).get("/schedule").status_code == 403
    assert login(AA).get("/live").status_code == 403
    assert login(COORD).post("/sessions/start", {"appointment_id": 1}).status_code == 403
    assert login(COORD).get("/reports/data", params={"from": "2026-12-14", "to": "2026-12-14"}).status_code == 403
    assert login(CONDUCERE).get("/reports/data", params={"from": "2026-12-14", "to": "2026-12-14"}).status_code == 200
    assert login(CONDUCERE).post("/appointments/1/cancel", {"reason": "test"}).status_code == 403


# ---------- 2. predare directă + ședință uitată deschisă (luni 14) ----------
def test_03_preluare_cu_sedinta_uitata(login):
    l_, aa, coord = login(L), login(AA), login(COORD)
    freeze(2026, 12, 14, 13, 0)
    ac = find(my_day(l_, "2026-12-14"), "A.C.", 13)
    assert ac["is_first_of_day"] and not ac["is_last_of_day"]
    assert l_.post(f"/children/{ac['child_id']}/arrived").json()["parent_delay_minutes"] == 0
    assert l_.post("/sessions/start", {"appointment_id": ac["id"]}).status_code == 200
    # același copil nu poate avea două ședințe active
    freeze(2026, 12, 14, 15, 2)
    ac2 = find(my_day(aa, "2026-12-14"), "A.C.", 15)
    assert ac2["is_last_of_day"]
    r = aa.post("/sessions/start", {"appointment_id": ac2["id"]})
    assert r.status_code == 409
    detail = r.json()["detail"]
    assert detail["code"] == "SEDINTA_DESCHISA" and detail["message"] == "Ședința anterioară este încă deschisă"
    assert detail["open"][0]["therapist"] == "L."
    assert aa.post("/sessions/start", {"appointment_id": ac2["id"], "takeover": True}).status_code == 422
    r = aa.post("/sessions/start", {"appointment_id": ac2["id"], "takeover": True, "reason": "A uitat să oprească"})
    assert r.status_code == 200, r.text

    pending = coord.get("/exceptions").json()
    case = next(e for e in pending if e["type"] == "PRELUARE_CONFIRMATA")
    assert case["therapist"] == "L." and case["taken_over_by"] == "A.A." and case["session_status"] == "NECESITA_VERIFICARE"
    assert timeutil.local(__import__("datetime").datetime.fromisoformat(case["end_real"])).strftime("%H:%M") == "15:02"

    # coordonatorul corectează ora; ora înregistrată rămâne vizibilă
    freeze(2026, 12, 14, 15, 10)
    assert coord.post(f"/exceptions/{case['id']}/approve", {"end_real": "2026-12-14T15:00:00"}).status_code == 422
    r = coord.post(f"/exceptions/{case['id']}/approve",
                   {"end_real": "2026-12-14T15:00:00", "note": "Confirmat telefonic cu L."})
    assert r.status_code == 200 and r.json()["session_status"] == "INCHISA"
    done = next(e for e in coord.get("/exceptions", params={"status": "REZOLVATE"}).json() if e["id"] == case["id"])
    assert done["real_minutes"] == 120
    assert timeutil.local(__import__("datetime").datetime.fromisoformat(done["end_real_recorded"])).strftime("%H:%M") == "15:02"
    mine = find(my_day(aa, "2026-12-14"), "A.C.", 15)
    assert mine["takeover"]["status"] == "APROBAT" and mine["takeover"]["closed_session_therapist"] == "L."

    freeze(2026, 12, 14, 16, 0)
    assert aa.post(f"/sessions/{mine['session']['id']}/stop").status_code == 200
    freeze(2026, 12, 14, 16, 5)
    assert aa.post(f"/children/{ac['child_id']}/handed-over").json()["parent_delay_minutes"] == 5


# ---------- 3. predare cu părinte întârziat, anulare, absență (marți 15) ----------
def test_04_parinte_intarziat_anulare_absenta(login):
    aa, s_, coord = login(AA), login(S), login(COORD)
    freeze(2026, 12, 15, 12, 30)
    am = find(my_day(aa, "2026-12-15"), "A.M.", 12, 30)
    assert am["is_first_of_day"]
    aa.post(f"/children/{am['child_id']}/arrived")
    sid = aa.post("/sessions/start", {"appointment_id": am["id"]}).json()["id"]
    freeze(2026, 12, 15, 13, 30)
    aa.post(f"/sessions/{sid}/stop")

    freeze(2026, 12, 15, 14, 0)
    am2 = find(my_day(s_, "2026-12-15"), "A.M.", 14)
    assert am2["is_last_of_day"] and am2["child_arrived_at"] is not None
    sid = s_.post("/sessions/start", {"appointment_id": am2["id"]}).json()["id"]
    freeze(2026, 12, 15, 15, 30)
    s_.post(f"/sessions/{sid}/stop")
    freeze(2026, 12, 15, 15, 42)
    assert s_.post(f"/children/{am2['child_id']}/handed-over").json()["parent_delay_minutes"] == 12
    nxt = find(my_day(s_, "2026-12-15"), "A.S.", 15, 30)
    s_.post("/sessions/start", {"appointment_id": nxt["id"]})
    freeze(2026, 12, 15, 16, 0)
    s_.post(f"/sessions/{find(my_day(s_, '2026-12-15'), 'A.S.', 15, 30)['session']['id']}/stop")

    # anulare de familie: dispare din lista terapeutului, rămâne în raport
    dc = find(my_day(s_, "2026-12-15"), "D.C.", 17)
    assert coord.post(f"/appointments/{dc['id']}/cancel", {"reason": "Anulat de familie", "by": "familie"}).status_code == 200
    assert all(i["id"] != dc["id"] for i in my_day(s_, "2026-12-15"))
    # absență marcată de coordonator după clarificare
    as_l = find(my_day(login(L), "2026-12-15"), "A.S.", 13, 30)
    assert coord.post(f"/appointments/{as_l['id']}/absent", {"reason": "Nu a venit, familia nu a anunțat"}).status_code == 200

    freeze(2026, 12, 15, 19, 0)
    rep = login(CONDUCERE).get("/reports/data", params={"from": "2026-12-15", "to": "2026-12-15"}).json()
    rows = {(r["child"], r["therapist"], timeutil.local(__import__("datetime").datetime.fromisoformat(r["planned_start"])).strftime("%H:%M")): r
            for r in rep["rows"]}
    assert rows[("D.C.", "Ș.", "17:00")]["status_label"] == "Anulată de familie"
    assert rows[("A.S.", "L.", "13:30")]["status_label"] == "Absent"
    # lipsa unui start NU devine automat absență
    assert rows[("A.S.", "A.A.", "14:30")]["status_label"] == "Neefectuată (fără start)"
    late = rows[("A.S.", "Ș.", "15:30")]
    assert late["start_delay"] == 12 and "A.M." in late["start_delay_cause"] and "12 min" in late["start_delay_cause"]
    assert rows[("A.M.", "Ș.", "14:00")]["parent_delay"] == 12
    assert rep["totals"]["cancelled_family"] == 1 and rep["totals"]["absent"] == 1


# ---------- 4. grup de doi copii (miercuri 16) ----------
def test_05_grup_doi_copii(login):
    coord, aa = login(COORD), login(AA)
    freeze(2026, 12, 15, 19, 0)
    kids = {c["full_name"]: c["id"] for c in coord.get("/children").json()}
    ths = {t["full_name"]: t["id"] for t in coord.get("/therapists").json()}
    body = {"therapist_id": ths["A.A."], "start_planned": "2026-12-16T16:00:00", "end_planned": "2026-12-16T17:00:00"}

    r = coord.post("/appointments", {**body, "child_ids": [kids["D.B."], kids["D.C."]]})
    assert r.status_code == 409 and "interzisă" in r.json()["detail"]["message"]
    r = coord.post("/appointments", {**body, "child_ids": [kids["A.C."], kids["A.S."], kids["N.D."]]})
    assert r.status_code == 409 and "nu este încă aprobat" in r.json()["detail"]["message"]
    r = coord.post("/appointments", {**body, "therapist_id": ths["Ș."], "child_ids": [kids["A.C."], kids["A.S."]]})
    assert r.status_code == 409 and "doar de" in r.json()["detail"]["message"]
    r = coord.post("/appointments", {**body, "child_ids": [kids["A.R."]]})
    assert r.status_code == 409 and "nu lucrează cu" in r.json()["detail"]["message"]
    r = coord.post("/appointments", {**body, "child_ids": [kids["A.C."], kids["A.S."]]})
    assert r.status_code == 201, r.text

    freeze(2026, 12, 16, 16, 0)
    items = [i for i in my_day(aa, "2026-12-16") if i["is_group"]]
    assert len(items) == 2 and sorted(items[0]["group_children"]) == ["A.C.", "A.S."]
    r = aa.post("/sessions/start", {"appointment_id": items[0]["id"], "confirm_outside_schedule": True})
    assert r.status_code == 200, r.text
    live = coord.get("/live").json()
    me = next(t for t in live["therapists"] if t["name"] == "A.A.")
    assert me["state"] == "IN_SEDINTA" and len(me["sessions"]) == 2
    freeze(2026, 12, 16, 17, 0)
    assert aa.post(f"/sessions/{r.json()['id']}/stop").status_code == 200
    items = [i for i in my_day(aa, "2026-12-16") if i["is_group"]]
    assert all(i["session"]["status"] == "INCHISA" and i["session"]["real_minutes"] == 60 for i in items)

    rep = login(CONDUCERE).get("/reports/data", params={"from": "2026-12-16", "to": "2026-12-16",
                                                       "therapist": ths["A.A."]}).json()
    t = rep["therapists"][0]
    # 2 ședințe (câte una pe copil), dar o singură oră de activitate pentru terapeut
    assert t["done"] == 2 and t["group_sessions"] == 2 and t["activities_done"] == 1
    assert t["real_minutes"] == 120 and t["activity_minutes"] == 60

    # trio-ul devine posibil după aprobarea coordonatorului
    trio = next(g for g in coord.get("/groups").json() if len(g["child_ids"]) == 3)
    assert coord.patch(f"/groups/{trio['id']}", {"approved": True}).json()["approved"] is True


# ---------- 5. start/stop rapid în serie + pornire în afara orarului (joi 17) ----------
def test_06_start_stop_rapid(login):
    s_, coord = login(S), login(COORD)
    freeze(2026, 12, 17, 13, 0)
    items = my_day(s_, "2026-12-17")
    r = s_.post("/sessions/start", {"appointment_id": items[0]["id"]})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "IN_AFARA_ORARULUI"
    tomorrow = my_day(s_, "2026-12-18")[0]
    assert s_.post("/sessions/start", {"appointment_id": tomorrow["id"]}).json()["detail"]["code"] == "NU_E_AZI"

    ids = []
    for i, it in enumerate(items):
        freeze(2026, 12, 17, 13, i, 0)
        sid = s_.post("/sessions/start", {"appointment_id": it["id"], "confirm_outside_schedule": True}).json()["id"]
        freeze(2026, 12, 17, 13, i, 40)
        assert s_.post(f"/sessions/{sid}/stop").status_code == 200
        ids.append(sid)
    after = my_day(s_, "2026-12-17")
    assert all(i["session"]["status"] == "NECESITA_VERIFICARE" for i in after)
    assert all("Start/stop rapid" in i["session"]["pending_review"] for i in after)
    # minutele reale rămân reale (nu 3 ore de terapie)
    assert sum(i["session"]["real_minutes"] for i in after) <= 3

    rapid = [e for e in coord.get("/exceptions").json() if e["session_id"] == ids[0]]
    assert coord.post(f"/exceptions/{rapid[0]['id']}/reject", {}).status_code == 422
    r = coord.post(f"/exceptions/{rapid[0]['id']}/reject", {"note": "Start accidental"})
    assert r.status_code == 200 and r.json()["session_status"] == "ANULATA"
    first = next(i for i in my_day(s_, "2026-12-17") if i["id"] == items[0]["id"])
    assert first["status"] == "PLANIFICAT"
    rep = login(CONDUCERE).get("/reports/data", params={"from": "2026-12-17", "to": "2026-12-17"}).json()
    ș = next(t for t in rep["therapists"] if t["name"] == "Ș.")
    assert ș["done"] == 2 and ș["needs_review"] == 2


# ---------- 6. demonstrația „Tracker” din Reguli demo (vineri 18) ----------
def test_07_tracker_as_vineri(login):
    aa, coord = login(AA), login(COORD)
    freeze(2026, 12, 18, 14, 20)
    a_s = find(my_day(aa, "2026-12-18"), "A.S.", 14)
    assert a_s["planned_minutes"] == 90 and a_s["is_first_of_day"] and a_s["is_last_of_day"]
    assert aa.post(f"/children/{a_s['child_id']}/arrived").json()["parent_delay_minutes"] == 20
    assert aa.post(f"/children/{a_s['child_id']}/arrived").status_code == 409
    sid = aa.post("/sessions/start", {"appointment_id": a_s["id"]}).json()["id"]

    live = coord.get("/live").json()
    states = {t["name"]: t["state"] for t in live["therapists"]}
    assert states["A.A."] == "IN_SEDINTA"
    assert states["L."] == "PROGRAMAT_NEINCEPUT"  # L. are 13:30–15:30 cu A.R., nepornită
    assert states["Ș."] == "LIBER"
    kid = next(c for c in live["children"] if c["name"] == "A.S.")
    assert kid["state"] == "IN_SEDINTA" and kid["therapist"] == "A.A."

    freeze(2026, 12, 18, 15, 30)
    assert aa.post(f"/sessions/{sid}/stop").json()["status"] == "INCHISA"
    done = find(my_day(aa, "2026-12-18"), "A.S.", 14)
    assert done["planned_minutes"] == 90 and done["session"]["real_minutes"] == 70
    assert done["status"] == "EFECTUAT"


# ---------- 7. conducerea exportă în Excel ----------
def test_08_export_excel(login):
    ths = {t["full_name"]: t["id"] for t in login(COORD).get("/therapists").json()}
    freeze(2026, 12, 18, 18, 0)
    r = login(CONDUCERE).get("/reports/export.xlsx", params={"from": "2026-12-14", "to": "2026-12-18"})
    assert r.status_code == 200
    wb = load_workbook(BytesIO(r.content))
    assert wb.sheetnames == ["Sumar", "Terapeuți", "Copii", "Ședințe", "Concedii și zile libere", "De verificat"]
    assert wb["Sumar"]["B5"].value.strftime("%d.%m %H:%M") == "18.12 18:00"  # ora României, o singură conversie
    rows = list(wb["Ședințe"].iter_rows(values_only=True))
    head = rows[0]
    col = {h: i for i, h in enumerate(head)}
    as_row = next(r for r in rows[1:] if r[col["Copil"]] == "A.S." and r[col["Terapeut"]] == "A.A."
                  and r[col["Data"]].day == 18)
    assert as_row[col["Minute planificate"]] == 90 and as_row[col["Minute reale"]] == 70
    assert as_row[col["Efectuată"]] == "da" and as_row[col["Întârziere sosire (min)"]] == 20
    takeover = next(r for r in rows[1:] if r[col["Copil"]] == "A.C." and r[col["Terapeut"]] == "L."
                    and r[col["Data"]].day == 14)
    assert takeover[col["Minute reale"]] == 120
    assert takeover[col["Stop înregistrat (înainte de corecție)"]].strftime("%H:%M") == "15:02"
    data = login(CONDUCERE).get("/reports/data", params={"from": "2026-12-14", "to": "2026-12-18",
                                                        "therapist": ths["A.A."]}).json()
    assert all(r["therapist"] == "A.A." for r in data["rows"])
    assert data["therapists"][0]["therapy_hours_per_day"] == 6.5


# ---------- 8. demonstrația „Planner”: L. lipsește miercuri (23) ----------
def test_09_planner_l_lipseste_miercuri(login):
    coord = login(COORD)
    freeze(2026, 12, 19, 10, 0)
    ths = {t["full_name"]: t["id"] for t in coord.get("/therapists").json()}
    body = {"therapist_id": ths["L."], "date": "2026-12-23", "reason": "Concediu medical"}
    preview = coord.post("/planner/redistribute", {**body, "dry_run": True}).json()
    moved = {m["children"][0]: m for m in preview["moved"]}
    assert set(moved) == {"N.D.", "D.B.", "A.R."} and preview["unplaced"] == []
    assert moved["N.D."]["to_therapist"] == "A.A." and moved["N.D."]["same_time"] is True
    assert moved["D.B."]["to_therapist"] == "A.A."  # singurul compatibil; altă oră liberă
    assert moved["A.R."]["to_therapist"] == "Ș."
    assert coord.get("/days-off").json() == []  # previzualizarea nu salvează

    r = coord.post("/planner/redistribute", {**body, "dry_run": False}).json()
    assert len(r["moved"]) == 3
    day = coord.get("/schedule", params={"day": "2026-12-23"}).json()["items"]
    assert not [i for i in day if i["therapist_name"] == "L."]
    nd = next(i for i in day if i["child_name"] == "N.D." and i["therapist_name"] == "A.A."
              and i["original_therapist_name"] == "L.")
    assert nd["rescheduled"] and "Redistribuire" in nd["status_reason"]
    assert coord.get("/planner/problems", params={"date_from": "2026-12-21", "date_to": "2026-12-31"}).json() == []
    assert len(coord.get("/days-off").json()) == 1


# ---------- 9. disponibilitatea lui A.S. doar după 14:00 ----------
def test_10_disponibilitate_as_dupa_14(login):
    coord = login(COORD)
    freeze(2026, 12, 19, 10, 0)
    kids = {c["full_name"]: c["id"] for c in coord.get("/children").json()}
    week = [{"weekday": wd, "start_time": "14:00", "end_time": "18:30"} for wd in range(5)]
    assert coord.put(f"/children/{kids['A.S.']}/availability", week).status_code == 200
    problems = coord.get("/planner/problems", params={"date_from": "2026-12-21", "date_to": "2026-12-31"}).json()
    assert len(problems) == 2 and all(p["children"] == ["A.S."] for p in problems)
    assert all("nu este disponibil" in " ".join(p["reasons"]) for p in problems)

    # generatorul (importul) respectă limita și arată ce nu se poate plasa
    r = upload(coord, mode="zi", target_date="2027-01-05", source_weekday=1, dry_run=True).json()
    assert any(i["children"] == ["A.S."] and i["therapist"] == "L." for i in r["impossible"])
    assert r["appointments_created"] == 7  # 8 ședințe marți, una imposibilă

    ids = [i for p in problems for i in p["appointment_ids"]]
    plan = coord.post("/planner/replan", {"appointment_ids": ids, "dry_run": False}).json()
    assert len(plan["moved"]) == 2 and plan["unplaced"] == []
    assert all(timeutil.local(__import__("datetime").datetime.fromisoformat(m["new_start"])).hour >= 14
               for m in plan["moved"])
    assert coord.get("/planner/problems", params={"date_from": "2026-12-21", "date_to": "2026-12-31"}).json() == []


# ---------- 10. live prin WebSocket + închiderea unei ședințe uitate de coordonator ----------
def test_11_websocket_si_inchidere_coordonator(client, login):
    coord, aa = login(COORD), login(AA)
    token = coord.h["Authorization"].split()[1]
    freeze(2026, 12, 21, 9, 0)
    db_item = find(my_day(aa, "2026-12-21"), "D.B.", 9)
    with client.websocket_connect(f"/ws/live?token={token}") as ws:
        aa.post(f"/children/{db_item['child_id']}/arrived")
        assert ws.receive_json() == {"type": "live_changed"}
        sid = aa.post("/sessions/start", {"appointment_id": db_item["id"]}).json()["id"]
        assert ws.receive_json() == {"type": "live_changed"}
    freeze(2026, 12, 21, 18, 0)
    r = coord.post(f"/sessions/{sid}/close", {"reason": "Terapeutul a uitat să oprească", "end_real": "2026-12-21T10:00:00"})
    assert r.status_code == 200 and r.json()["status"] == "INCHISA"
    assert find(my_day(aa, "2026-12-21"), "D.B.", 9)["session"]["real_minutes"] == 60
    with pytest.raises(Exception):
        with client.websocket_connect("/ws/live?token=gresit") as ws:
            ws.receive_json()


def test_12_plecare_mai_devreme_si_mutare(login):
    coord = login(COORD)
    freeze(2026, 12, 22, 8, 0)
    kids = {c["full_name"]: c["id"] for c in coord.get("/children").json()}
    # M.N. marți 22: Ș. 11:00–12:30 → pleacă la 12:00
    r = coord.post("/appointments/early-leave", {"child_id": kids["M.N."], "leave_at": "2026-12-22T12:00:00",
                                                 "reason": "Părintele vine mai devreme"}).json()
    assert len(r["shortened"]) == 1
    item = next(i for i in coord.get("/schedule", params={"day": "2026-12-22"}).json()["items"]
                if i["child_name"] == "M.N." and i["therapist_name"] == "Ș." and i["planned_minutes"] == 60)
    assert item["rescheduled"] and item["original_end_planned"] != item["end_planned"]
    # o mutare peste un interval blocat e refuzată (L. marți după 14:30 e blocat)
    ths = {t["full_name"]: t["id"] for t in coord.get("/therapists").json()}
    nd = next(i for i in coord.get("/schedule", params={"day": "2026-12-22"}).json()["items"]
              if i["child_name"] == "N.D." and i["therapist_name"] == "Ș.")
    r = coord.patch(f"/appointments/{nd['id']}", {"therapist_id": ths["L."], "start_planned": "2026-12-22T16:00:00",
                                                  "reason": "Test blocaj"})
    assert r.status_code == 409 and any("blocat" in p for p in r.json()["detail"]["problems"])


# ---------- 11. demo în weekend: orarul de vineri pus duminică ----------
def test_13_zi_demo_in_weekend(login):
    coord, aa = login(COORD), login(AA)
    freeze(2026, 12, 19, 18, 0)  # sâmbătă
    r = upload(coord, mode="zi", target_date="2026-12-20", source_weekday=4, dry_run=False).json()
    assert r["appointments_created"] == 7 and r["impossible"] == []
    assert any("după programul de vineri" in w for w in r["warnings"])
    assert coord.get("/day-overrides").json()[0]["as_weekday"] == 4

    freeze(2026, 12, 20, 14, 20)  # duminică
    a_s = find(my_day(aa, "2026-12-20"), "A.S.", 14)
    aa.post(f"/children/{a_s['child_id']}/arrived")
    assert aa.post("/sessions/start", {"appointment_id": a_s["id"]}).status_code == 200
    states = {t["name"]: t["state"] for t in coord.get("/live").json()["therapists"]}
    assert states == {"A.A.": "IN_SEDINTA", "L.": "PROGRAMAT_NEINCEPUT", "Ș.": "LIBER"}
    # o programare nouă duminică respectă programul de vineri al lui Ș. (08:00–17:00)
    kids = {c["full_name"]: c["id"] for c in coord.get("/children").json()}
    ths = {t["full_name"]: t["id"] for t in coord.get("/therapists").json()}
    body = {"child_ids": [kids["M.N."]], "therapist_id": ths["Ș."]}
    assert coord.post("/appointments", {**body, "start_planned": "2026-12-20T16:30:00",
                                        "end_planned": "2026-12-20T17:30:00"}).status_code == 409
    assert coord.post("/appointments", {**body, "start_planned": "2026-12-20T15:00:00",
                                        "end_planned": "2026-12-20T16:00:00"}).status_code == 201
