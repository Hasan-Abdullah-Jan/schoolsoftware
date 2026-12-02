"""Student attendance (fast sheet marking, overviews, reports) and leave requests."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, case, func, select

from app import models as m
from app.deps import Ctx, get_ctx, staff_ctx
from app.util import get_or_404, holidays_between, month_bounds, parse_period, pct, school_days

router = APIRouter(prefix="/api", tags=["attendance"])
VALID = {"P", "A", "L", "E", "H"}


def _roster(db, section_id, year_id):
    return db.execute(select(m.Student.id, m.Student.name, m.Student.admission_no, m.Student.photo, m.Enrollment.roll_no)
                      .join(m.Enrollment).where(m.Enrollment.section_id == section_id, m.Enrollment.year_id == year_id,
                                                m.Student.status == "active")
                      .order_by(m.Enrollment.roll_no, m.Student.name)).all()


@router.get("/attendance/sheet")
def sheet(section_id: int, on: date, ctx: Ctx = Depends(staff_ctx)):
    db = ctx.db
    ctx.ensure_section(section_id)
    sec = get_or_404(db, m.Section, section_id, "Section")
    roster = _roster(db, section_id, ctx.year.id)
    ids = [r.id for r in roster]
    marks = {a.student_id: a for a in db.scalars(select(m.Attendance).where(
        m.Attendance.on == on, m.Attendance.student_id.in_(ids)))}
    leaves = {lr.student_id: lr.reason for lr in db.scalars(select(m.LeaveRequest).where(
        m.LeaveRequest.student_id.in_(ids), m.LeaveRequest.status == "approved",
        m.LeaveRequest.from_date <= on, m.LeaveRequest.to_date >= on))}
    # recent absence streaks help teachers notice who has been away
    since = on - timedelta(days=14)
    recent_abs = dict(db.execute(select(m.Attendance.student_id, func.count()).where(
        m.Attendance.student_id.in_(ids), m.Attendance.status == "A", m.Attendance.on >= since, m.Attendance.on < on)
        .group_by(m.Attendance.student_id)).all())
    hol = holidays_between(db, on, on, sec.school_class.campus_id)
    hol_name = None
    if hol:
        ev = db.scalar(select(m.Event).where(m.Event.kind == "holiday", m.Event.start <= on, m.Event.end >= on))
        hol_name = ev.title if ev else "Holiday"
    from app.util import school
    working = on.weekday() in (school(db).working_days or [])
    can_edit = ctx.role == "principal" or (on >= date.today() - timedelta(days=7) and on <= date.today())
    return {"section": {"id": sec.id, "label": sec.label}, "date": on.isoformat(),
            "holiday": hol_name, "weekend": not working, "can_edit": can_edit,
            "saved": bool(marks), "marked_by": None,
            "students": [{"id": r.id, "name": r.name, "admission_no": r.admission_no, "roll_no": r.roll_no,
                          "photo": r.photo,
                          "status": marks[r.id].status if r.id in marks else ("E" if r.id in leaves else None),
                          "note": marks[r.id].note if r.id in marks else (leaves.get(r.id) or ""),
                          "on_leave": r.id in leaves, "recent_absences": recent_abs.get(r.id, 0)} for r in roster]}


class SheetIn(BaseModel):
    section_id: int
    on: date
    marks: list[dict] = Field(default_factory=list)   # [{student_id, status, note}]


@router.post("/attendance/sheet")
def save_sheet(body: SheetIn, ctx: Ctx = Depends(staff_ctx)):
    db = ctx.db
    ctx.ensure_section(body.section_id)
    if body.on > date.today():
        raise HTTPException(422, "Attendance can't be marked for a future date.")
    if ctx.role != "principal" and body.on < date.today() - timedelta(days=7):
        raise HTTPException(403, "Attendance older than 7 days can only be corrected by the principal.")
    roster = {r.id for r in _roster(db, body.section_id, ctx.year.id)}
    existing = {a.student_id: a for a in db.scalars(select(m.Attendance).where(
        m.Attendance.on == body.on, m.Attendance.student_id.in_(roster)))}
    changed = 0
    for r in body.marks:
        sid, st = int(r["student_id"]), r.get("status")
        if sid not in roster or st not in VALID:
            continue
        a = existing.get(sid)
        if a:
            if a.status != st or a.note != (r.get("note") or ""):
                changed += 1
            a.status, a.note, a.marked_by, a.section_id = st, (r.get("note") or "")[:120], ctx.user.id, body.section_id
        else:
            db.add(m.Attendance(student_id=sid, section_id=body.section_id, on=body.on, status=st,
                                note=(r.get("note") or "")[:120], marked_by=ctx.user.id))
            changed += 1
    sec = db.get(m.Section, body.section_id)
    absent = sum(1 for r in body.marks if r.get("status") == "A")
    ctx.audit("attendance", "section", body.section_id,
              f"{sec.label} {body.on}: {len(body.marks)} marked, {absent} absent" + (" (edited)" if existing else ""))
    db.commit()
    return {"saved": len(body.marks), "changed": changed}


@router.get("/attendance/overview")
def overview(on: date, ctx: Ctx = Depends(staff_ctx)):
    """Every section's status for one day — which ones are done, who is absent."""
    db = ctx.db
    y = ctx.year
    secq = ctx.section_query_filter(select(m.Section).join(m.SchoolClass)
                                    .order_by(m.SchoolClass.level, m.SchoolClass.name, m.Section.name), m.Section.id)
    sections = db.scalars(secq).all()
    strength = dict(db.execute(select(m.Enrollment.section_id, func.count()).join(m.Student).where(
        m.Enrollment.year_id == y.id, m.Student.status == "active").group_by(m.Enrollment.section_id)).all())
    agg = {}
    for sid, st, n in db.execute(select(m.Attendance.section_id, m.Attendance.status, func.count())
                                 .where(m.Attendance.on == on).group_by(m.Attendance.section_id, m.Attendance.status)):
        agg.setdefault(sid, {})[st] = n
    rows, tot = [], {"students": 0, "marked": 0, "P": 0, "A": 0, "L": 0, "E": 0, "H": 0}
    for s in sections:
        a = agg.get(s.id, {})
        marked = sum(a.values())
        row = {"section_id": s.id, "section": s.label, "students": strength.get(s.id, 0), "marked": marked,
               "present": a.get("P", 0) + a.get("L", 0) + a.get("H", 0), "absent": a.get("A", 0),
               "late": a.get("L", 0), "leave": a.get("E", 0),
               "class_teacher": s.class_teacher.name if s.class_teacher else None}
        row["percent"] = pct(row["present"], marked)
        rows.append(row)
        tot["students"] += row["students"]
        tot["marked"] += marked
        for k in "PALEH":
            tot[k] += a.get(k, 0)
    absentees = db.execute(select(m.Student.id, m.Student.name, m.Attendance.section_id, m.Attendance.note,
                                  m.Guardian.phone)
                           .join(m.Attendance, m.Attendance.student_id == m.Student.id)
                           .outerjoin(m.Guardian, m.Guardian.id == m.Student.guardian_id)
                           .where(m.Attendance.on == on, m.Attendance.status == "A",
                                  m.Attendance.section_id.in_([s.id for s in sections] or [-1]))
                           .order_by(m.Student.name)).all()
    labels = {s.id: s.label for s in sections}
    return {"date": on.isoformat(), "sections": rows,
            "total": tot | {"percent": pct(tot["P"] + tot["L"] + tot["H"], tot["marked"])},
            "unmarked": [r for r in rows if r["students"] and not r["marked"]],
            "absentees": [{"id": i, "name": n, "section": labels.get(s), "note": note, "phone": ph}
                          for i, n, s, note, ph in absentees]}


