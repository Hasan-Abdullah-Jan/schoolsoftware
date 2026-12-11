"""Deleting records entered by mistake, custom admission numbers and enquiry deletion."""
from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import models as m
from app.db import SessionLocal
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


def _section(p):
    return ok(client.get("/api/structure", headers=p))["classes"][2]["sections"][0]["id"]


def _count(model, *where):
    db = SessionLocal()
    try:
        return db.scalar(select(func.count()).select_from(model).where(*where))
    finally:
        db.close()


def test_delete_student_entered_by_mistake_removes_everything_of_theirs():
    p = H("principal")
    sec = _section(p)
    r = ok(client.post("/api/students", headers=p, json={
        "name": "Mistake  Entry", "father_name": "Wrong Dad", "gender": "Male", "section_id": sec, "admission_fee": 2500,
        "guardian": {"name": "Wrong Dad", "phone": "0399-0000001"}}))
    sid = r["id"]
    ok(client.post("/api/attendance/sheet", headers=p, json={"section_id": sec, "on": date.today().isoformat(),
                                                             "marks": [{"student_id": sid, "status": "A"}]}))
    ok(client.post(f"/api/students/{sid}/notes", headers=p, json={"kind": "note", "text": "test"}))
    ok(client.post(f"/api/students/{sid}/documents", headers=p, data={"title": "B-form"},
                   files={"file": ("b.pdf", b"%PDF-1 test", "application/pdf")}))
    # the family login works before the delete
    assert client.post("/api/auth/login", json={"username": r["username"], "password": r["password"]}).status_code == 200

    chk = ok(client.get(f"/api/students/{sid}/delete-check", headers=p))
    assert chk["can_delete"] and chk["removes"]["login"] == 1 and chk["removes"]["attendance days"] == 1
    assert chk["removes"]["unpaid fee vouchers"] >= 1 and chk["removes"]["documents"] == 1

    # only the principal, and only with the exact name
    for role in ("accountant", "teacher"):
        assert client.post(f"/api/students/{sid}/delete", headers=H(role), json={"confirm_name": "Mistake Entry"}).status_code == 403
    assert client.post(f"/api/students/{sid}/delete", headers=p, json={"confirm_name": "Mistake"}).status_code == 422
    ok(client.post(f"/api/students/{sid}/delete", headers=p, json={"confirm_name": "  mistake entry "}))

    assert client.get(f"/api/students/{sid}", headers=p).status_code == 404
    for model, col in ((m.Attendance, m.Attendance.student_id), (m.Invoice, m.Invoice.student_id),
                       (m.StudentNote, m.StudentNote.student_id), (m.User, m.User.student_id), (m.Enrollment, m.Enrollment.student_id)):
        assert _count(model, col == sid) == 0, model.__tablename__
    assert _count(m.Document, m.Document.owner_type == "student", m.Document.owner_id == sid) == 0
    assert _count(m.Guardian, m.Guardian.phone == "0399-0000001") == 0      # guardian had no other children
    assert client.post("/api/auth/login", json={"username": r["username"], "password": r["password"]}).status_code == 401
    audit = ok(client.get("/api/audit", headers=p, params={"entity": "student"}))["items"]
    assert any("Deleted student Mistake" in a["summary"] for a in audit)


def test_student_with_payments_marks_or_certificates_must_be_kept():
    p = H("principal")
    db = SessionLocal()
    try:
        sid = db.scalar(select(m.Payment.student_id).limit(1))
        name = db.get(m.Student, sid).name
    finally:
        db.close()
    chk = ok(client.get(f"/api/students/{sid}/delete-check", headers=p))
    assert not chk["can_delete"] and any("payment" in b for b in chk["blockers"])
    r = client.post(f"/api/students/{sid}/delete", headers=p, json={"confirm_name": name})
    assert r.status_code == 409 and "Withdraw" in r.json()["detail"]
    assert client.get(f"/api/students/{sid}", headers=p).status_code == 200


