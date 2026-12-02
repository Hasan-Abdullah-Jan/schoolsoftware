"""Campuses, academic years, classes, sections, subjects, periods and who-teaches-what."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app import models as m
from app.deps import Ctx, admin_ctx, get_ctx
from app.util import get_or_404

router = APIRouter(prefix="/api", tags=["structure"])


@router.get("/structure")
def structure(ctx: Ctx = Depends(get_ctx)):
    """Everything the UI needs for dropdowns, in one cached call."""
    db = ctx.db
    year_id = ctx.year.id
    counts = dict(db.execute(select(m.Enrollment.section_id, func.count())
                             .join(m.Student).where(m.Enrollment.year_id == year_id, m.Student.status == "active")
                             .group_by(m.Enrollment.section_id)).all())
    cq = select(m.SchoolClass).order_by(m.SchoolClass.campus_id, m.SchoolClass.level, m.SchoolClass.name)
    if ctx.campus_id:
        cq = cq.where(m.SchoolClass.campus_id == ctx.campus_id)
    visible = ctx.visible_section_ids()
    classes = []
    for c in db.scalars(cq):
        secs = [{"id": s.id, "name": s.name, "label": s.label, "room": s.room, "capacity": s.capacity,
                 "class_teacher_id": s.class_teacher_id,
                 "class_teacher": s.class_teacher.name if s.class_teacher else None,
                 "students": counts.get(s.id, 0)}
                for s in c.sections if visible is None or s.id in visible]
        if visible is not None and not secs:
            continue
        classes.append({"id": c.id, "name": c.name, "level": c.level, "campus_id": c.campus_id,
                        "tuition_fee": c.tuition_fee if ctx.role in ("principal", "accountant") else None,
                        "sections": secs,
                        "subjects": [{"subject_id": cs.subject_id, "name": cs.subject.name,
                                      "periods_per_week": cs.periods_per_week}
                                     for cs in db.scalars(select(m.ClassSubject).where(m.ClassSubject.class_id == c.id)
                                                          .join(m.Subject).order_by(m.Subject.name))]})
    subjects = db.scalars(select(m.Subject).order_by(m.Subject.name)).all()
    periods = db.scalars(select(m.Period).order_by(m.Period.number)).all()
    out = {"classes": classes,
           "subjects": [{"id": s.id, "name": s.name, "code": s.code} for s in subjects],
           "periods": [{"number": p.number, "label": p.label, "start": p.start, "end": p.end, "is_break": p.is_break}
                       for p in periods]}
    if ctx.role in ("principal", "accountant", "teacher"):
        tq = select(m.Staff).where(m.Staff.status == "active", m.Staff.is_teaching.is_(True)).order_by(m.Staff.name)
        out["teachers"] = [{"id": t.id, "name": t.name, "campus_id": t.campus_id} for t in db.scalars(tq)]
    if ctx.role == "principal":
        aq = select(m.TeachingAssignment)
        out["assignments"] = [{"id": a.id, "section_id": a.section_id, "subject_id": a.subject_id,
                               "staff_id": a.staff_id} for a in db.scalars(aq)]
    return out


# ───── campuses ─────
class CampusIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    code: str = Field(min_length=1, max_length=12)
    address: str = ""
    phone: str = ""


@router.post("/campuses")
def add_campus(body: CampusIn, ctx: Ctx = Depends(admin_ctx)):
    c = m.Campus(**body.model_dump())
    c.code = c.code.upper()
    ctx.db.add(c)
    try:
        ctx.db.flush()
    except IntegrityError:
        raise HTTPException(409, "A campus with that code already exists.")
    ctx.audit("create", "campus", c.id, c.name)
    ctx.db.commit()
    return {"id": c.id}


@router.patch("/campuses/{cid}")
def edit_campus(cid: int, body: CampusIn, ctx: Ctx = Depends(admin_ctx)):
    c = get_or_404(ctx.db, m.Campus, cid, "Campus")
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    c.code = c.code.upper()
    ctx.audit("update", "campus", c.id, c.name)
    ctx.db.commit()
    return {"ok": True}


# ───── academic years ─────
class YearIn(BaseModel):
    name: str = Field(min_length=4, max_length=20)
    start_date: date
    end_date: date
    is_current: bool = False


@router.post("/years")
def add_year(body: YearIn, ctx: Ctx = Depends(admin_ctx)):
    if body.end_date <= body.start_date:
        raise HTTPException(422, "The year must end after it starts.")
    db = ctx.db
    if db.scalar(select(m.AcademicYear).where(m.AcademicYear.name == body.name)):
        raise HTTPException(409, f"Academic year {body.name} already exists.")
    y = m.AcademicYear(**body.model_dump())
    if body.is_current:
        for other in db.scalars(select(m.AcademicYear)):
            other.is_current = False
    db.add(y)
    db.flush()
    ctx.audit("create", "year", y.id, y.name)
    db.commit()
    return {"id": y.id}


@router.post("/years/{yid}/make-current")
def make_current(yid: int, ctx: Ctx = Depends(admin_ctx)):
    y = get_or_404(ctx.db, m.AcademicYear, yid, "Academic year")
    for other in ctx.db.scalars(select(m.AcademicYear)):
        other.is_current = other.id == y.id
    ctx.audit("update", "year", y.id, f"Made {y.name} the current year")
    ctx.db.commit()
    return {"ok": True}


# ───── classes & sections ─────
class ClassIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    campus_id: int
    level: int = 0
    tuition_fee: int = Field(0, ge=0)
    sections: list[str] = ["A"]


@router.post("/classes")
def add_class(body: ClassIn, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    get_or_404(db, m.Campus, body.campus_id, "Campus")
    c = m.SchoolClass(name=body.name.strip(), campus_id=body.campus_id, level=body.level, tuition_fee=body.tuition_fee)
    db.add(c)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, f"{body.name} already exists on this campus.")
    for s in dict.fromkeys(x.strip().upper() for x in body.sections if x.strip()):
        db.add(m.Section(class_id=c.id, name=s))
    ctx.audit("create", "class", c.id, c.name)
    db.commit()
    return {"id": c.id}


class ClassPatch(BaseModel):
    name: str | None = None
    level: int | None = None
    tuition_fee: int | None = Field(None, ge=0)


@router.patch("/classes/{cid}")
def edit_class(cid: int, body: ClassPatch, ctx: Ctx = Depends(admin_ctx)):
    c = get_or_404(ctx.db, m.SchoolClass, cid, "Class")
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(c, k, v)
    ctx.audit("update", "class", c.id, f"{c.name}: {', '.join(f'{k}={v}' for k, v in changes.items())}")
    ctx.db.commit()
    return {"ok": True}


@router.delete("/classes/{cid}")
def delete_class(cid: int, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    c = get_or_404(db, m.SchoolClass, cid, "Class")
    used = db.scalar(select(func.count()).select_from(m.Enrollment).join(m.Section).where(m.Section.class_id == cid))
    if used:
        raise HTTPException(409, f"{c.name} has student records, so it can't be deleted.")
    db.delete(c)
    ctx.audit("delete", "class", cid, c.name)
    db.commit()
    return {"ok": True}


class SectionIn(BaseModel):
    class_id: int
    name: str = Field(min_length=1, max_length=20)
    room: str = ""
    capacity: int = Field(35, ge=1, le=200)
    class_teacher_id: int | None = None


@router.post("/sections")
def add_section(body: SectionIn, ctx: Ctx = Depends(admin_ctx)):
    get_or_404(ctx.db, m.SchoolClass, body.class_id, "Class")
    s = m.Section(**body.model_dump())
    s.name = s.name.strip().upper()
    ctx.db.add(s)
    try:
        ctx.db.flush()
    except IntegrityError:
        raise HTTPException(409, "That section already exists.")
    ctx.audit("create", "section", s.id, s.label)
    ctx.db.commit()
    return {"id": s.id}


class SectionPatch(BaseModel):
    name: str | None = None
    room: str | None = None
    capacity: int | None = Field(None, ge=1, le=200)
    class_teacher_id: int | None = None


@router.patch("/sections/{sid}")
def edit_section(sid: int, body: SectionPatch, ctx: Ctx = Depends(admin_ctx)):
    s = get_or_404(ctx.db, m.Section, sid, "Section")
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(s, k, v.strip().upper() if k == "name" and v else v)
    ctx.audit("update", "section", s.id, s.label)
    ctx.db.commit()
    return {"ok": True}


@router.delete("/sections/{sid}")
def delete_section(sid: int, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    s = get_or_404(db, m.Section, sid, "Section")
    if db.scalar(select(func.count()).select_from(m.Enrollment).where(m.Enrollment.section_id == sid)):
        raise HTTPException(409, f"{s.label} has student records, so it can't be deleted.")
    db.delete(s)
    ctx.audit("delete", "section", sid, s.label)
    db.commit()
    return {"ok": True}


# ───── subjects ─────
class SubjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    code: str = ""


@router.post("/subjects")
def add_subject(body: SubjectIn, ctx: Ctx = Depends(admin_ctx)):
    s = m.Subject(name=body.name.strip(), code=body.code.strip().upper())
    ctx.db.add(s)
    try:
        ctx.db.flush()
    except IntegrityError:
        raise HTTPException(409, "That subject already exists.")
    ctx.db.commit()
    return {"id": s.id}


class ClassSubjectsIn(BaseModel):
    subjects: list[dict]   # [{subject_id, periods_per_week}]


@router.put("/classes/{cid}/subjects")
def set_class_subjects(cid: int, body: ClassSubjectsIn, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    c = get_or_404(db, m.SchoolClass, cid, "Class")
    wanted = {int(x["subject_id"]): max(0, min(int(x.get("periods_per_week", 5)), 12)) for x in body.subjects}
    existing = {cs.subject_id: cs for cs in db.scalars(select(m.ClassSubject).where(m.ClassSubject.class_id == cid))}
    for sid, cs in existing.items():
        if sid not in wanted:
            db.delete(cs)
    for sid, ppw in wanted.items():
        if sid in existing:
            existing[sid].periods_per_week = ppw
        else:
            db.add(m.ClassSubject(class_id=cid, subject_id=sid, periods_per_week=ppw))
    ctx.audit("update", "class", cid, f"Subjects for {c.name} updated ({len(wanted)})")
    db.commit()
    return {"ok": True}


class AssignIn(BaseModel):
    section_id: int
    subject_id: int
    staff_id: int | None


@router.put("/assignments")
def set_assignment(body: AssignIn, ctx: Ctx = Depends(admin_ctx)):
    """Set (or clear, with staff_id=null) who teaches a subject to a section."""
    db = ctx.db
    sec = get_or_404(db, m.Section, body.section_id, "Section")
    row = db.scalar(select(m.TeachingAssignment).where(m.TeachingAssignment.section_id == body.section_id,
                                                       m.TeachingAssignment.subject_id == body.subject_id))
    if body.staff_id is None:
        if row:
            db.delete(row)
    else:
        get_or_404(db, m.Staff, body.staff_id, "Teacher")
        if row:
            row.staff_id = body.staff_id
        else:
            db.add(m.TeachingAssignment(**body.model_dump()))
    # keep timetable teacher in sync with the assignment
    for slot in db.scalars(select(m.TimetableSlot).where(m.TimetableSlot.section_id == body.section_id,
                                                         m.TimetableSlot.subject_id == body.subject_id)):
        slot.staff_id = body.staff_id
    ctx.audit("update", "assignment", sec.id, f"{sec.label} subject {body.subject_id} → staff {body.staff_id}")
    db.commit()
    return {"ok": True}


class PeriodsIn(BaseModel):
    periods: list[dict]   # [{start, end, is_break, label}]


@router.put("/periods")
def set_periods(body: PeriodsIn, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    for p in db.scalars(select(m.Period)):
        db.delete(p)
    db.flush()
    n = 0
    for i, p in enumerate(body.periods, start=1):
        n += 0 if p.get("is_break") else 1
        db.add(m.Period(number=i, start=p["start"], end=p["end"], is_break=bool(p.get("is_break")),
                        label=p.get("label") or ("Break" if p.get("is_break") else f"Period {n}")))
    ctx.audit("update", "periods", None, f"{len(body.periods)} periods")
    db.commit()
    return {"ok": True}