@router.get("/attendance/student/{sid}")
def student_calendar(sid: int, month: str | None = None, ctx: Ctx = Depends(get_ctx)):
    db = ctx.db
    ctx.ensure_student(sid)
    y, mo = parse_period(month) if month else (date.today().year, date.today().month)
    start, end = month_bounds(y, mo)
    days = {a.on.isoformat(): {"status": a.status, "note": a.note} for a in db.scalars(
        select(m.Attendance).where(m.Attendance.student_id == sid, m.Attendance.on >= start, m.Attendance.on <= end))}
    hol = {d.isoformat() for d in holidays_between(db, start, end)}
    yr = ctx.year
    rows = dict(db.execute(select(m.Attendance.status, func.count()).where(
        m.Attendance.student_id == sid, m.Attendance.on >= yr.start_date, m.Attendance.on <= yr.end_date)
        .group_by(m.Attendance.status)).all())
    total = sum(rows.values())
    return {"month": f"{y}-{mo:02d}", "days": days, "holidays": sorted(hol),
            "year": {k: rows.get(k, 0) for k in "PALEH"} | {"days": total,
                                                            "percent": pct(rows.get("P", 0) + rows.get("L", 0) + rows.get("H", 0) * .5, total)}}


@router.get("/attendance/monthly")
def monthly_report(month: str, section_id: int, ctx: Ctx = Depends(staff_ctx)):
    """Register-style report: one row per student, one column per school day."""
    db = ctx.db
    ctx.ensure_section(section_id)
    y, mo = parse_period(month)
    start, end = month_bounds(y, mo)
    end = min(end, date.today())
    sec = get_or_404(db, m.Section, section_id, "Section")
    days = school_days(db, start, end, sec.school_class.campus_id)
    roster = _roster(db, section_id, ctx.year.id)
    grid = {}
    for a in db.scalars(select(m.Attendance).where(m.Attendance.student_id.in_([r.id for r in roster]),
                                                   m.Attendance.on >= start, m.Attendance.on <= end)):
        grid.setdefault(a.student_id, {})[a.on.isoformat()] = a.status
    out = []
    for r in roster:
        g = grid.get(r.id, {})
        vals = list(g.values())
        present = sum(1 for v in vals if v in "PL") + 0.5 * vals.count("H")
        out.append({"id": r.id, "name": r.name, "roll_no": r.roll_no, "marks": g,
                    "present": present, "absent": vals.count("A"), "late": vals.count("L"),
                    "percent": pct(present, len(vals))})
    return {"section": sec.label, "month": f"{y}-{mo:02d}", "days": [d.isoformat() for d in days], "students": out}


