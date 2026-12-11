"""Small shared helpers: numbering, dates, school-day maths, grading."""
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DB

from app import models as m

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]


def school(db: DB) -> m.School:
    s = db.get(m.School, 1)
    if not s:
        s = m.School(id=1)
        db.add(s)
        db.flush()
    return s


def get_or_404(db: DB, model, id_, what="Record"):
    obj = db.get(model, id_)
    if not obj:
        raise HTTPException(404, f"{what} not found.")
    return obj


def period_label(period: str) -> str:
    y, mo = period.split("-")
    return f"{MONTHS[int(mo) - 1]} {y}"


def parse_period(period: str) -> tuple[int, int]:
    try:
        y, mo = map(int, period.split("-"))
        assert 1 <= mo <= 12 and 2000 < y < 2100
        return y, mo
    except Exception:
        raise HTTPException(422, "Month must look like 2026-12.")


def month_bounds(y: int, mo: int) -> tuple[date, date]:
    start = date(y, mo, 1)
    end = date(y + (mo == 12), mo % 12 + 1, 1) - timedelta(days=1)
    return start, end


def next_number(db: DB, model, column, prefix: str, width: int = 5) -> str:
    """PREFIX-00042 style numbers. Scans the max existing suffix so numbers never repeat
    even if rows were cancelled."""
    last = db.scalar(select(func.max(column)).where(column.like(f"{prefix}%")))
    n = 0
    if last:
        try:
            n = int(last[len(prefix):])
        except ValueError:
            n = db.scalar(select(func.count()).select_from(model))
    # Hand-typed numbers (e.g. carried over from an old system) can break the sequence,
    # so never hand out a number that is already taken.
    while True:
        n += 1
        cand = f"{prefix}{n:0{width}d}"
        if not db.scalar(select(func.count()).select_from(model).where(column == cand)):
            return cand


def holidays_between(db: DB, start: date, end: date, campus_id=None) -> set[date]:
    q = select(m.Event).where(m.Event.kind == "holiday", m.Event.start <= end, m.Event.end >= start)
    out = set()
    for e in db.scalars(q):
        if campus_id and e.campus_id and e.campus_id != campus_id:
            continue
        d = max(e.start, start)
        while d <= min(e.end, end):
            out.add(d)
            d += timedelta(days=1)
    return out


def school_days(db: DB, start: date, end: date, campus_id=None) -> list[date]:
    s = school(db)
    work = set(s.working_days or [0, 1, 2, 3, 4, 5])
    hol = holidays_between(db, start, end, campus_id)
    out, d = [], start
    while d <= end:
        if d.weekday() in work and d not in hol:
            out.append(d)
        d += timedelta(days=1)
    return out


def grade_for(pct: float | None, scale: list[dict]) -> dict:
    if pct is None:
        return {"grade": "—", "remark": ""}
    for band in sorted(scale, key=lambda b: -b["min"]):
        if pct >= band["min"]:
            return band
    return scale[-1]


def pct(a, b, digits=1):
    return round(a * 100 / b, digits) if b else None


def current_enrollment_section(db: DB, student_id: int, year_id: int):
    return db.scalar(select(m.Enrollment).where(m.Enrollment.student_id == student_id,
                                                m.Enrollment.year_id == year_id))


def sections_label_map(db: DB) -> dict[int, str]:
    rows = db.execute(select(m.Section.id, m.SchoolClass.name, m.Section.name).join(m.SchoolClass)).all()
    return {sid: f"{cn} {sn}" for sid, cn, sn in rows}
