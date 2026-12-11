"""Records, certificates, accounts, date sheets, yearly fees and year-end promotion."""
import sqlite3
import tempfile
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.seed import demo_logins

client = TestClient(app)
L = {d["role"]: d for d in demo_logins()}


def H(role):
    r = client.post("/api/auth/login", json={"username": L[role]["username"], "password": L[role]["password"]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def ok(r):
    assert r.status_code < 300, f"{r.request.method} {r.request.url} → {r.status_code}: {r.text[:300]}"
    return r.json()


def test_student_records_and_export():
    p, a, t = H("principal"), H("accountant"), H("teacher")
    d = ok(client.get("/api/students?detail=true&limit=5", headers=p))
    assert d["items"] and "mother_name" in d["items"][0] and "admission_date" in d["items"][0]
    # teachers never receive the full record, even if they ask
    td = ok(client.get("/api/students?detail=true&limit=5", headers=t))
    assert "mother_name" not in td["items"][0] and td["items"][0]["due"] is None
    r = client.get("/api/students-export", headers=a)
    assert r.status_code == 200 and "Admission no.,Name,Father" in r.text and r.text.count("\n") > 50
    assert client.get("/api/students-export", headers=t).status_code == 403


def test_admission_with_full_details_and_transport():
    p = H("principal")
    sec = ok(client.get("/api/structure", headers=p))["classes"][4]["sections"][0]["id"]
    r = ok(client.post("/api/students", headers=p, json={
        "name": "Zara Test", "father_name": "Kamal Test", "mother_name": "Hina Test", "gender": "Female", "section_id": sec,
        "religion": "Islam", "place_of_birth": "Karachi", "emergency_name": "Uncle", "emergency_phone": "0300-1",
        "transport_fee": 3000, "transport_route": "Route 9", "tuition_override": 4000, "photo": "data:image/png;base64,AAAA",
        "guardian": {"name": "Kamal Test", "phone": "0311-9998887"}}))
    s = ok(client.get(f"/api/students/{r['id']}", headers=p))
    assert s["mother_name"] == "Hina Test" and s["transport_fee"] == 3000 and s["tuition_override"] == 4000 and s["admission_class"]
    nxt = (date.today().replace(day=28) + timedelta(days=40)).strftime("%Y-%m")
    ok(client.post("/api/fees/generate", headers=p, json={"period": nxt, "class_ids": [], "commit": True}))
    inv = [i for i in ok(client.get(f"/api/fees/student/{r['id']}", headers=p))["invoices"] if i["period"] == nxt][0]
    labels = {ln["label"]: ln["amount"] for ln in inv["lines"]}
    assert labels["Tuition fee"] == 4000 and labels["Transport · Route 9"] == 3000
    # accountant can't sneak a custom fee in
    a = H("accountant")
    r2 = ok(client.post("/api/students", headers=a, json={"name": "Acc Test", "section_id": sec, "tuition_override": 1,
                                                          "guardian": {"name": "X", "phone": "0312-1112223"}}))
    assert ok(client.get(f"/api/students/{r2['id']}", headers=p))["tuition_override"] is None
    assert client.patch(f"/api/students/{r2['id']}", headers=a, json={"tuition_override": 5}).status_code == 403


def test_heads_income_and_cashbook_add_up():
    p, a = H("principal"), H("accountant")
    heads = ok(client.get("/api/account-heads?kind=income", headers=a))
    assert any(h["name"] == "Canteen" for h in heads)
    ok(client.post("/api/account-heads", headers=a, json={"name": "Mobile package", "kind": "expense"}))
    assert client.post("/api/account-heads", headers=a, json={"name": "Mobile package", "kind": "expense"}).status_code == 409
    month = date.today().strftime("%Y-%m")
    before = ok(client.get(f"/api/finance/cashbook?month={month}", headers=a))
    ok(client.post("/api/other-income", headers=a, json={"on": date.today().isoformat(), "head": "Canteen", "amount": 5000, "method": "Cash"}))
    ok(client.post("/api/expenses", headers=a, json={"on": date.today().isoformat(), "category": "Mobile package", "amount": 1200, "method": "Cash"}))
    after = ok(client.get(f"/api/finance/cashbook?month={month}", headers=a))
    assert after["closing"]["cash"] - before["closing"]["cash"] == 5000 - 1200
    # every day's closing = previous closing + that day's movements
    cash = after["opening"]["cash"]
    for r in after["rows"]:
        cash += r["fees_cash"] + r["income_cash"] - r["expense_cash"] - r["deposited"]
        assert r["closing_cash"] == cash
    # banking cash moves it, it doesn't create or destroy money
    ok(client.post("/api/finance/transfer", headers=a, json={"on": date.today().isoformat(), "kind": "deposit", "amount": 1000}))
    moved = ok(client.get(f"/api/finance/cashbook?month={month}", headers=a))
    assert moved["closing"]["cash"] == after["closing"]["cash"] - 1000 and moved["closing"]["bank"] == after["closing"]["bank"] + 1000
    assert client.put("/api/finance/opening", headers=a, json={"opening_cash": 1, "opening_bank": 1, "opening_date": "2026-04-01"}).status_code == 403
    ov = ok(client.get("/api/finance/overview", headers=p))
    assert ov["year"]["other_income"] >= 5000


def test_yearly_fee_record():
    a = H("accountant")
    sec = ok(client.get("/api/structure", headers=a))["classes"][2]["sections"][0]["id"]
    d = ok(client.get(f"/api/fees/yearly?section_id={sec}", headers=a))
    assert len(d["months"]) == 12 and d["students"]
    s = d["students"][0]
    assert s["billed"] - s["paid"] == s["due"]
    assert client.get(f"/api/fees/yearly?section_id={sec}", headers=H("teacher")).status_code == 403


def test_datesheet_roles():
    p, st, t = H("principal"), H("student"), H("teacher")
    sheets = ok(client.get("/api/datesheet", headers=st))
    assert sheets and all(len(x["classes"]) == 1 for x in sheets)
    exam = ok(client.get("/api/exams", headers=p))[-1]
    full = ok(client.get(f"/api/datesheet?exam_id={exam['id']}", headers=t))[0]
    c = full["classes"][0]
    ok(client.put(f"/api/exams/{exam['id']}/datesheet", headers=p, json={"class_ids": [c["class_id"]],
        "papers": [{"subject_id": c["papers"][0]["subject_id"], "on": "2027-03-10"}]}))
    assert client.put(f"/api/exams/{exam['id']}/datesheet", headers=t, json={"class_ids": [], "papers": []}).status_code == 403


def test_certificates():
    p = H("principal")
    sec = ok(client.get("/api/structure", headers=p))["classes"][6]["sections"][0]["id"]
    kids = ok(client.get(f"/api/students?section_id={sec}&sort=due", headers=p))["items"]
    owing = next(k for k in kids if k["due"])
    ok_kid = next(k for k in kids if k["id"] != owing["id"])
    c = ok(client.post("/api/certificates", headers=p, json={"student_id": ok_kid["id"], "kind": "character"}))
    assert c["number"].startswith("CC-")
    assert ok(client.get(f"/api/certificates/{c['id']}", headers=p))["s"]["name"] == ok_kid["name"]
    r = client.post("/api/certificates", headers=p, json={"student_id": owing["id"], "kind": "leaving", "reason": "Moving"})
    assert r.status_code == 409 and r.json()["detail"]["due"] > 0
    c2 = ok(client.post("/api/certificates", headers=p, json={"student_id": owing["id"], "kind": "leaving", "reason": "Moving",
                                                             "ignore_dues": True}))
    assert c2["number"].startswith("SLC-")
    assert ok(client.get(f"/api/students/{owing['id']}", headers=p))["status"] == "withdrawn"
    assert client.post("/api/certificates", headers=p, json={"student_id": owing["id"], "kind": "bonafide"}).status_code == 409
    assert len(ok(client.get("/api/certificates", headers=p))) >= 2
    assert client.get("/api/certificates", headers=H("accountant")).status_code == 403


def test_old_database_upgrades_in_place():
    from app.db import init_db, make_engine
    path = Path(tempfile.mkdtemp()) / "old.db"
    eng = make_engine(path)
    init_db(eng)
    con = sqlite3.connect(path)
    con.execute("ALTER TABLE students DROP COLUMN transport_fee")
    con.execute("DROP TABLE certificates")
    con.commit()
    con.close()
    init_db(eng)   # must add the column and table back without losing anything
    con = sqlite3.connect(path)
    cols = {r[1] for r in con.execute("PRAGMA table_info(students)")}
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "transport_fee" in cols and "certificates" in tables


def test_year_end_promotion():   # keep last: it changes the current year
    p = H("principal")
    me = ok(client.get("/api/me", headers=p))
    cur = next(y for y in me["years"] if y["current"])
    ys = int(cur["name"][:4]) + 1
    ny = ok(client.post("/api/years", headers=p, json={"name": f"{ys}-{str(ys + 1)[2:]}", "start_date": f"{ys}-04-01",
                                                      "end_date": f"{ys + 1}-03-31"}))["id"]
    pv = ok(client.get(f"/api/promotion/preview?to_year_id={ny}", headers=p))
    last = pv["sections"][-1]
    assert pv["sections"][0]["target_section_id"] and last["target_section_id"] is None   # top class graduates
    first = pv["sections"][0]
    rep = first["students"][0]["id"]
    total = sum(len(s["students"]) for s in pv["sections"])
    body = {"to_year_id": ny, "make_current": True,
            "sections": [{"section_id": s["section_id"], "target_section_id": s["target_section_id"],
                          "repeat_ids": [rep] if s is first else [], "leave_ids": []} for s in pv["sections"]]}
    r = ok(client.post("/api/promotion/run", headers=p, json=body))
    assert r["repeated"] == 1 and r["promoted"] + r["repeated"] + r["graduated"] == total
    me2 = ok(client.get("/api/me", headers=p))
    assert me2["year"]["id"] == ny
    prof = ok(client.get(f"/api/students/{rep}", headers=p))
    assert prof["section"]["label"] == first["section"] and len(prof["history"]) == 2
    assert client.get(f"/api/promotion/preview?to_year_id={ny}", headers=p).status_code == 422   # can't promote into current year


def test_csv_export_neutralises_formulas():
    from app.routers.students import _csv_safe
    assert _csv_safe('=HYPERLINK("http://evil")') == '\'=HYPERLINK("http://evil")'
    assert _csv_safe("+92 300 1234567") == "'+92 300 1234567"
    assert _csv_safe("Ali Hassan") == "Ali Hassan" and _csv_safe(5000) == 5000 and _csv_safe(None) == ""


def test_vercel_never_uses_a_guessable_secret(monkeypatch):
    import app.config as cfg
    monkeypatch.setattr(cfg, "ON_VERCEL", True)
    monkeypatch.delenv("ALSHAMS_SECRET", raising=False)
    a, b = cfg._load_secret(), cfg._load_secret()
    assert a != b and "alshams-preview" not in a and len(a) == 64