def test_guardian_with_siblings_is_kept():
    p = H("principal")
    sec = _section(p)
    g = {"name": "Shared Parent", "phone": "0399-0000002"}
    a = ok(client.post("/api/students", headers=p, json={"name": "Sibling One", "section_id": sec, "guardian": g}))
    b = ok(client.post("/api/students", headers=p, json={"name": "Sibling Two", "section_id": sec, "guardian": g}))
    ok(client.post(f"/api/students/{a['id']}/delete", headers=p, json={"confirm_name": "Sibling One"}))
    assert _count(m.Guardian, m.Guardian.phone == "0399-0000002") == 1
    assert ok(client.get(f"/api/students/{b['id']}", headers=p))["guardian"]["phone"] == "0399-0000002"


def test_delete_staff_entered_by_mistake_and_payslip_rule():
    p = H("principal")
    r = ok(client.post("/api/staff", headers=p, json={"name": "Wrong Teacher", "email": "wrong.teacher@test.pk",
                                                      "login_role": "teacher", "salary": 30000}))
    sid = r["id"]
    chk = ok(client.get(f"/api/staff/{sid}/delete-check", headers=p))
    assert chk["can_delete"] and chk["removes"]["login"] == 1
    assert client.post(f"/api/staff/{sid}/delete", headers=H("accountant"), json={"confirm_name": "Wrong Teacher"}).status_code == 403
    ok(client.post(f"/api/staff/{sid}/delete", headers=p, json={"confirm_name": "Wrong Teacher"}))
    assert _count(m.Staff, m.Staff.id == sid) == 0 and _count(m.User, m.User.staff_id == sid) == 0
    # someone with payslips stays
    db = SessionLocal()
    try:
        paid = db.scalar(select(m.Payslip.staff_id).limit(1))
        pname = db.get(m.Staff, paid).name
    finally:
        db.close()
    assert not ok(client.get(f"/api/staff/{paid}/delete-check", headers=p))["can_delete"]
    assert client.post(f"/api/staff/{paid}/delete", headers=p, json={"confirm_name": pname}).status_code == 409


def test_custom_and_changed_admission_numbers():
    p, a = H("principal"), H("accountant")
    sec = _section(p)
    r = ok(client.post("/api/students", headers=p, json={"admission_no": "OLD-0042", "name": "Old Register", "section_id": sec,
                                                         "guardian": {"name": "Old Dad", "phone": "0399-0000003"}}))
    assert r["admission_no"] == "OLD-0042" and r["username"] == "OLD-0042"
    clash = client.post("/api/students", headers=p, json={"admission_no": "old-0042", "name": "Clash", "section_id": sec})
    assert clash.status_code == 409
    # only the principal may renumber; the login name follows
    assert client.patch(f"/api/students/{r['id']}", headers=a, json={"admission_no": "OLD-0043"}).status_code == 403
    ok(client.patch(f"/api/students/{r['id']}", headers=p, json={"admission_no": "OLD-0043"}))
    assert client.post("/api/auth/login", json={"username": "OLD-0043", "password": r["password"]}).status_code == 200
    taken = ok(client.get("/api/students", headers=p, params={"limit": 1}))["items"][0]["admission_no"]
    if taken != "OLD-0043":
        assert client.patch(f"/api/students/{r['id']}", headers=p, json={"admission_no": taken}).status_code == 409
    # a hand-typed number in the automatic series never causes a duplicate later
    year = date.today().year
    ok(client.post("/api/students", headers=p, json={"admission_no": f"{year}-9", "name": "Odd Number", "section_id": sec}))
    nxt = ok(client.post("/api/students", headers=p, json={"name": "Next Auto", "section_id": sec}))["admission_no"]
    assert _count(m.Student, m.Student.admission_no == nxt) == 1


def test_delete_enquiry():
    p = H("principal")
    r = ok(client.post("/api/admissions", headers=p, json={"name": "Enquiry Mistake", "phone": "0399-0000004"}))
    assert client.delete(f"/api/admissions/{r['id']}", headers=H("teacher")).status_code == 403
    ok(client.delete(f"/api/admissions/{r['id']}", headers=p))
    assert _count(m.Application, m.Application.id == r["id"]) == 0
