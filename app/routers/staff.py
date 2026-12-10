"""Staff records, staff attendance and staff logins."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from app import models as m
from app.deps import Ctx, admin_ctx, office_ctx, staff_ctx, local_accounts_only
from app.security import hash_password, temp_password
from app.util import get_or_404, next_number, pct

router = APIRouter(prefix="/api", tags=["staff"])


def _staff_row(s: m.Staff, user: m.User | None = None, full=False):
    out = {"id": s.id, "employee_no": s.employee_no, "name": s.name, "designation": s.designation,
           "is_teaching": s.is_teaching, "phone": s.phone, "email": s.email, "status": s.status,
           "campus_id": s.campus_id, "campus": s.campus.name if s.campus else "All campuses",
           "login": {"username": user.username, "role": user.role, "active": user.is_active} if user else None}
    if full:
        out |= {"gender": s.gender, "cnic": s.cnic, "qualification": s.qualification, "address": s.address,
                "join_date": s.join_date.isoformat() if s.join_date else None, "salary": s.salary,
                "allowances": s.allowances, "left_on": s.left_on.isoformat() if s.left_on else None}
    return out


@router.get("/staff")
def list_staff(ctx: Ctx = Depends(staff_ctx), q: str = "", status: str = "active"):
    db = ctx.db
    stmt = select(m.Staff).order_by(m.Staff.name)
    if status != "all":
        stmt = stmt.where(m.Staff.status == status)
    stmt = ctx.campus_filter(stmt, m.Staff.campus_id)
    if q.strip():
        t = f"%{q.strip()}%"
        stmt = stmt.where(or_(m.Staff.name.ilike(t), m.Staff.employee_no.ilike(t), m.Staff.phone.ilike(t),
                              m.Staff.designation.ilike(t)))
    users = {u.staff_id: u for u in db.scalars(select(m.User).where(m.User.staff_id.isnot(None)))}
    rows = [_staff_row(s, users.get(s.id), full=ctx.role == "principal") for s in db.scalars(stmt)]
    if ctx.role == "teacher":   # colleagues: directory info only
        rows = [{k: r[k] for k in ("id", "name", "designation", "is_teaching", "campus")} for r in rows]
    return rows


@router.get("/staff/{sid}")
def staff_profile(sid: int, ctx: Ctx = Depends(office_ctx)):
    db = ctx.db
    s = get_or_404(db, m.Staff, sid, "Staff member")
    user = db.scalar(select(m.User).where(m.User.staff_id == sid))
    out = _staff_row(s, user, full=ctx.role == "principal")
    y = ctx.year
    att = dict(db.execute(select(m.StaffAttendance.status, func.count()).where(
        m.StaffAttendance.staff_id == sid, m.StaffAttendance.on >= y.start_date).group_by(m.StaffAttendance.status)).all())
    days = sum(att.values())
    out["attendance"] = {"present": att.get("P", 0), "absent": att.get("A", 0), "late": att.get("L", 0),
                         "leave": att.get("E", 0), "percent": pct(att.get("P", 0) + att.get("L", 0), days)}
    out["homeroom"] = [x.label for x in db.scalars(select(m.Section).where(m.Section.class_teacher_id == sid))]
    out["teaches"] = [{"section": a.section.label, "subject": a.subject.name}
                      for a in db.scalars(select(m.TeachingAssignment).where(m.TeachingAssignment.staff_id == sid))]
    out["periods_per_week"] = db.scalar(select(func.count()).select_from(m.TimetableSlot)
                                        .where(m.TimetableSlot.staff_id == sid))
    if ctx.role == "principal":
        out["payslips"] = [{"id": p.id, "period": p.period, "net": p.net, "paid_on": p.paid_on.isoformat() if p.paid_on else None}
                           for p in db.scalars(select(m.Payslip).where(m.Payslip.staff_id == sid)
                                               .order_by(m.Payslip.period.desc()).limit(12))]
    out["leaves"] = [{"from": lr.from_date.isoformat(), "to": lr.to_date.isoformat(), "reason": lr.reason,
                      "status": lr.status} for lr in db.scalars(select(m.LeaveRequest).where(m.LeaveRequest.staff_id == sid)
                                                                 .order_by(m.LeaveRequest.from_date.desc()).limit(10))]
    return out


class StaffIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    designation: str = "Teacher"
    is_teaching: bool = True
    campus_id: int | None = None
    gender: str = ""
    phone: str = ""
    email: str = ""
    cnic: str = ""
    qualification: str = ""
    address: str = ""
    join_date: date | None = None
    salary: int = Field(0, ge=0)
    allowances: int = Field(0, ge=0)
    login_role: str | None = None   # teacher | accountant | principal → create a login


def _make_staff_login(db, s: m.Staff, role: str) -> dict:
    username = (s.email or f"{s.employee_no}").strip().lower()
    pw = temp_password()
    u = db.scalar(select(m.User).where(m.User.staff_id == s.id))
    if u:
        u.password_hash, u.must_change_password, u.is_active, u.role = hash_password(pw), True, True, role
        u.token_version = (u.token_version or 0) + 1
    else:
        if db.scalar(select(m.User).where(func.lower(m.User.username) == username)):
            raise HTTPException(409, f"The username {username} is already taken.")
        db.add(m.User(name=s.name, username=username, password_hash=hash_password(pw), role=role,
                      staff_id=s.id, campus_id=s.campus_id if role != "principal" else None,
                      must_change_password=True))
    return {"username": u.username if u else username, "password": pw}


@router.post("/staff")
def add_staff(body: StaffIn, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    s = m.Staff(employee_no=next_number(db, m.Staff, m.Staff.employee_no, "EMP-", 3),
                **body.model_dump(exclude={"login_role"}))
    s.join_date = s.join_date or date.today()
    db.add(s)
    db.flush()
    login = None
    from app import supa
    if body.login_role in ("teacher", "accountant", "principal") and not supa.ENABLED:
        login = _make_staff_login(db, s, body.login_role)
    ctx.audit("create", "staff", s.id, f"{s.name}, {s.designation}")
    db.commit()
    return {"id": s.id, "login": login}


class StaffPatch(BaseModel):
    name: str | None = None
    designation: str | None = None
    is_teaching: bool | None = None
    campus_id: int | None = None
    gender: str | None = None
    phone: str | None = None
    email: str | None = None
    cnic: str | None = None
    qualification: str | None = None
    address: str | None = None
    join_date: date | None = None
    salary: int | None = Field(None, ge=0)
    allowances: int | None = Field(None, ge=0)


@router.patch("/staff/{sid}")
def edit_staff(sid: int, body: StaffPatch, ctx: Ctx = Depends(admin_ctx)):
    s = get_or_404(ctx.db, m.Staff, sid, "Staff member")
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(s, k, v)
    ctx.audit("update", "staff", s.id, f"{s.name}: {', '.join(data)}")
    ctx.db.commit()
    return {"ok": True}


class LeftIn(BaseModel):
    on: date


@router.post("/staff/{sid}/leave-school")
def staff_left(sid: int, body: LeftIn, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    s = get_or_404(db, m.Staff, sid, "Staff member")
    s.status, s.left_on = "left", body.on
    u = db.scalar(select(m.User).where(m.User.staff_id == sid))
    if u:
        u.is_active = False
    for sec in db.scalars(select(m.Section).where(m.Section.class_teacher_id == sid)):
        sec.class_teacher_id = None
    ctx.audit("left", "staff", s.id, f"{s.name} left on {body.on}")
    db.commit()
    return {"ok": True}


class LoginIn(BaseModel):
    role: str


@router.post("/staff/{sid}/login")
def staff_login(sid: int, body: LoginIn, ctx: Ctx = Depends(admin_ctx)):
    local_accounts_only()
    if body.role not in ("teacher", "accountant", "principal"):
        raise HTTPException(422, "Role must be teacher, accountant or principal.")
    s = get_or_404(ctx.db, m.Staff, sid, "Staff member")
    out = _make_staff_login(ctx.db, s, body.role)
    ctx.audit("login", "staff", s.id, f"Login ({body.role}) set for {s.name}")
    ctx.db.commit()
    return out


# ───── staff attendance ─────
@router.get("/staff-attendance")
def staff_attendance_sheet(on: date, ctx: Ctx = Depends(office_ctx)):
    db = ctx.db
    stmt = ctx.campus_filter(select(m.Staff).where(m.Staff.status == "active").order_by(m.Staff.name), m.Staff.campus_id)
    staff = db.scalars(stmt).all()
    marks = {a.staff_id: a for a in db.scalars(select(m.StaffAttendance).where(m.StaffAttendance.on == on))}
    leaves = {lr.staff_id for lr in db.scalars(select(m.LeaveRequest).where(
        m.LeaveRequest.staff_id.isnot(None), m.LeaveRequest.status == "approved",
        m.LeaveRequest.from_date <= on, m.LeaveRequest.to_date >= on))}
    return [{"staff_id": s.id, "name": s.name, "designation": s.designation,
             "status": marks[s.id].status if s.id in marks else ("E" if s.id in leaves else None),
             "check_in": marks[s.id].check_in if s.id in marks else "",
             "check_out": marks[s.id].check_out if s.id in marks else "",
             "on_leave": s.id in leaves, "saved": s.id in marks} for s in staff]


class StaffMarksIn(BaseModel):
    on: date
    marks: list[dict]   # [{staff_id, status, check_in, check_out}]


@router.post("/staff-attendance")
def save_staff_attendance(body: StaffMarksIn, ctx: Ctx = Depends(office_ctx)):
    db = ctx.db
    if body.on > date.today():
        raise HTTPException(422, "Attendance can't be marked for a future date.")
    existing = {a.staff_id: a for a in db.scalars(select(m.StaffAttendance).where(m.StaffAttendance.on == body.on))}
    n = 0
    for r in body.marks:
        st = r.get("status")
        if st not in ("P", "A", "L", "E", "H"):
            continue
        a = existing.get(r["staff_id"]) or m.StaffAttendance(staff_id=r["staff_id"], on=body.on, status=st)
        a.status, a.check_in, a.check_out = st, r.get("check_in") or "", r.get("check_out") or ""
        db.add(a)
        n += 1
    ctx.audit("attendance", "staff", None, f"Staff attendance {body.on}: {n} marked")
    db.commit()
    return {"saved": n}