@router.get("/attendance/trend")
def trend(days: int = 30, ctx: Ctx = Depends(staff_ctx)):
    db = ctx.db
    since = date.today() - timedelta(days=days)
    stmt = (select(m.Attendance.on,
                   func.sum(case((m.Attendance.status.in_(["P", "L"]), 1.0), (m.Attendance.status == "H", 0.5), else_=0)),
                   func.count())
            .where(m.Attendance.on >= since).group_by(m.Attendance.on).order_by(m.Attendance.on))
    stmt = ctx.section_query_filter(stmt, m.Attendance.section_id)
    return [{"date": d.isoformat(), "percent": pct(p, n)} for d, p, n in db.execute(stmt)]


# ───── leave requests ─────
class LeaveIn(BaseModel):
    from_date: date
    to_date: date
    reason: str = Field(min_length=3, max_length=300)
    student_id: int | None = None   # staff filing on behalf of a student (e.g. parent phoned in)


def _leave_row(lr: m.LeaveRequest, sections: dict | None = None):
    who = lr.student.name if lr.student else (lr.staff.name if lr.staff else "?")
    return {"id": lr.id, "who": who, "kind": "student" if lr.student_id else "staff",
            "student_id": lr.student_id, "staff_id": lr.staff_id,
            "from": lr.from_date.isoformat(), "to": lr.to_date.isoformat(),
            "days": (lr.to_date - lr.from_date).days + 1, "reason": lr.reason, "status": lr.status,
            "created_at": lr.created_at.isoformat(timespec="minutes"),
            "section": (sections or {}).get(lr.student_id)}


