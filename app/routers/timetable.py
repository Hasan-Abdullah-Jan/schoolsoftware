"""Timetable grid, clash-free editing and an automatic generator."""
import random
from collections import defaultdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app import models as m
from app.deps import Ctx, admin_ctx, get_ctx
from app.util import get_or_404, school

router = APIRouter(prefix="/api/timetable", tags=["timetable"])
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _slot(s: m.TimetableSlot):
    return {"id": s.id, "section_id": s.section_id, "section": s.section.label, "day": s.day, "period": s.period,
            "subject_id": s.subject_id, "subject": s.subject.name, "staff_id": s.staff_id,
            "teacher": s.staff.name if s.staff else None, "room": s.room or s.section.room}


@router.get("")
def grid(ctx: Ctx = Depends(get_ctx), section_id: int | None = None, staff_id: int | None = None):
    db = ctx.db
    if ctx.role == "student":
        section_id, staff_id = ctx.student_section_id, None
        if not section_id:
            return {"days": [], "slots": []}
    elif ctx.role == "teacher" and not section_id and not staff_id:
        staff_id = ctx.staff_id
    if section_id:
        if ctx.role != "teacher":
            ctx.ensure_section(section_id)
        stmt = select(m.TimetableSlot).where(m.TimetableSlot.section_id == section_id)
    elif staff_id:
        stmt = select(m.TimetableSlot).where(m.TimetableSlot.staff_id == staff_id)
    else:
        raise HTTPException(422, "Choose a class or a teacher.")
    work = school(db).working_days or [0, 1, 2, 3, 4, 5]
    return {"days": [{"index": d, "name": DAYS[d]} for d in work],
            "slots": [_slot(s) for s in db.scalars(stmt)]}


@router.get("/today")
def today(ctx: Ctx = Depends(get_ctx), on: date | None = None):
    """The caller's own periods for a day (teacher or student)."""
    db = ctx.db
    d = (on or date.today()).weekday()
    if ctx.role == "student":
        stmt = select(m.TimetableSlot).where(m.TimetableSlot.section_id == (ctx.student_section_id or -1))
    elif ctx.staff_id:
        stmt = select(m.TimetableSlot).where(m.TimetableSlot.staff_id == ctx.staff_id)
    else:
        return []
    periods = {p.number: p for p in db.scalars(select(m.Period))}
    rows = sorted(db.scalars(stmt.where(m.TimetableSlot.day == d)), key=lambda s: s.period)
    return [_slot(s) | {"start": periods[s.period].start, "end": periods[s.period].end}
            for s in rows if s.period in periods]


class SlotIn(BaseModel):
    section_id: int
    day: int
    period: int
    subject_id: int | None
    staff_id: int | None = None
    room: str = ""


