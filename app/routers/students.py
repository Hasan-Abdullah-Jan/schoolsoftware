"""Student lifecycle: admission → enrollment → profile → withdrawal / re-admission."""
import csv
import io
import re
import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import and_, case, func, or_, select

from app import models as m
from app import blobstore
from app.config import MAX_UPLOAD_MB
from app.deps import Ctx, get_ctx, office_ctx, staff_ctx, local_accounts_only
from app.security import hash_password, temp_password
from app.util import get_or_404, grade_for, next_number, pct, school

router = APIRouter(prefix="/api", tags=["students"])


def balance_subq():
    return (select(m.Invoice.student_id.label("sid"),
                   func.sum(m.Invoice.total - m.Invoice.paid).label("due"))
            .where(m.Invoice.cancelled.is_(False), m.Invoice.total > m.Invoice.paid)
            .group_by(m.Invoice.student_id).subquery())


def latest_enrollment_subq():
    return (select(m.Enrollment.student_id.label("sid"), func.max(m.Enrollment.year_id).label("yid"))
            .group_by(m.Enrollment.student_id).subquery())


@router.get("/students")
def list_students(ctx: Ctx = Depends(get_ctx), q: str = "", section_id: int | None = None,
                  class_id: int | None = None, status: str = "active", limit: int = 60, offset: int = 0,
                  sort: str = "name", detail: bool = False):
    if ctx.role == "student":
        raise HTTPException(403, "You don't have access to this.")
    db = ctx.db
    le = latest_enrollment_subq()
    bal = balance_subq()
    show_fees = ctx.role in ("principal", "accountant")
    stmt = (select(m.Student, m.Enrollment, bal.c.due)
            .join(le, le.c.sid == m.Student.id)
            .join(m.Enrollment, and_(m.Enrollment.student_id == m.Student.id, m.Enrollment.year_id == le.c.yid))
            .join(m.Section, m.Section.id == m.Enrollment.section_id)
            .join(m.SchoolClass, m.SchoolClass.id == m.Section.class_id)
            .outerjoin(bal, bal.c.sid == m.Student.id)
            .outerjoin(m.Guardian, m.Guardian.id == m.Student.guardian_id))
    if status != "all":
        stmt = stmt.where(m.Student.status == status)
    if status == "active":
        stmt = stmt.where(le.c.yid == ctx.year.id)
    stmt = ctx.section_query_filter(stmt, m.Enrollment.section_id)
    if section_id:
        stmt = stmt.where(m.Enrollment.section_id == section_id)
    if class_id:
        stmt = stmt.where(m.Section.class_id == class_id)
    if q.strip():
        term = f"%{q.strip()}%"
        stmt = stmt.where(or_(m.Student.name.ilike(term), m.Student.admission_no.ilike(term),
                              m.Student.father_name.ilike(term), m.Guardian.phone.ilike(term),
                              m.Student.phone.ilike(term), m.Student.b_form.ilike(term)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    order = {"name": [m.Student.name],
             "class": [m.SchoolClass.level, m.Section.name, m.Enrollment.roll_no],
             "due": [func.coalesce(bal.c.due, 0).desc(), m.Student.name],
             "recent": [m.Student.id.desc()]}.get(sort, [m.Student.name])
    if sort == "due" and not show_fees:
        order = [m.Student.name]
    rows = db.execute(stmt.order_by(*order).limit(min(limit, 500)).offset(offset)).all()
    items = []
    for st, en, due in rows:
        items.append({"id": st.id, "name": st.name, "father_name": st.father_name, "admission_no": st.admission_no,
                      "gender": st.gender, "status": st.status, "photo": st.photo,
                      "section_id": en.section_id, "section": en.section.label, "roll_no": en.roll_no,
                      "phone": st.guardian.phone if st.guardian else st.phone,
                      "due": int(due or 0) if show_fees else None})
        if detail and show_fees:
            items[-1].update(_record(st))
    return {"total": total, "items": items}


def _record(st: m.Student) -> dict:
    """Full personal & admission record (office roles only)."""
    g = st.guardian
    return {"mother_name": st.mother_name, "dob": st.dob.isoformat() if st.dob else None, "b_form": st.b_form,
            "religion": st.religion, "nationality": st.nationality, "place_of_birth": st.place_of_birth,
            "blood_group": st.blood_group, "address": st.address, "student_phone": st.phone,
            "admission_date": st.admission_date.isoformat() if st.admission_date else None,
            "admission_class": st.admission_class, "previous_school": st.previous_school,
            "previous_class": st.previous_class, "emergency_name": st.emergency_name,
            "emergency_phone": st.emergency_phone, "transport_route": st.transport_route,
            "transport_fee": st.transport_fee, "concession": st.concession,
            "guardian_name": g.name if g else "", "guardian_relation": g.relation if g else "",
            "guardian_cnic": g.cnic if g else "", "guardian_occupation": g.occupation if g else "",
            "guardian_alt_phone": g.alt_phone if g else "", "left_on": st.left_on.isoformat() if st.left_on else None,
            "left_reason": st.left_reason}


def _csv_safe(v):
    """Stop spreadsheet formula injection: Excel runs text starting with = + - @ as a formula."""
    if v is None:
        return ""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


EXPORT_COLS = [("admission_no", "Admission no."), ("name", "Name"), ("father_name", "Father"), ("mother_name", "Mother"),
               ("gender", "Gender"), ("dob", "Date of birth"), ("b_form", "B-Form"), ("section", "Class"),
               ("roll_no", "Roll"), ("status", "Status"), ("phone", "Parent phone"), ("guardian_cnic", "Guardian CNIC"),
               ("guardian_occupation", "Occupation"), ("address", "Address"), ("religion", "Religion"),
               ("nationality", "Nationality"), ("blood_group", "Blood group"), ("admission_date", "Admitted on"),
               ("admission_class", "Admitted in class"), ("previous_school", "Previous school"),
               ("emergency_name", "Emergency contact"), ("emergency_phone", "Emergency phone"),
               ("transport_route", "Transport route"), ("transport_fee", "Transport fee"),
               ("concession", "Concession"), ("due", "Fees due")]


@router.get("/students-export")
def export_students(ctx: Ctx = Depends(office_ctx), section_id: int | None = None, status: str = "active", q: str = ""):
    """Every student's full record as a CSV that opens directly in Excel."""
    from fastapi.responses import Response
    data = list_students(ctx=ctx, q=q, section_id=section_id, class_id=None, status=status, limit=500, offset=0,
                         sort="class", detail=True)
    items = data["items"]
    off = 500
    while off < data["total"]:
        items += list_students(ctx=ctx, q=q, section_id=section_id, class_id=None, status=status, limit=500,
                               offset=off, sort="class", detail=True)["items"]
        off += 500
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([label for _, label in EXPORT_COLS])
    for r in items:
        w.writerow([_csv_safe(r.get(k)) for k, _ in EXPORT_COLS])
    ctx.audit("export", "student", None, f"Exported {len(items)} student records")
    ctx.db.commit()
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="students-{date.today()}.csv"'})


@router.get("/guardians/lookup")
def guardian_lookup(ctx: Ctx = Depends(office_ctx), phone: str = "", cnic: str = ""):
    """Used during admission to detect siblings already in school."""
    db = ctx.db
    conds = []
    if len(re.sub(r"\D", "", phone)) >= 7:
        conds.append(m.Guardian.phone == phone.strip())
    if len(re.sub(r"\D", "", cnic)) >= 13:
        conds.append(m.Guardian.cnic == cnic.strip())
    if not conds:
        return None
    g = db.scalar(select(m.Guardian).where(or_(*conds)))
    if not g:
        return None
    return {"id": g.id, "name": g.name, "relation": g.relation, "phone": g.phone, "cnic": g.cnic,
            "occupation": g.occupation, "address": g.address,
            "children": [{"id": s.id, "name": s.name, "admission_no": s.admission_no, "status": s.status}
                         for s in g.students]}


@router.get("/students/duplicates")
def duplicates(ctx: Ctx = Depends(office_ctx), name: str = "", father_name: str = "", b_form: str = ""):
    db = ctx.db
    conds = []
    if b_form.strip():
        conds.append(m.Student.b_form == b_form.strip())
    if name.strip() and father_name.strip():
        conds.append(and_(func.lower(m.Student.name) == name.strip().lower(),
                          func.lower(m.Student.father_name) == father_name.strip().lower()))
    if not conds:
        return []
    return [{"id": s.id, "name": s.name, "father_name": s.father_name, "admission_no": s.admission_no,
             "status": s.status} for s in db.scalars(select(m.Student).where(or_(*conds)).limit(5))]


class GuardianIn(BaseModel):
    id: int | None = None
    name: str = ""
    relation: str = "Father"
    phone: str = ""
    alt_phone: str = ""
    cnic: str = ""
    occupation: str = ""
    email: str = ""
    address: str = ""


class AdmitIn(BaseModel):
    admission_no: str = Field("", max_length=20)   # blank = next number automatically
    name: str = Field(min_length=2, max_length=120)
    father_name: str = ""
    gender: str = ""
    dob: date | None = None
    b_form: str = ""
    phone: str = ""
    address: str = ""
    blood_group: str = ""
    medical_notes: str = ""
    previous_school: str = ""
    mother_name: str = ""
    religion: str = "Islam"
    nationality: str = "Pakistani"
    place_of_birth: str = ""
    emergency_name: str = ""
    emergency_phone: str = ""
    previous_class: str = ""
    leaving_certificate_no: str = ""
    tuition_override: int | None = Field(None, ge=0)
    transport_fee: int = Field(0, ge=0)
    transport_route: str = ""
    photo: str = ""
    admission_date: date | None = None
    section_id: int
    concession: int = Field(0, ge=0)
    concession_reason: str = ""
    guardian: GuardianIn = GuardianIn()
    create_login: bool = True
    admission_fee: int = Field(0, ge=0)
    application_id: int | None = None


def _next_roll(db, section_id, year_id):
    return (db.scalar(select(func.max(m.Enrollment.roll_no)).where(
        m.Enrollment.section_id == section_id, m.Enrollment.year_id == year_id)) or 0) + 1


def _make_login(db, st: m.Student) -> str:
    pw = temp_password()
    u = db.scalar(select(m.User).where(m.User.student_id == st.id))
    if u:
        u.password_hash = hash_password(pw)
        u.must_change_password = True
        u.is_active = True
        u.token_version = (u.token_version or 0) + 1
    else:
        db.add(m.User(name=st.name, username=st.admission_no, password_hash=hash_password(pw),
                      role="student", student_id=st.id, must_change_password=True))
    return pw


def admit_student(ctx: Ctx, body: AdmitIn) -> dict:
    db = ctx.db
    sec = get_or_404(db, m.Section, body.section_id, "Section")
    ctx.ensure_section(sec.id)
    year = ctx.year
    g = None
    gd = body.guardian
    if gd.id:
        g = get_or_404(db, m.Guardian, gd.id, "Guardian")
    elif gd.phone.strip() or gd.cnic.strip():   # same parent already in school → link as sibling
        conds = [c for c in (m.Guardian.phone == gd.phone.strip() if gd.phone.strip() else None,
                             m.Guardian.cnic == gd.cnic.strip() if gd.cnic.strip() else None) if c is not None]
        g = db.scalar(select(m.Guardian).where(or_(*conds)))
    if g is None and not gd.id and (gd.name.strip() or body.father_name.strip()):
        g = m.Guardian(**gd.model_dump(exclude={"id"}))
        g.name = g.name.strip() or body.father_name.strip()
        db.add(g)
        db.flush()
    adm_no = body.admission_no.strip()
    if adm_no:
        if db.scalar(select(m.Student.id).where(func.lower(m.Student.admission_no) == adm_no.lower())) or \
                db.scalar(select(m.User.id).where(func.lower(m.User.username) == adm_no.lower())):
            raise HTTPException(409, f"Admission number {adm_no} is already used.")
    else:
        adm_no = next_number(db, m.Student, m.Student.admission_no, f"{date.today().year}-", 4)
    st = m.Student(admission_no=adm_no, guardian_id=g.id if g else None,
                   **body.model_dump(exclude={"guardian", "section_id", "create_login", "admission_fee", "admission_no",
                                              "application_id", "admission_date"}),
                   admission_date=body.admission_date or date.today())
    st.name = st.name.strip()
    st.admission_class = sec.school_class.name
    if st.photo and len(st.photo) > 600_000:
        raise HTTPException(413, "Photo is too large. Use an image under 400 KB.")
    db.add(st)
    db.flush()
    db.add(m.Enrollment(student_id=st.id, year_id=year.id, section_id=sec.id, roll_no=_next_roll(db, sec.id, year.id)))
    from app import supa
    password = _make_login(db, st) if body.create_login and not supa.ENABLED else None
    if body.admission_fee:
        num = next_number(db, m.Invoice, m.Invoice.number, "INV-", 6)
        inv = m.Invoice(number=num, student_id=st.id, section_id=sec.id, title="Admission fee",
                        due_date=date.today(), total=body.admission_fee)
        inv.lines.append(m.InvoiceLine(label="Admission fee", amount=body.admission_fee))
        db.add(inv)
    if body.application_id:
        app_ = db.get(m.Application, body.application_id)
        if app_:
            app_.stage, app_.student_id = "enrolled", st.id
    ctx.audit("admit", "student", st.id, f"Admitted {st.name} ({adm_no}) to {sec.label}")
    db.commit()
    return {"id": st.id, "admission_no": adm_no, "username": adm_no if password else None, "password": password}


@router.post("/students")
def create_student(body: AdmitIn, ctx: Ctx = Depends(office_ctx)):
    if ctx.role != "principal":   # fee exceptions are the principal's decision
        body.concession, body.tuition_override = 0, None
    return admit_student(ctx, body)


def _attendance_stats(db, student_id, year):
    rows = dict(db.execute(select(m.Attendance.status, func.count()).where(
        m.Attendance.student_id == student_id, m.Attendance.on >= year.start_date, m.Attendance.on <= year.end_date)
        .group_by(m.Attendance.status)).all())
    total = sum(rows.values())
    present = rows.get("P", 0) + rows.get("L", 0) + rows.get("H", 0) * 0.5
    return {"present": rows.get("P", 0), "absent": rows.get("A", 0), "late": rows.get("L", 0),
            "leave": rows.get("E", 0), "half": rows.get("H", 0), "days": total, "percent": pct(present, total)}


def exam_percentages(db, student_ids: list[int], published_only: bool) -> dict[int, list[dict]]:
    """{student_id: [{exam_id, name, percent, date}]} oldest→newest."""
    q = (select(m.Mark.student_id, m.Exam.id, m.Exam.name, m.Exam.start_date,
                func.sum(m.Mark.obtained), func.sum(m.ExamSubject.max_marks))
         .join(m.Exam, m.Exam.id == m.Mark.exam_id)
         .join(m.Enrollment, and_(m.Enrollment.student_id == m.Mark.student_id, m.Enrollment.year_id == m.Exam.year_id))
         .join(m.Section, m.Section.id == m.Enrollment.section_id)
         .join(m.ExamSubject, and_(m.ExamSubject.exam_id == m.Mark.exam_id, m.ExamSubject.subject_id == m.Mark.subject_id,
                                   m.ExamSubject.class_id == m.Section.class_id))
         .where(m.Mark.student_id.in_(student_ids), or_(m.Mark.obtained.isnot(None), m.Mark.absent.is_(True)))
         .group_by(m.Mark.student_id, m.Exam.id).order_by(m.Exam.start_date, m.Exam.id))
    if published_only:
        q = q.where(m.Exam.published.is_(True))
    out: dict[int, list] = {}
    for sid, eid, name, d, obt, mx in db.execute(q):
        out.setdefault(sid, []).append({"exam_id": eid, "name": name, "date": d.isoformat() if d else None,
                                        "percent": pct(obt or 0, mx)})
    return out


@router.get("/students/{sid}")
def student_profile(sid: int, ctx: Ctx = Depends(get_ctx)):
    db = ctx.db
    ctx.ensure_student(sid)
    st = get_or_404(db, m.Student, sid, "Student")
    year = ctx.year
    cur = next((e for e in st.enrollments if e.year_id == year.id), None)
    last = st.enrollments[-1] if st.enrollments else None
    sch = school(db)
    can_fees = ctx.role in ("principal", "accountant") or (ctx.role == "student")
    can_medical = ctx.role in ("principal", "student") or (cur and cur.section_id in ctx.homeroom_section_ids)
    g = st.guardian
    out = {
        "id": st.id, "name": st.name, "father_name": st.father_name, "admission_no": st.admission_no,
        "gender": st.gender, "dob": st.dob.isoformat() if st.dob else None, "b_form": st.b_form,
        "phone": st.phone, "address": st.address, "photo": st.photo, "blood_group": st.blood_group,
        "previous_school": st.previous_school, "status": st.status,
        "mother_name": st.mother_name, "religion": st.religion, "nationality": st.nationality,
        "place_of_birth": st.place_of_birth, "emergency_name": st.emergency_name, "emergency_phone": st.emergency_phone,
        "admission_class": st.admission_class, "previous_class": st.previous_class,
        "leaving_certificate_no": st.leaving_certificate_no,
        "tuition_override": st.tuition_override if can_fees else None,
        "transport_fee": st.transport_fee if can_fees else None, "transport_route": st.transport_route,
        "admission_date": st.admission_date.isoformat() if st.admission_date else None,
        "left_on": st.left_on.isoformat() if st.left_on else None, "left_reason": st.left_reason,
        "medical_notes": st.medical_notes if can_medical else None,
        "concession": st.concession if can_fees else None, "concession_reason": st.concession_reason if can_fees else None,
        "section": {"id": (cur or last).section_id, "label": (cur or last).section.label,
                    "roll_no": (cur or last).roll_no, "current": cur is not None} if (cur or last) else None,
        "guardian": {"id": g.id, "name": g.name, "relation": g.relation, "phone": g.phone, "alt_phone": g.alt_phone,
                     "cnic": g.cnic, "occupation": g.occupation, "email": g.email, "address": g.address} if g else None,
        "siblings": [{"id": s.id, "name": s.name, "admission_no": s.admission_no, "status": s.status}
                     for s in (g.students if g else []) if s.id != st.id],
        "history": [{"year": e.year.name, "section": e.section.label, "roll_no": e.roll_no, "outcome": e.outcome}
                    for e in st.enrollments],
        "attendance": _attendance_stats(db, st.id, year),
        "has_login": db.scalar(select(func.count()).select_from(m.User).where(m.User.student_id == st.id)) > 0,
    }
    exams = exam_percentages(db, [st.id], published_only=ctx.role == "student").get(st.id, [])
    for e in exams:
        e["grade"] = grade_for(e["percent"], sch.grade_scale)["grade"]
    out["exams"] = exams
    if can_fees:
        invs = db.scalars(select(m.Invoice).where(m.Invoice.student_id == st.id, m.Invoice.cancelled.is_(False))).all()
        today = date.today()
        out["fees"] = {"due": sum(i.balance for i in invs),
                       "overdue": sum(i.balance for i in invs if i.due_date < today),
                       "open_invoices": sum(1 for i in invs if i.balance > 0),
                       "paid_this_year": sum(i.paid for i in invs if i.issue_date >= year.start_date)}
    hw = db.execute(select(m.HomeworkCheck.status, func.count()).where(m.HomeworkCheck.student_id == st.id)
                    .group_by(m.HomeworkCheck.status)).all()
    hwd = dict(hw)
    out["homework"] = {"done": hwd.get("done", 0), "late": hwd.get("late", 0), "missing": hwd.get("missing", 0)}
    if ctx.role != "student":
        notes = db.scalars(select(m.StudentNote).where(m.StudentNote.student_id == st.id)
                           .order_by(m.StudentNote.on.desc(), m.StudentNote.id.desc())).all()
        out["notes"] = [{"id": n.id, "kind": n.kind, "text": n.text, "on": n.on.isoformat(),
                         "by": n.by.name if n.by else ""} for n in notes]
    return out


class StudentPatch(BaseModel):
    admission_no: str | None = Field(None, min_length=1, max_length=20)
    name: str | None = None
    father_name: str | None = None
    gender: str | None = None
    dob: date | None = None
    b_form: str | None = None
    phone: str | None = None
    address: str | None = None
    blood_group: str | None = None
    medical_notes: str | None = None
    previous_school: str | None = None
    photo: str | None = None
    mother_name: str | None = None
    religion: str | None = None
    nationality: str | None = None
    place_of_birth: str | None = None
    emergency_name: str | None = None
    emergency_phone: str | None = None
    previous_class: str | None = None
    leaving_certificate_no: str | None = None
    admission_date: date | None = None
    tuition_override: int | None = Field(None, ge=0)
    transport_fee: int | None = Field(None, ge=0)
    transport_route: str | None = None
    concession: int | None = Field(None, ge=0)
    concession_reason: str | None = None
    guardian: GuardianIn | None = None


@router.patch("/students/{sid}")
def edit_student(sid: int, body: StudentPatch, ctx: Ctx = Depends(office_ctx)):
    db = ctx.db
    ctx.ensure_student(sid)
    st = get_or_404(db, m.Student, sid, "Student")
    data = body.model_dump(exclude_unset=True, exclude={"guardian"})
    if ctx.role != "principal":
        for k in ("concession", "tuition_override"):
            if k in data and data[k] != getattr(st, k):
                raise HTTPException(403, "Only the principal can change a student's fee or concession.")
    if body.photo and len(body.photo) > 600_000:
        raise HTTPException(413, "Photo is too large. Use an image under 400 KB.")
    if "admission_no" in data:
        data["admission_no"] = (data["admission_no"] or "").strip()
        if data["admission_no"] == st.admission_no:
            data.pop("admission_no")
        else:
            if ctx.role != "principal":
                raise HTTPException(403, "Only the principal can change an admission number.")
            if not data["admission_no"] or db.scalar(select(m.Student.id).where(
                    func.lower(m.Student.admission_no) == data["admission_no"].lower(), m.Student.id != st.id)):
                raise HTTPException(409, "That admission number is already used by another student.")
            if db.scalar(select(m.User.id).where(func.lower(m.User.username) == data["admission_no"].lower(),
                                                 or_(m.User.student_id.is_(None), m.User.student_id != st.id))):
                raise HTTPException(409, "That admission number is already someone's login name.")
            for u in db.scalars(select(m.User).where(m.User.student_id == st.id)):
                u.username = data["admission_no"]      # the family keeps signing in with the new number
    changed = [k for k, v in data.items() if getattr(st, k) != v]
    for k, v in data.items():
        setattr(st, k, v)
    if body.guardian:
        gd = body.guardian.model_dump(exclude={"id"}, exclude_unset=True)
        if st.guardian:
            for k, v in gd.items():
                setattr(st.guardian, k, v)
        elif gd.get("name"):
            g = m.Guardian(**gd)
            db.add(g)
            db.flush()
            st.guardian_id = g.id
        changed.append("guardian")
    ctx.audit("update", "student", st.id, f"{st.name}: {', '.join(c for c in changed if c != 'photo') or 'photo'}")
    db.commit()
    return {"ok": True}


class WithdrawIn(BaseModel):
    on: date
    reason: str = Field(min_length=2, max_length=200)
    status: str = "withdrawn"   # withdrawn | graduated


@router.post("/students/{sid}/withdraw")
def withdraw(sid: int, body: WithdrawIn, ctx: Ctx = Depends(office_ctx)):
    ctx.require("principal")
    db = ctx.db
    st = get_or_404(db, m.Student, sid, "Student")
    if st.status != "active":
        raise HTTPException(409, f"{st.name} is not an active student.")
    st.status = body.status if body.status in ("withdrawn", "graduated") else "withdrawn"
    st.left_on, st.left_reason = body.on, body.reason
    en = next((e for e in st.enrollments if e.year_id == ctx.year.id), None)
    if en:
        en.outcome = "left" if st.status == "withdrawn" else "graduated"
    # future monthly vouchers that are completely unpaid no longer apply
    for inv in db.scalars(select(m.Invoice).where(m.Invoice.student_id == st.id, m.Invoice.paid == 0,
                                                  m.Invoice.cancelled.is_(False), m.Invoice.issue_date > body.on)):
        inv.cancelled = True
    u = db.scalar(select(m.User).where(m.User.student_id == st.id))
    if u:
        u.is_active = False
    ctx.audit("withdraw", "student", st.id, f"{st.name}: {body.reason}")
    db.commit()
    return {"ok": True}


class ReadmitIn(BaseModel):
    section_id: int


@router.post("/students/{sid}/readmit")
def readmit(sid: int, body: ReadmitIn, ctx: Ctx = Depends(office_ctx)):
    ctx.require("principal")
    db = ctx.db
    st = get_or_404(db, m.Student, sid, "Student")
    if st.status == "active":
        raise HTTPException(409, f"{st.name} is already active.")
    sec = get_or_404(db, m.Section, body.section_id, "Section")
    en = next((e for e in st.enrollments if e.year_id == ctx.year.id), None)
    if en:
        en.section_id, en.outcome = sec.id, ""
    else:
        db.add(m.Enrollment(student_id=st.id, year_id=ctx.year.id, section_id=sec.id,
                            roll_no=_next_roll(db, sec.id, ctx.year.id)))
    st.status, st.left_on, st.left_reason = "active", None, ""
    u = db.scalar(select(m.User).where(m.User.student_id == st.id))
    if u:
        u.is_active = True
    ctx.audit("readmit", "student", st.id, f"{st.name} re-admitted to {sec.label}")
    db.commit()
    return {"ok": True}


class MoveIn(BaseModel):
    section_id: int


@router.post("/students/{sid}/move")
def move_section(sid: int, body: MoveIn, ctx: Ctx = Depends(office_ctx)):
    """Change section within the current year (e.g. 5-A → 5-B). Past attendance keeps its section."""
    ctx.require("principal")
    db = ctx.db
    st = get_or_404(db, m.Student, sid, "Student")
    sec = get_or_404(db, m.Section, body.section_id, "Section")
    en = next((e for e in st.enrollments if e.year_id == ctx.year.id), None)
    if not en:
        raise HTTPException(409, "Student is not enrolled this year.")
    old = en.section.label
    en.section_id, en.roll_no = sec.id, _next_roll(db, sec.id, ctx.year.id)
    ctx.audit("move", "student", st.id, f"{st.name}: {old} → {sec.label}")
    db.commit()
    return {"ok": True}


class NoteIn(BaseModel):
    kind: str = "note"
    text: str = Field(min_length=2, max_length=2000)
    on: date | None = None


@router.post("/students/{sid}/notes")
def add_note(sid: int, body: NoteIn, ctx: Ctx = Depends(staff_ctx)):
    ctx.ensure_student(sid)
    if body.kind not in ("achievement", "concern", "discipline", "note"):
        raise HTTPException(422, "Unknown note type.")
    n = m.StudentNote(student_id=sid, kind=body.kind, text=body.text.strip(), on=body.on or date.today(),
                      by_id=ctx.user.id)
    ctx.db.add(n)
    ctx.audit("note", "student", sid, f"{body.kind}: {body.text[:80]}")
    ctx.db.commit()
    return {"id": n.id}


@router.delete("/notes/{nid}")
def delete_note(nid: int, ctx: Ctx = Depends(staff_ctx)):
    n = get_or_404(ctx.db, m.StudentNote, nid, "Note")
    if n.by_id != ctx.user.id and ctx.role != "principal":
        raise HTTPException(403, "You can only remove your own notes.")
    ctx.db.delete(n)
    ctx.db.commit()
    return {"ok": True}


@router.get("/students/{sid}/timeline")
def timeline(sid: int, ctx: Ctx = Depends(staff_ctx)):
    """One chronological story of the student across every module."""
    db = ctx.db
    ctx.ensure_student(sid)
    st = get_or_404(db, m.Student, sid, "Student")
    ev = []
    if st.admission_date:
        ev.append({"on": st.admission_date.isoformat(), "kind": "admission", "text": f"Admitted ({st.admission_no})"})
    for e in st.enrollments:
        ev.append({"on": e.year.start_date.isoformat(), "kind": "enrollment",
                   "text": f"{e.year.name}: {e.section.label}" + (f" · {e.outcome}" if e.outcome else "")})
    for n in db.scalars(select(m.StudentNote).where(m.StudentNote.student_id == sid)):
        ev.append({"on": n.on.isoformat(), "kind": n.kind, "text": n.text, "by": n.by.name if n.by else ""})
    if ctx.role in ("principal", "accountant"):
        rows = db.execute(select(m.Payment.receipt_no, m.Payment.received_on, func.sum(m.Payment.amount), m.Payment.method)
                          .where(m.Payment.student_id == sid, m.Payment.voided.is_(False))
                          .group_by(m.Payment.receipt_no)).all()
        for rno, on, amt, method in rows:
            ev.append({"on": on.isoformat(), "kind": "payment", "text": f"Paid Rs {amt:,} ({method}) · receipt {rno}"})
    for a in db.scalars(select(m.Attendance).where(m.Attendance.student_id == sid, m.Attendance.status == "A")
                        .order_by(m.Attendance.on.desc()).limit(15)):
        ev.append({"on": a.on.isoformat(), "kind": "absent", "text": "Absent" + (f" · {a.note}" if a.note else "")})
    for lr in db.scalars(select(m.LeaveRequest).where(m.LeaveRequest.student_id == sid)):
        ev.append({"on": lr.from_date.isoformat(), "kind": "leave",
                   "text": f"Leave {lr.from_date:%d %b}–{lr.to_date:%d %b}: {lr.reason} ({lr.status})"})
    for ex in exam_percentages(db, [sid], published_only=False).get(sid, []):
        if ex["date"]:
            ev.append({"on": ex["date"], "kind": "exam", "text": f"{ex['name']}: {ex['percent']}%"})
    if st.left_on:
        ev.append({"on": st.left_on.isoformat(), "kind": "left", "text": f"{st.status.title()}: {st.left_reason}"})
    ev.sort(key=lambda e: e["on"], reverse=True)
    return ev


@router.post("/students/{sid}/login")
def reset_student_login(sid: int, ctx: Ctx = Depends(office_ctx)):
    local_accounts_only()
    ctx.require("principal")
    st = get_or_404(ctx.db, m.Student, sid, "Student")
    pw = _make_login(ctx.db, st)
    ctx.audit("login", "student", st.id, f"Login reset for {st.name}")
    ctx.db.commit()
    return {"username": st.admission_no, "password": pw}


@router.post("/sections/{sec_id}/login-slips")
def login_slips(sec_id: int, only_missing: bool = True, ctx: Ctx = Depends(office_ctx)):
    local_accounts_only()
    """Create (or reset) logins for a whole section and return them for printing."""
    ctx.require("principal")
    db = ctx.db
    sec = get_or_404(db, m.Section, sec_id, "Section")
    rows = db.scalars(select(m.Student).join(m.Enrollment).where(
        m.Enrollment.section_id == sec_id, m.Enrollment.year_id == ctx.year.id, m.Student.status == "active")
        .order_by(m.Enrollment.roll_no)).all()
    have = set(db.scalars(select(m.User.student_id).where(m.User.student_id.in_([s.id for s in rows]))).all())
    out = []
    for s in rows:
        if only_missing and s.id in have:
            continue
        out.append({"name": s.name, "admission_no": s.admission_no, "username": s.admission_no,
                    "password": _make_login(db, s)})
    ctx.audit("login", "section", sec.id, f"Login slips for {sec.label} ({len(out)})")
    db.commit()
    return {"section": sec.label, "slips": out}


# ───── documents ─────
@router.get("/students/{sid}/documents")
def list_docs(sid: int, ctx: Ctx = Depends(office_ctx)):
    rows = ctx.db.scalars(select(m.Document).where(m.Document.owner_type == "student", m.Document.owner_id == sid)
                          .order_by(m.Document.uploaded_at.desc()))
    return [{"id": d.id, "title": d.title, "filename": d.filename, "size": d.size,
             "uploaded_at": d.uploaded_at.isoformat(timespec="minutes")} for d in rows]


@router.post("/students/{sid}/documents")
async def upload_doc(sid: int, title: str = Form(...), file: UploadFile = File(...), ctx: Ctx = Depends(office_ctx)):
    get_or_404(ctx.db, m.Student, sid, "Student")
    data = await file.read()
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"File is larger than {MAX_UPLOAD_MB} MB.")
    ext = (file.filename or "").rsplit(".", 1)[-1].lower()[:6] if "." in (file.filename or "") else "bin"
    if ext not in {"pdf", "jpg", "jpeg", "png", "webp", "doc", "docx", "xls", "xlsx"}:
        raise HTTPException(415, "Upload a PDF, image, Word or Excel file.")
    stored = f"{uuid.uuid4().hex}.{ext}"
    blobstore.current().put(stored, data)
    d = m.Document(owner_type="student", owner_id=sid, title=title.strip()[:150] or file.filename,
                   filename=file.filename or stored, stored_as=stored, size=len(data), uploaded_by=ctx.user.id)
    ctx.db.add(d)
    ctx.audit("upload", "student", sid, f"Document: {d.title}")
    ctx.db.commit()
    return {"id": d.id}


@router.get("/documents/{did}")
def download_doc(did: int, ctx: Ctx = Depends(office_ctx)):
    d = get_or_404(ctx.db, m.Document, did, "Document")
    data = blobstore.current().get(d.stored_as)
    if data is None:
        raise HTTPException(404, "This file is missing from storage.")
    safe = "".join(c for c in d.filename if c.isalnum() or c in "._- ")[:120] or "document"
    return Response(data, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{safe}"'})


@router.delete("/documents/{did}")
def delete_doc(did: int, ctx: Ctx = Depends(office_ctx)):
    d = get_or_404(ctx.db, m.Document, did, "Document")
    blobstore.current().delete(d.stored_as)
    ctx.db.delete(d)
    ctx.audit("delete", "document", did, d.title)
    ctx.db.commit()
    return {"ok": True}


# ───── import ─────
COLUMN_HINTS = {
    "name": ["student name", "name", "student", "full name"],
    "father_name": ["father name", "father", "father's name", "guardian name", "parent name"],
    "gender": ["gender", "sex"],
    "dob": ["dob", "date of birth", "birth date", "birthday"],
    "class": ["class", "grade", "class name"],
    "section": ["section", "sec"],
    "phone": ["phone", "mobile", "contact", "father phone", "guardian phone", "whatsapp", "cell"],
    "b_form": ["b-form", "bform", "b form", "b-form no", "form b"],
    "cnic": ["cnic", "father cnic", "guardian cnic"],
    "address": ["address", "home address"],
    "admission_no": ["admission no", "adm no", "gr no", "gr", "admission number", "reg no"],
    "concession": ["concession", "discount"],
}


def _read_table(filename: str, data: bytes) -> list[list[str]]:
    if filename.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        ws = wb.active
        return [["" if c is None else (c.isoformat()[:10] if hasattr(c, "isoformat") else str(c)).strip() for c in row]
                for row in ws.iter_rows(values_only=True)]
    text = data.decode("utf-8-sig", errors="replace")
    return [[c.strip() for c in row] for row in csv.reader(io.StringIO(text))]


def _parse_date(v: str):
    v = (v or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%m/%d/%Y"):
        try:
            from datetime import datetime as _dt
            return _dt.strptime(v[:10], fmt).date()
        except ValueError:
            continue
    return None


@router.post("/students/import")
async def import_students(file: UploadFile = File(...), campus_id: int = Form(...), commit: bool = Form(False),
                          ctx: Ctx = Depends(office_ctx)):
    """Two-step import: preview (commit=false) shows exactly what will happen, then commit."""
    ctx.require("principal")
    db = ctx.db
    rows = [r for r in _read_table(file.filename or "", await file.read()) if any(r)]
    if len(rows) < 2:
        raise HTTPException(422, "The file has no data rows.")
    header = [h.lower().strip().replace("_", " ") for h in rows[0]]
    cols = {}
    for key, hints in COLUMN_HINTS.items():
        for i, h in enumerate(header):
            if h in hints and i not in cols.values():
                cols[key] = i
                break
    if "name" not in cols or "class" not in cols:
        raise HTTPException(422, "Couldn't find 'Name' and 'Class' columns. Check the first row has headings.")
    classes = {c.name.lower().replace("grade ", "").replace("class ", "").strip(): c
               for c in db.scalars(select(m.SchoolClass).where(m.SchoolClass.campus_id == campus_id))}
    existing_adm = set(db.scalars(select(m.Student.admission_no)).all())
    plan, errors = [], []
    for n, r in enumerate(rows[1:], start=2):
        get = lambda k: r[cols[k]].strip() if k in cols and cols[k] < len(r) else ""  # noqa: E731
        name = get("name")
        if not name:
            continue
        ckey = get("class").lower().replace("grade ", "").replace("class ", "").strip()
        cls = classes.get(ckey)
        if not cls:
            errors.append({"row": n, "error": f"Class '{get('class')}' doesn't exist on this campus."})
            continue
        sname = (get("section") or "A").upper()
        sec = next((s for s in cls.sections if s.name == sname), None)
        if not sec:
            errors.append({"row": n, "error": f"Section {cls.name} {sname} doesn't exist."})
            continue
        adm = get("admission_no")
        if adm and adm in existing_adm:
            errors.append({"row": n, "error": f"Admission no {adm} already exists — skipped."})
            continue
        g = (get("gender") or "").lower()
        plan.append({"row": n, "name": name.title() if name.isupper() or name.islower() else name,
                     "father_name": get("father_name"), "gender": "Male" if g[:1] in ("m", "b") else "Female" if g[:1] in ("f", "g") else "",
                     "dob": _parse_date(get("dob")), "section_id": sec.id, "section": sec.label,
                     "phone": get("phone"), "b_form": get("b_form"), "cnic": get("cnic"), "address": get("address"),
                     "admission_no": adm, "concession": int(re.sub(r"\D", "", get("concession")) or 0)})
    if not commit:
        return {"ready": len(plan), "errors": errors,
                "preview": [{k: (v.isoformat() if isinstance(v, date) else v) for k, v in p.items()} for p in plan[:8]],
                "columns": {k: rows[0][i] for k, i in cols.items()}}
    created = 0
    for p in plan:
        g = None
        if p["phone"] or p["cnic"]:
            g = db.scalar(select(m.Guardian).where(or_(and_(m.Guardian.phone == p["phone"], m.Guardian.phone != ""),
                                                       and_(m.Guardian.cnic == p["cnic"], m.Guardian.cnic != ""))))
        if not g and (p["father_name"] or p["phone"]):
            g = m.Guardian(name=p["father_name"] or "Guardian", phone=p["phone"], cnic=p["cnic"], address=p["address"])
            db.add(g)
            db.flush()
        adm = p["admission_no"] or next_number(db, m.Student, m.Student.admission_no, f"{date.today().year}-", 4)
        st = m.Student(admission_no=adm, name=p["name"], father_name=p["father_name"], gender=p["gender"], dob=p["dob"],
                       b_form=p["b_form"], address=p["address"], guardian_id=g.id if g else None,
                       concession=p["concession"])
        db.add(st)
        db.flush()
        db.add(m.Enrollment(student_id=st.id, year_id=ctx.year.id, section_id=p["section_id"],
                            roll_no=_next_roll(db, p["section_id"], ctx.year.id)))
        db.flush()
        created += 1
    ctx.audit("import", "student", None, f"Imported {created} students from {file.filename}")
    db.commit()
    return {"created": created, "errors": errors}