@router.get("/leave")
def list_leave(ctx: Ctx = Depends(get_ctx), status: str = ""):
    db = ctx.db
    stmt = select(m.LeaveRequest).order_by(m.LeaveRequest.created_at.desc()).limit(200)
    if status:
        stmt = stmt.where(m.LeaveRequest.status == status)
    if ctx.role == "student":
        stmt = stmt.where(m.LeaveRequest.student_id == ctx.user.student_id)
    elif ctx.role == "teacher":
        mine = select(m.Enrollment.student_id).where(m.Enrollment.year_id == ctx.year.id,
                                                     m.Enrollment.section_id.in_(ctx.homeroom_section_ids or {-1}))
        stmt = stmt.where((m.LeaveRequest.staff_id == ctx.staff_id) | (m.LeaveRequest.student_id.in_(mine)))
    elif ctx.role == "accountant":
        stmt = stmt.where(m.LeaveRequest.staff_id == ctx.staff_id)
    rows = db.scalars(stmt).all()
    sec = dict(db.execute(select(m.Enrollment.student_id, m.Section.id).join(m.Section).where(
        m.Enrollment.year_id == ctx.year.id,
        m.Enrollment.student_id.in_([r.student_id for r in rows if r.student_id] or [-1]))).all())
    from app.util import sections_label_map
    labels = sections_label_map(db)
    return [_leave_row(r, {k: labels.get(v) for k, v in sec.items()}) for r in rows]


@router.post("/leave")
def request_leave(body: LeaveIn, ctx: Ctx = Depends(get_ctx)):
    if body.to_date < body.from_date:
        raise HTTPException(422, "The leave must end on or after the day it starts.")
    if (body.to_date - body.from_date).days > 60:
        raise HTTPException(422, "Leave longer than 60 days should be discussed with the office.")
    lr = m.LeaveRequest(from_date=body.from_date, to_date=body.to_date, reason=body.reason.strip(),
                        requested_by=ctx.user.id)
    if ctx.role == "student":
        lr.student_id = ctx.user.student_id
    elif body.student_id:
        ctx.ensure_student(body.student_id)
        lr.student_id = body.student_id
    elif ctx.staff_id:
        lr.staff_id = ctx.staff_id
    else:
        raise HTTPException(422, "Your account isn't linked to a staff record.")
    ctx.db.add(lr)
    ctx.db.flush()
    ctx.audit("request", "leave", lr.id, f"{body.from_date}–{body.to_date}: {body.reason[:80]}")
    ctx.db.commit()
    return {"id": lr.id}


class ReviewIn(BaseModel):
    approve: bool


@router.post("/leave/{lid}/review")
def review_leave(lid: int, body: ReviewIn, ctx: Ctx = Depends(staff_ctx)):
    db = ctx.db
    lr = get_or_404(db, m.LeaveRequest, lid, "Leave request")
    if lr.staff_id and ctx.role != "principal":
        raise HTTPException(403, "Staff leave is approved by the principal.")
    if lr.student_id and ctx.role == "teacher":
        en = db.scalar(select(m.Enrollment.section_id).where(m.Enrollment.student_id == lr.student_id,
                                                             m.Enrollment.year_id == ctx.year.id))
        if en not in ctx.homeroom_section_ids:
            raise HTTPException(403, "Only the class teacher or principal can approve this.")
    if ctx.role == "accountant":
        raise HTTPException(403, "You don't have access to this.")
    lr.status = "approved" if body.approve else "rejected"
    lr.reviewed_by, lr.reviewed_at = ctx.user.id, datetime.now()
    if body.approve:
        # pre-mark the leave days as Excused (never overwrite a day already marked present)
        d = lr.from_date
        while d <= lr.to_date and d <= date.today():
            if lr.student_id:
                a = db.scalar(select(m.Attendance).where(m.Attendance.student_id == lr.student_id, m.Attendance.on == d))
                if a and a.status == "A":
                    a.status, a.note = "E", "Approved leave"
            else:
                a = db.scalar(select(m.StaffAttendance).where(m.StaffAttendance.staff_id == lr.staff_id,
                                                              m.StaffAttendance.on == d))
                if a and a.status == "A":
                    a.status = "E"
            d += timedelta(days=1)
    ctx.audit("review", "leave", lr.id, f"{lr.status}: {_leave_row(lr)['who']}")
    db.commit()
    return {"ok": True}