@router.put("/slot")
def set_slot(body: SlotIn, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    sec = get_or_404(db, m.Section, body.section_id, "Section")
    slot = db.scalar(select(m.TimetableSlot).where(m.TimetableSlot.section_id == body.section_id,
                                                   m.TimetableSlot.day == body.day, m.TimetableSlot.period == body.period))
    if body.subject_id is None:
        if slot:
            db.delete(slot)
            db.commit()
        return {"ok": True}
    staff_id = body.staff_id
    if staff_id is None:   # default to the assigned teacher for this subject
        staff_id = db.scalar(select(m.TeachingAssignment.staff_id).where(
            m.TeachingAssignment.section_id == body.section_id, m.TeachingAssignment.subject_id == body.subject_id))
    if staff_id:
        clash = db.scalar(select(m.TimetableSlot).where(
            m.TimetableSlot.staff_id == staff_id, m.TimetableSlot.day == body.day, m.TimetableSlot.period == body.period,
            m.TimetableSlot.section_id != body.section_id))
        if clash:
            raise HTTPException(409, f"{clash.staff.name} already teaches {clash.section.label} at that time.")
    if body.room:
        rclash = db.scalar(select(m.TimetableSlot).where(
            m.TimetableSlot.room == body.room, m.TimetableSlot.day == body.day, m.TimetableSlot.period == body.period,
            m.TimetableSlot.section_id != body.section_id))
        if rclash:
            raise HTTPException(409, f"Room {body.room} is used by {rclash.section.label} at that time.")
    if not slot:
        slot = m.TimetableSlot(section_id=body.section_id, day=body.day, period=body.period, subject_id=body.subject_id)
        db.add(slot)
    slot.subject_id, slot.staff_id, slot.room = body.subject_id, staff_id, body.room
    ctx.audit("update", "timetable", sec.id, f"{sec.label} {DAYS[body.day]} P{body.period}")
    db.commit()
    return {"ok": True}


class GenerateIn(BaseModel):
    section_ids: list[int]
    seed: int | None = None


@router.post("/generate")
def generate(body: GenerateIn, ctx: Ctx = Depends(admin_ctx)):
    """Build clash-free timetables for the given sections.

    Inputs: each class's subjects with periods/week, and who teaches each subject in each section.
    Constraints: one lesson per section per slot; a teacher is never in two places; teachers' existing
    lessons in sections that are *not* being regenerated are respected. Subjects are spread across days
    (at most two of the same subject per day). Tries several randomised orderings, keeps the best."""
    db = ctx.db
    work = school(db).working_days or [0, 1, 2, 3, 4, 5]
    periods = [p.number for p in db.scalars(select(m.Period).where(m.Period.is_break.is_(False)).order_by(m.Period.number))]
    if not periods:
        raise HTTPException(409, "Set up the school periods first (Settings → Periods).")
    targets = set(body.section_ids)
    busy = defaultdict(set)   # staff_id -> {(day, period)} from untouched sections
    for s in db.scalars(select(m.TimetableSlot).where(m.TimetableSlot.section_id.notin_(targets),
                                                      m.TimetableSlot.staff_id.isnot(None))):
        busy[s.staff_id].add((s.day, s.period))
    lessons = {}
    warnings = []
    for sid in targets:
        sec = get_or_404(db, m.Section, sid, "Section")
        teach = dict(db.execute(select(m.TeachingAssignment.subject_id, m.TeachingAssignment.staff_id)
                                .where(m.TeachingAssignment.section_id == sid)).all())
        L = []
        for cs in db.scalars(select(m.ClassSubject).where(m.ClassSubject.class_id == sec.class_id)):
            if cs.subject_id not in teach:
                warnings.append(f"{sec.label}: no teacher assigned for {cs.subject.name}")
            L += [(cs.subject_id, teach.get(cs.subject_id))] * cs.periods_per_week
        cap = len(work) * len(periods)
        if len(L) > cap:
            warnings.append(f"{sec.label}: {len(L)} lessons/week requested but only {cap} slots exist")
        lessons[sid] = L
    rng = random.Random(body.seed)
    best, best_missing = None, None
    for _ in range(40):
        tbusy = {k: set(v) for k, v in busy.items()}
        placed, missing = [], []
        for sid in sorted(targets, key=lambda _: rng.random()):
            free = {(d, p) for d in work for p in periods}
            per_day = defaultdict(int)
            # hardest first: teachers with most commitments
            order = sorted(lessons[sid], key=lambda x: (-len(tbusy.get(x[1], ())), rng.random()))
            for subj, staff in order:
                options = [(d, p) for (d, p) in free
                           if per_day[(subj, d)] < 2 and (staff is None or (d, p) not in tbusy.get(staff, ()))]
                if not options:
                    missing.append((sid, subj))
                    continue
                # spread: prefer the day with the fewest lessons of this subject, then earliest free period
                d, p = min(options, key=lambda dp: (per_day[(subj, dp[0])], rng.random() * 0.5 + dp[1] * 0.01))
                free.discard((d, p))
                per_day[(subj, d)] += 1
                if staff:
                    tbusy.setdefault(staff, set()).add((d, p))
                placed.append((sid, d, p, subj, staff))
        if best is None or len(missing) < len(best_missing):
            best, best_missing = placed, missing
        if not missing:
            break
    for s in db.scalars(select(m.TimetableSlot).where(m.TimetableSlot.section_id.in_(targets))):
        db.delete(s)
    db.flush()
    for sid, d, p, subj, staff in best:
        db.add(m.TimetableSlot(section_id=sid, day=d, period=p, subject_id=subj, staff_id=staff))
    subj_names = {s.id: s.name for s in db.scalars(select(m.Subject))}
    for sid, subj in best_missing:
        warnings.append(f"{db.get(m.Section, sid).label}: couldn't fit one {subj_names.get(subj)} lesson")
    ctx.audit("generate", "timetable", None, f"Generated for {len(targets)} sections, {len(best)} lessons")
    db.commit()
    return {"placed": len(best), "unplaced": len(best_missing), "warnings": sorted(set(warnings))}
