"""Notices with read receipts, and the school calendar."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select, true

from app import models as m
from app.deps import Ctx, admin_ctx, get_ctx, staff_ctx
from app.util import get_or_404

router = APIRouter(prefix="/api", tags=["communication"])


def _audience_filter(ctx: Ctx):
    """Which announcements this user should see."""
    if ctx.role == "student":
        conds = [m.Announcement.audience.in_(["all", "students"])]
        if ctx.student_section_id:
            conds.append(and_(m.Announcement.audience == "section", m.Announcement.section_id == ctx.student_section_id))
        return or_(*conds)
    if ctx.role == "teacher":
        return or_(m.Announcement.audience.in_(["all", "staff", "students"]),
                   and_(m.Announcement.audience == "section", m.Announcement.section_id.in_(ctx.teacher_section_ids or {-1})),
                   m.Announcement.author_id == ctx.user.id)
    return true()


def _expected_readers(db, a: m.Announcement) -> int:
    if a.audience == "section":
        return db.scalar(select(func.count()).select_from(m.User).join(m.Enrollment, m.Enrollment.student_id == m.User.student_id)
                         .where(m.Enrollment.section_id == a.section_id, m.User.is_active.is_(True)))
    roles = {"all": ["principal", "accountant", "teacher", "student"], "staff": ["principal", "accountant", "teacher"],
             "students": ["student"]}[a.audience]
    return db.scalar(select(func.count()).select_from(m.User).where(m.User.role.in_(roles), m.User.is_active.is_(True)))


@router.get("/announcements")
def announcements(ctx: Ctx = Depends(get_ctx), limit: int = 50):
    db = ctx.db
    stmt = (select(m.Announcement).where(_audience_filter(ctx))
            .order_by(m.Announcement.pinned.desc(), m.Announcement.created_at.desc()).limit(min(limit, 200)))
    if ctx.campus_id:
        stmt = stmt.where(or_(m.Announcement.campus_id.is_(None), m.Announcement.campus_id == ctx.campus_id))
    rows = db.scalars(stmt).all()
    ids = [a.id for a in rows]
    mine = set(db.scalars(select(m.AnnouncementRead.announcement_id).where(
        m.AnnouncementRead.user_id == ctx.user.id, m.AnnouncementRead.announcement_id.in_(ids or [-1]))).all())
    counts = dict(db.execute(select(m.AnnouncementRead.announcement_id, func.count()).where(
        m.AnnouncementRead.announcement_id.in_(ids or [-1])).group_by(m.AnnouncementRead.announcement_id)).all())
    out = []
    for a in rows:
        r = {"id": a.id, "title": a.title, "body": a.body, "audience": a.audience,
             "section": a.section.label if a.section else None, "pinned": a.pinned, "urgent": a.urgent,
             "author": a.author.name if a.author else "", "created_at": a.created_at.isoformat(timespec="minutes"),
             "read": a.id in mine or a.author_id == ctx.user.id, "mine": a.author_id == ctx.user.id}
        if ctx.role == "principal" or a.author_id == ctx.user.id:
            r["reads"] = {"read": counts.get(a.id, 0), "of": _expected_readers(db, a)}
        out.append(r)
    return out


@router.get("/announcements/unread")
def unread_count(ctx: Ctx = Depends(get_ctx)):
    db = ctx.db
    read = select(m.AnnouncementRead.announcement_id).where(m.AnnouncementRead.user_id == ctx.user.id)
    since = date.today() - timedelta(days=60)
    return {"count": db.scalar(select(func.count()).select_from(m.Announcement).where(
        _audience_filter(ctx), m.Announcement.id.notin_(read), m.Announcement.author_id != ctx.user.id,
        m.Announcement.created_at >= since))}


class AnnIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    body: str = Field("", max_length=5000)
    audience: str = "all"
    section_id: int | None = None
    pinned: bool = False
    urgent: bool = False


@router.post("/announcements")
def post(body: AnnIn, ctx: Ctx = Depends(staff_ctx)):
    if body.audience not in ("all", "staff", "students", "section"):
        raise HTTPException(422, "Unknown audience.")
    if ctx.role == "teacher":
        if body.audience != "section" or body.section_id not in ctx.teacher_section_ids:
            raise HTTPException(403, "Teachers can post notices to their own classes.")
    if body.audience == "section" and not body.section_id:
        raise HTTPException(422, "Choose a class.")
    a = m.Announcement(**body.model_dump(), author_id=ctx.user.id, campus_id=ctx.campus_id)
    if ctx.role != "principal":
        a.pinned = False
    ctx.db.add(a)
    ctx.db.flush()
    ctx.audit("post", "announcement", a.id, a.title)
    ctx.db.commit()
    return {"id": a.id}


@router.delete("/announcements/{aid}")
def remove(aid: int, ctx: Ctx = Depends(staff_ctx)):
    a = get_or_404(ctx.db, m.Announcement, aid, "Notice")
    if a.author_id != ctx.user.id and ctx.role != "principal":
        raise HTTPException(403, "You can only remove your own notices.")
    ctx.db.delete(a)
    ctx.audit("delete", "announcement", aid, a.title)
    ctx.db.commit()
    return {"ok": True}


@router.post("/announcements/{aid}/read")
def mark_read(aid: int, ctx: Ctx = Depends(get_ctx)):
    db = ctx.db
    if not db.scalar(select(m.AnnouncementRead).where(m.AnnouncementRead.announcement_id == aid,
                                                      m.AnnouncementRead.user_id == ctx.user.id)):
        db.add(m.AnnouncementRead(announcement_id=aid, user_id=ctx.user.id))
        db.commit()
    return {"ok": True}


@router.get("/announcements/{aid}/reads")
def who_read(aid: int, ctx: Ctx = Depends(staff_ctx)):
    db = ctx.db
    a = get_or_404(db, m.Announcement, aid, "Notice")
    if a.author_id != ctx.user.id and ctx.role != "principal":
        raise HTTPException(403, "You don't have access to this.")
    rows = db.execute(select(m.User.name, m.User.role, m.AnnouncementRead.read_at).join(m.AnnouncementRead)
                      .where(m.AnnouncementRead.announcement_id == aid).order_by(m.AnnouncementRead.read_at.desc())).all()
    return [{"name": n, "role": r, "at": t.isoformat(timespec="minutes")} for n, r, t in rows]


# ───── calendar ─────
@router.get("/events")
def events(ctx: Ctx = Depends(get_ctx), start: date | None = None, end: date | None = None):
    start = start or date.today() - timedelta(days=31)
    end = end or date.today() + timedelta(days=120)
    stmt = select(m.Event).where(m.Event.start <= end, m.Event.end >= start).order_by(m.Event.start)
    if ctx.campus_id:
        stmt = stmt.where(or_(m.Event.campus_id.is_(None), m.Event.campus_id == ctx.campus_id))
    return [{"id": e.id, "title": e.title, "start": e.start.isoformat(), "end": e.end.isoformat(), "kind": e.kind}
            for e in ctx.db.scalars(stmt)]


class EventIn(BaseModel):
    title: str = Field(min_length=2, max_length=150)
    start: date
    end: date | None = None
    kind: str = "event"


@router.post("/events")
def add_event(body: EventIn, ctx: Ctx = Depends(admin_ctx)):
    if body.kind not in ("holiday", "exam", "event", "meeting"):
        raise HTTPException(422, "Unknown event type.")
    e = m.Event(title=body.title.strip(), start=body.start, end=max(body.end or body.start, body.start),
                kind=body.kind, campus_id=ctx.campus_id)
    ctx.db.add(e)
    ctx.db.flush()
    ctx.audit("create", "event", e.id, f"{e.kind}: {e.title} {e.start}")
    ctx.db.commit()
    return {"id": e.id}


@router.delete("/events/{eid}")
def delete_event(eid: int, ctx: Ctx = Depends(admin_ctx)):
    e = get_or_404(ctx.db, m.Event, eid, "Event")
    ctx.db.delete(e)
    ctx.audit("delete", "event", eid, e.title)
    ctx.db.commit()
    return {"ok": True}
