"""Admission pipeline: inquiry → test → offered → enrolled (or declined)."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app import models as m
from app.deps import Ctx, office_ctx
from app.routers.students import AdmitIn, GuardianIn, admit_student
from app.util import get_or_404

router = APIRouter(prefix="/api/admissions", tags=["admissions"])
STAGES = ["inquiry", "test", "offered", "enrolled", "declined"]


def _row(a: m.Application):
    return {"id": a.id, "name": a.name, "father_name": a.father_name, "phone": a.phone, "gender": a.gender,
            "dob": a.dob.isoformat() if a.dob else None, "class_id": a.class_id,
            "class": a.school_class.name if a.school_class else None, "previous_school": a.previous_school,
            "source": a.source, "stage": a.stage, "notes": a.notes, "student_id": a.student_id,
            "test_date": a.test_date.isoformat() if a.test_date else None, "test_score": a.test_score,
            "follow_up": a.follow_up.isoformat() if a.follow_up else None,
            "created_at": a.created_at.date().isoformat(), "campus_id": a.campus_id}


@router.get("")
def pipeline(ctx: Ctx = Depends(office_ctx), q: str = ""):
    db = ctx.db
    stmt = ctx.campus_filter(select(m.Application).order_by(m.Application.created_at.desc()), m.Application.campus_id)
    if q:
        stmt = stmt.where(m.Application.name.ilike(f"%{q}%") | m.Application.phone.ilike(f"%{q}%"))
    rows = db.scalars(stmt).all()
    # seats left per class this year
    y = ctx.year
    seats = {}
    for c in db.scalars(select(m.SchoolClass)):
        cap = sum(s.capacity for s in c.sections)
        used = db.scalar(select(func.count()).select_from(m.Enrollment).join(m.Section).join(m.Student, m.Student.id == m.Enrollment.student_id)
                         .where(m.Section.class_id == c.id, m.Enrollment.year_id == y.id, m.Student.status == "active"))
        seats[c.id] = {"capacity": cap, "filled": used, "left": max(cap - used, 0)}
    total = len(rows)
    enrolled = sum(1 for r in rows if r.stage == "enrolled")
    return {"items": [_row(a) for a in rows], "seats": seats,
            "stats": {"total": total, "enrolled": enrolled,
                      "conversion": round(enrolled * 100 / total, 1) if total else None,
                      "follow_ups_due": sum(1 for r in rows if r.follow_up and r.follow_up <= date.today()
                                            and r.stage not in ("enrolled", "declined"))}}


class AppIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    father_name: str = ""
    phone: str = ""
    gender: str = ""
    dob: date | None = None
    class_id: int | None = None
    campus_id: int | None = None
    previous_school: str = ""
    source: str = "Walk-in"
    notes: str = ""
    follow_up: date | None = None


@router.post("")
def add_application(body: AppIn, ctx: Ctx = Depends(office_ctx)):
    a = m.Application(**body.model_dump())
    if a.class_id and not a.campus_id:
        a.campus_id = ctx.db.get(m.SchoolClass, a.class_id).campus_id
    ctx.db.add(a)
    ctx.db.flush()
    ctx.audit("create", "application", a.id, f"Inquiry: {a.name}")
    ctx.db.commit()
    return {"id": a.id}


class AppPatch(BaseModel):
    name: str | None = None
    father_name: str | None = None
    phone: str | None = None
    gender: str | None = None
    dob: date | None = None
    class_id: int | None = None
    previous_school: str | None = None
    source: str | None = None
    notes: str | None = None
    stage: str | None = None
    test_date: date | None = None
    test_score: int | None = Field(None, ge=0, le=100)
    follow_up: date | None = None


@router.patch("/{aid}")
def edit_application(aid: int, body: AppPatch, ctx: Ctx = Depends(office_ctx)):
    a = get_or_404(ctx.db, m.Application, aid, "Application")
    data = body.model_dump(exclude_unset=True)
    if data.get("stage") and data["stage"] not in STAGES:
        raise HTTPException(422, "Unknown stage.")
    if data.get("stage") == "enrolled" and not a.student_id:
        raise HTTPException(409, "Use 'Enroll' to admit the student — it creates their record.")
    for k, v in data.items():
        setattr(a, k, v)
    ctx.audit("update", "application", a.id, f"{a.name}: {', '.join(f'{k}={v}' for k, v in data.items())}"[:300])
    ctx.db.commit()
    return {"ok": True}


class EnrollIn(BaseModel):
    section_id: int
    admission_fee: int = 0
    create_login: bool = True
    guardian_cnic: str = ""
    concession: int = 0


@router.post("/{aid}/enroll")
def enroll(aid: int, body: EnrollIn, ctx: Ctx = Depends(office_ctx)):
    a = get_or_404(ctx.db, m.Application, aid, "Application")
    if a.student_id:
        raise HTTPException(409, f"{a.name} is already enrolled.")
    res = admit_student(ctx, AdmitIn(
        name=a.name, father_name=a.father_name, gender=a.gender, dob=a.dob, previous_school=a.previous_school,
        section_id=body.section_id, concession=body.concession, admission_fee=body.admission_fee,
        create_login=body.create_login, application_id=a.id,
        guardian=GuardianIn(name=a.father_name, phone=a.phone, cnic=body.guardian_cnic)))
    return res
