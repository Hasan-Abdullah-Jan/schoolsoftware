from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_branch_scope, get_current_user
from app.models.academics import Section
from app.models.staff import Staff
from app.models.timetable import TimetableEntry, DayOfWeek
from app.models.user import User
from app.schemas.timetable import TimetableEntryCreate, TimetableEntryOut

router = APIRouter(prefix="/timetable", tags=["timetable"])

TIMETABLE_MANAGER_ROLES = {"super_admin", "branch_admin"}
DAY_ORDER = {day: i for i, day in enumerate(DayOfWeek)}


def _require_manager(current_user: User):
    if current_user.role.name not in TIMETABLE_MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only branch/super admin can manage the timetable")


@router.post("/entries", response_model=TimetableEntryOut)
def create_entry(
    payload: TimetableEntryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    if branch_id is not None and payload.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Cannot schedule outside your branch")

    section = db.query(Section).filter(Section.id == payload.section_id).first()
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")

    if payload.teacher_id is not None:
        teacher = db.query(Staff).filter(Staff.id == payload.teacher_id).first()
        if not teacher:
            raise HTTPException(status_code=404, detail="Teacher not found")
        if teacher.branch_id != payload.branch_id:
            raise HTTPException(status_code=400, detail="Teacher does not belong to this branch")

        teacher_conflict = db.query(TimetableEntry).filter(
            TimetableEntry.teacher_id == payload.teacher_id,
            TimetableEntry.day_of_week == payload.day_of_week,
            TimetableEntry.period_number == payload.period_number,
        ).first()
        if teacher_conflict:
            raise HTTPException(
                status_code=409,
                detail=f"Teacher is already scheduled on {payload.day_of_week.value} period {payload.period_number}",
            )

    section_conflict = db.query(TimetableEntry).filter(
        TimetableEntry.section_id == payload.section_id,
        TimetableEntry.day_of_week == payload.day_of_week,
        TimetableEntry.period_number == payload.period_number,
    ).first()
    if section_conflict:
        raise HTTPException(
            status_code=409,
            detail=f"This section already has a class on {payload.day_of_week.value} period {payload.period_number}",
        )

    if payload.room:
        room_conflict = db.query(TimetableEntry).filter(
            TimetableEntry.branch_id == payload.branch_id,
            TimetableEntry.room == payload.room,
            TimetableEntry.day_of_week == payload.day_of_week,
            TimetableEntry.period_number == payload.period_number,
        ).first()
        if room_conflict:
            raise HTTPException(
                status_code=409,
                detail=f"Room '{payload.room}' is already occupied on {payload.day_of_week.value} period {payload.period_number}",
            )

    entry = TimetableEntry(**payload.model_dump())
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


@router.get("/entries", response_model=list[TimetableEntryOut])
def list_entries(
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
    section_id: int | None = None,
    teacher_id: int | None = None,
):
    query = db.query(TimetableEntry)
    if branch_id is not None:
        query = query.filter(TimetableEntry.branch_id == branch_id)
    if section_id is not None:
        query = query.filter(TimetableEntry.section_id == section_id)
    if teacher_id is not None:
        query = query.filter(TimetableEntry.teacher_id == teacher_id)
    entries = query.all()
    entries.sort(key=lambda e: (DAY_ORDER[e.day_of_week], e.period_number))
    return entries


@router.delete("/entries/{entry_id}", status_code=204)
def delete_entry(
    entry_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    entry = db.query(TimetableEntry).filter(TimetableEntry.id == entry_id).first()
    if not entry:
        raise HTTPException(status_code=404, detail="Entry not found")
    if branch_id is not None and entry.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")
    db.delete(entry)
    db.commit()
    return Response(status_code=204)
