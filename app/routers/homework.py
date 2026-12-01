"""Homework: teachers set it, check it per student; students and parents see it."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app import models as m
from app.deps import Ctx, get_ctx, staff_ctx
from app.util import get_or_404

router = APIRouter(prefix="/api/homework", tags=["homework"])


def _row(h: m.Homework, counts=None, mine=None):
    out = {"id": h.id, "section_id": h.section_id, "section": h.section.label, "subject_id": h.subject_id,
           "subject": h.subject.name, "teacher": h.staff.name if h.staff else None, "staff_id": h.staff_id,
           "title": h.title, "details": h.details, "assigned_on": h.assigned_on.isoformat(),
           "due_on": h.due_on.isoformat()}
    if counts is not None:
        out["checks"] = counts
    if mine is not None:
        out["my_status"] = mine
    return out


@router.get("")
def list_homework(ctx: Ctx = Depends(get_ctx), section_id: int | None = None, scope: str = "current",
                  limit: int = 100):
    """scope: current (due today or later + last 3 days) | past | all"""
    db = ctx.db
    stmt = select(m.Homework)
    stmt = ctx.section_query_filter(stmt, m.Homework.section_id)
    if section_id:
        ctx.ensure_section(section_id)
        stmt = stmt.where(m.Homework.section_id == section_id)
    today = date.today()
    if scope == "current":
        stmt = stmt.where(m.Homework.due_on >= today - timedelta(days=3)).order_by(m.Homework.due_on)
    elif scope == "past":
        stmt = stmt.where(m.Homework.due_on < today).order_by(m.Homework.due_on.desc())
    else:
        stmt = stmt.order_by(m.Homework.due_on.desc())
    rows = db.scalars(stmt.limit(min(limit, 300))).all()
    ids = [h.id for h in rows]
    if ctx.role == "student":
        mine = dict(db.execute(select(m.HomeworkCheck.homework_id, m.HomeworkCheck.status).where(
            m.HomeworkCheck.homework_id.in_(ids or [-1]), m.HomeworkCheck.student_id == ctx.user.student_id)).all())
        return [_row(h, mine=mine.get(h.id)) for h in rows]
    counts = {}
    for hid, st, n in db.execute(select(m.HomeworkCheck.homework_id, m.HomeworkCheck.status, func.count())
                                 .where(m.HomeworkCheck.homework_id.in_(ids or [-1]))
                                 .group_by(m.HomeworkCheck.homework_id, m.HomeworkCheck.status)):
        counts.setdefault(hid, {})[st] = n
    return [_row(h, counts=counts.get(h.id, {})) for h in rows]


def _can_teach(ctx: Ctx, section_id: int, subject_id: int):
    if ctx.role == "principal":
        return
    if ctx.role != "teacher":
        raise HTTPException(403, "You don't have access to this.")
    if section_id in ctx.homeroom_section_ids:
        return
    ok = ctx.db.scalar(select(m.TeachingAssignment).where(m.TeachingAssignment.section_id == section_id,
                                                          m.TeachingAssignment.subject_id == subject_id,
                                                          m.TeachingAssignment.staff_id == ctx.staff_id))
    if not ok:
        raise HTTPException(403, "You don't teach that subject to this class.")


class HomeworkIn(BaseModel):
    section_ids: list[int] = Field(min_length=1)
    subject_id: int
    title: str = Field(min_length=2, max_length=200)
    details: str = ""
    due_on: date


@router.post("")
def create(body: HomeworkIn, ctx: Ctx = Depends(staff_ctx)):
    if body.due_on < date.today():
        raise HTTPException(422, "The due date can't be in the past.")
    ids = []
    for sid in dict.fromkeys(body.section_ids):
        _can_teach(ctx, sid, body.subject_id)
        h = m.Homework(section_id=sid, subject_id=body.subject_id, staff_id=ctx.staff_id, title=body.title.strip(),
                       details=body.details.strip(), due_on=body.due_on)
        ctx.db.add(h)
        ctx.db.flush()
        ids.append(h.id)
    ctx.audit("create", "homework", ids[0], f"{body.title} → {len(ids)} section(s)")
    ctx.db.commit()
    return {"ids": ids}


class HomeworkPatch(BaseModel):
    title: str | None = None
    details: str | None = None
    due_on: date | None = None


@router.patch("/{hid}")
def edit(hid: int, body: HomeworkPatch, ctx: Ctx = Depends(staff_ctx)):
    h = get_or_404(ctx.db, m.Homework, hid, "Homework")
    _can_teach(ctx, h.section_id, h.subject_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(h, k, v)
    ctx.db.commit()
    return {"ok": True}


@router.delete("/{hid}")
def remove(hid: int, ctx: Ctx = Depends(staff_ctx)):
    h = get_or_404(ctx.db, m.Homework, hid, "Homework")
    _can_teach(ctx, h.section_id, h.subject_id)
    ctx.db.delete(h)
    ctx.audit("delete", "homework", hid, h.title)
    ctx.db.commit()
    return {"ok": True}


@router.get("/{hid}")
def detail(hid: int, ctx: Ctx = Depends(staff_ctx)):
    db = ctx.db
    h = get_or_404(db, m.Homework, hid, "Homework")
    ctx.ensure_section(h.section_id)
    roster = db.execute(select(m.Student.id, m.Student.name, m.Enrollment.roll_no).join(m.Enrollment).where(
        m.Enrollment.section_id == h.section_id, m.Enrollment.year_id == ctx.year.id, m.Student.status == "active")
        .order_by(m.Enrollment.roll_no)).all()
    checks = {c.student_id: c for c in db.scalars(select(m.HomeworkCheck).where(m.HomeworkCheck.homework_id == hid))}
    return _row(h) | {"students": [{"id": r.id, "name": r.name, "roll_no": r.roll_no,
                                    "status": checks[r.id].status if r.id in checks else None,
                                    "remark": checks[r.id].remark if r.id in checks else ""} for r in roster]}


class ChecksIn(BaseModel):
    checks: list[dict]   # [{student_id, status, remark}]


@router.post("/{hid}/checks")
def save_checks(hid: int, body: ChecksIn, ctx: Ctx = Depends(staff_ctx)):
    db = ctx.db
    h = get_or_404(db, m.Homework, hid, "Homework")
    _can_teach(ctx, h.section_id, h.subject_id)
    existing = {c.student_id: c for c in db.scalars(select(m.HomeworkCheck).where(m.HomeworkCheck.homework_id == hid))}
    n = 0
    for c in body.checks:
        st = c.get("status")
        sid = int(c["student_id"])
        if st is None and sid in existing:
            db.delete(existing[sid])
            continue
        if st not in ("done", "late", "missing"):
            continue
        row = existing.get(sid) or m.HomeworkCheck(homework_id=hid, student_id=sid, status=st)
        row.status, row.remark = st, (c.get("remark") or "")[:200]
        db.add(row)
        n += 1
    db.commit()
    return {"saved": n}
