"""End-to-end API tests against a freshly seeded demo school (isolated temp database)."""
import os
import tempfile
from datetime import date, timedelta

os.environ["ALSHAMS_DATA"] = tempfile.mkdtemp()
os.environ["ALSHAMS_DEMO"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.seed import demo_logins  # noqa: E402

client = TestClient(app)
LOGINS = {d["role"]: d for d in demo_logins()}


def login(role):
    d = LOGINS[role]
    r = client.post("/api/auth/login", json={"username": d["username"], "password": d["password"]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def H():
    return {role: login(role) for role in LOGINS}


def ok(r):
    assert r.status_code < 300, f"{r.request.method} {r.request.url} → {r.status_code}: {r.text[:400]}"
    return r.json()


def test_status_and_spa():
    s = ok(client.get("/api/status"))
    assert s["demo"] and not s["setup_needed"] and len(s["demo_logins"]) == 4
    assert "<div id=\"app\"" in client.get("/").text
    assert client.get("/students/12").status_code == 200   # SPA fallback
    assert client.get("/api/nope").status_code == 404


def test_bad_login_and_no_token():
    assert client.post("/api/auth/login", json={"username": "x", "password": "y"}).status_code == 401
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer 1.0.9999999999.bad"}).status_code == 401


def test_every_role_reads_its_pages(H):
    for role, h in H.items():
        me = ok(client.get("/api/me", headers=h))
        assert me["user"]["role"] == role
        ok(client.get("/api/dashboard", headers=h))
        ok(client.get("/api/announcements", headers=h))
        ok(client.get("/api/events", headers=h))
        ok(client.get("/api/timetable" + ("" if role in ("teacher", "student") else f"?section_id={ok(client.get('/api/structure', headers=h))['classes'][0]['sections'][0]['id']}"), headers=h)) if role != "accountant" else None
        ok(client.get("/api/exams", headers=h))
        ok(client.get("/api/leave", headers=h))
        ok(client.get("/api/ask?q=attendance", headers=h))


def test_principal_full_tour(H):
    h = H["principal"]
    st = ok(client.get("/api/structure", headers=h))
    sec = st["classes"][5]["sections"][0]["id"]
    today = date.today().isoformat()
    month = date.today().strftime("%Y-%m")
    students = ok(client.get(f"/api/students?section_id={sec}", headers=h))["items"]
    sid = students[0]["id"]
    for url in [f"/api/students/{sid}", f"/api/students/{sid}/timeline", f"/api/students/{sid}/progress",
                f"/api/fees/student/{sid}", f"/api/attendance/student/{sid}", f"/api/attendance/overview?on={today}",
                f"/api/attendance/monthly?month={month}&section_id={sec}", "/api/attendance/trend",
                f"/api/fees/summary?month={month}", "/api/fees/defaulters", f"/api/fees/daybook?on={today}",
                f"/api/invoices?period={month}", "/api/fee-heads", "/api/finance/overview", f"/api/expenses?month={month}",
                f"/api/payroll?period={month}", "/api/staff", "/api/admissions", "/api/alerts", "/api/settings",
                "/api/users", "/api/audit", "/api/search?q=ali", "/api/staff-attendance?on=" + today,
                f"/api/homework?section_id={sec}", f"/api/students/{sid}/documents"]:
        ok(client.get(url, headers=h))
    staff = ok(client.get("/api/staff", headers=h))
    ok(client.get(f"/api/staff/{staff[0]['id']}", headers=h))
    exams = ok(client.get("/api/exams", headers=h))
    e = exams[0]["id"]
    ok(client.get(f"/api/exams/{e}", headers=h))
    res = ok(client.get(f"/api/exams/{e}/results?section_id={sec}", headers=h))
    assert res["students"] and res["students"][0]["rank"] is not None
    ok(client.get(f"/api/exams/{e}/overview", headers=h))
    ok(client.get(f"/api/report-card/{e}/{sid}", headers=h))
    for q in ["students with fees above 20k", "absent today", "lowest attendance this month", "collection this month",
              "expenses last month", "students at risk", "toppers", "birthdays this week", "how many students", "ali"]:
        a = ok(client.get(f"/api/ask?q={q}", headers=h))
        assert a["answer"]
    r = client.get("/api/backup", headers=h)
    assert r.status_code == 200 and r.content[:15] == b"SQLite format 3"


def test_admission_to_payment_flow(H):
    h = H["principal"]
    st = ok(client.get("/api/structure", headers=h))
    sec = st["classes"][3]["sections"][0]["id"]
    res = ok(client.post("/api/students", headers=h, json={
        "name": "Test Child", "father_name": "Test Father", "gender": "Male", "section_id": sec,
        "guardian": {"name": "Test Father", "phone": "0300-0000001"}, "admission_fee": 15000}))
    assert res["password"] and res["admission_no"]
    sid = res["id"]
    acct = ok(client.get(f"/api/fees/student/{sid}", headers=h))
    assert acct["balance"] == 15000
    rc = ok(client.post("/api/fees/collect", headers=h, json={"student_id": sid, "amount": 10000, "method": "Cash"}))
    assert rc["total"] == 10000 and rc["balance_after"] == 5000
    assert client.post("/api/fees/collect", headers=h, json={"student_id": sid, "amount": 999999}).status_code == 409
    ok(client.post(f"/api/receipts/{rc['receipt_no']}/void", headers=h, json={"reason": "Entered twice"}))
    assert ok(client.get(f"/api/fees/student/{sid}", headers=h))["balance"] == 15000
    # monthly generation is idempotent
    nxt = (date.today().replace(day=28) + timedelta(days=5)).strftime("%Y-%m")
    prev = ok(client.post("/api/fees/generate", headers=h, json={"period": nxt}))
    assert prev["to_create"] > 0
    ok(client.post("/api/fees/generate", headers=h, json={"period": nxt, "commit": True}))
    again = ok(client.post("/api/fees/generate", headers=h, json={"period": nxt}))
    assert again["to_create"] == 0
    # student login works
    r = client.post("/api/auth/login", json={"username": res["admission_no"], "password": res["password"]})
    assert r.status_code == 200
    ok(client.post(f"/api/students/{sid}/withdraw", headers=h, json={"on": date.today().isoformat(), "reason": "Moved city"}))
    assert client.post("/api/auth/login", json={"username": res["admission_no"], "password": res["password"]}).status_code == 403


def test_teacher_scope_and_attendance(H):
    h = H["teacher"]
    me = ok(client.get("/api/me", headers=h))
    home = [s for s in me["sections"] if s["homeroom"]][0]["id"]
    sheet = ok(client.get(f"/api/attendance/sheet?section_id={home}&on={date.today()}", headers=h))
    marks = [{"student_id": s["id"], "status": "P"} for s in sheet["students"]]
    marks[0]["status"] = "A"
    ok(client.post("/api/attendance/sheet", headers=h, json={"section_id": home, "on": date.today().isoformat(), "marks": marks}))
    # cannot see fees, settings, or other sections
    assert client.get("/api/fees/defaulters", headers=h).status_code == 403
    assert client.get("/api/settings", headers=h).status_code == 403
    allsec = ok(client.get("/api/structure", headers=H["principal"]))
    other = [s["id"] for c in allsec["classes"] for s in c["sections"] if s["id"] not in {x["id"] for x in me["sections"]}][0]
    assert client.get(f"/api/attendance/sheet?section_id={other}&on={date.today()}", headers=h).status_code == 403
    stu = ok(client.get("/api/students", headers=h))
    assert stu["items"] and all(i["due"] is None for i in stu["items"])
    # homework + marks
    subj = me["subjects"][0]
    ok(client.post("/api/homework", headers=h, json={"section_ids": [subj["section_id"]], "subject_id": subj["subject_id"],
                                                     "title": "Test homework", "due_on": (date.today() + timedelta(days=1)).isoformat()}))
    exams = ok(client.get("/api/exams", headers=h))
    mid = [e for e in exams if not e["published"]][0]["id"]
    ms = ok(client.get(f"/api/exams/{mid}/marksheet?section_id={subj['section_id']}&subject_id={subj['subject_id']}", headers=h))
    assert ms["can_edit"]
    bad = [{"student_id": ms["students"][0]["id"], "obtained": ms["max_marks"] + 5}]
    assert client.post(f"/api/exams/{mid}/marksheet", headers=h, json={"section_id": subj["section_id"], "subject_id": subj["subject_id"], "marks": bad}).status_code == 422


def test_student_portal_isolation(H):
    h = H["student"]
    me = ok(client.get("/api/me", headers=h))
    sid = me["student"]["id"]
    ok(client.get(f"/api/students/{sid}", headers=h))
    ok(client.get(f"/api/fees/student/{sid}", headers=h))
    ok(client.get(f"/api/students/{sid}/progress", headers=h))
    ok(client.get("/api/homework", headers=h))
    ok(client.get("/api/timetable/today", headers=h))
    assert client.get(f"/api/students/{sid + 1}", headers=h).status_code == 403
    assert client.get(f"/api/fees/student/{sid + 1}", headers=h).status_code == 403
    assert client.get("/api/students", headers=h).status_code == 403
    assert client.get("/api/alerts", headers=h).status_code == 403
    exams = ok(client.get("/api/exams", headers=h))
    assert all(e["published"] for e in exams)
    unpublished = [e for e in ok(client.get("/api/exams", headers=H["principal"])) if not e["published"]][0]["id"]
    assert client.get(f"/api/report-card/{unpublished}/{sid}", headers=h).status_code == 403
    for q in ["next exam", "homework", "my attendance", "fees due", "results"]:
        assert ok(client.get(f"/api/ask?q={q}", headers=h))["answer"]
    ok(client.post("/api/leave", headers=h, json={"from_date": (date.today() + timedelta(days=3)).isoformat(),
                                                  "to_date": (date.today() + timedelta(days=3)).isoformat(), "reason": "Doctor visit"}))


def test_timetable_clash_detected(H):
    h = H["principal"]
    st = ok(client.get("/api/structure", headers=h))
    secs = [s["id"] for c in st["classes"] for s in c["sections"]]
    a = ok(client.get(f"/api/timetable?section_id={secs[0]}", headers=h))["slots"][0]
    clash = client.put("/api/timetable/slot", headers=h, json={"section_id": secs[1], "day": a["day"], "period": a["period"],
                                                               "subject_id": a["subject_id"], "staff_id": a["staff_id"]})
    assert clash.status_code == 409
    gen = ok(client.post("/api/timetable/generate", headers=h, json={"section_ids": secs[:3], "seed": 1}))
    assert gen["placed"] > 0


def test_password_change_signs_out_old_tokens():
    old = login("accountant")
    d = LOGINS["accountant"]
    new = ok(client.post("/api/me/password", headers=old, json={"current": d["password"], "new": "newpass123"}))
    assert client.get("/api/me", headers=old).status_code == 401
    nh = {"Authorization": f"Bearer {new['token']}"}
    ok(client.post("/api/me/password", headers=nh, json={"current": "newpass123", "new": d["password"]}))
