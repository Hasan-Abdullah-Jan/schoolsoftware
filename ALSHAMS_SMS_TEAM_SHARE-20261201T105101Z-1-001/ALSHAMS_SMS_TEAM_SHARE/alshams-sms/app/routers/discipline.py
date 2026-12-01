from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_branch_scope
from app.models.user import User
from app.models.student import Student
from app.models.discipline import DisciplineRecord, DisciplineType

router = APIRouter(prefix="/discipline", tags=["discipline"])

MANAGER_ROLES = {"super_admin", "branch_admin", "principal"}
STAFF_ROLES = {"super_admin", "branch_admin", "principal", "teacher"}


def _require_staff(current_user: User):
    if current_user.role.name not in STAFF_ROLES:
        raise HTTPException(status_code=403, detail="Not authorized to access discipline records")


def _require_manager(current_user: User):
    if current_user.role.name not in MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Manager permission required")


class DisciplineCreateIn(BaseModel):
    student_id: int
    incident_date: date
    incident_type: DisciplineType
    title: str | None = None
    description: str | None = None
    action_taken: str | None = None
    remarks: str | None = None
    reported_by: str | None = None


class DisciplineOut(BaseModel):
    id: int
    branch_id: int
    student_id: int
    student_name: str | None = None
    admission_no: str | None = None
    class_name: str | None = None
    incident_date: date
    incident_type: DisciplineType
    title: str
    description: str | None = None
    remarks: str | None = None
    action_taken: str | None = None
    reported_by: str | None = None
    recorded_by_name: str | None = None


@router.get("", response_model=list[DisciplineOut])
def list_discipline_records(
    student_id: int | None = None,
    incident_type: DisciplineType | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_staff(current_user)
    q = db.query(DisciplineRecord).join(Student, DisciplineRecord.student_id == Student.id)

    if branch_id is not None:
        q = q.filter(DisciplineRecord.branch_id == branch_id)
    if student_id is not None:
        q = q.filter(DisciplineRecord.student_id == student_id)
    if incident_type is not None:
        q = q.filter(DisciplineRecord.incident_type == incident_type)

    records = q.order_by(DisciplineRecord.incident_date.desc(), DisciplineRecord.id.desc()).all()

    results = []
    for r in records:
        st = r.student
        results.append(
            DisciplineOut(
                id=r.id,
                branch_id=r.branch_id,
                student_id=r.student_id,
                student_name=f"{st.first_name} {st.last_name or ''}".strip() if st else None,
                admission_no=st.admission_no if st else None,
                class_name=st.school_class.name if st and st.school_class else None,
                incident_date=r.incident_date,
                incident_type=r.incident_type,
                title=r.title or f"Incident: {r.incident_type.value.replace('_', ' ').title()}",
                description=r.description,
                remarks=r.description,
                action_taken=r.action_taken,
                reported_by=r.recorder.email if r.recorder else "Staff",
                recorded_by_name=r.recorder.email if r.recorder else None,
            )
        )
    return results


@router.post("", response_model=DisciplineOut, status_code=201)
def create_discipline_record(
    payload: DisciplineCreateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_staff(current_user)

    student = db.query(Student).filter(Student.id == payload.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if branch_id is not None and student.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Student does not belong to your branch")

    final_title = payload.title or payload.remarks or f"Incident: {payload.incident_type.value.replace('_', ' ').title()}"
    final_desc = payload.description or payload.remarks or payload.title

    record = DisciplineRecord(
        branch_id=student.branch_id,
        student_id=student.id,
        incident_date=payload.incident_date,
        incident_type=payload.incident_type,
        title=final_title[:150],
        description=final_desc,
        action_taken=payload.action_taken,
        recorded_by=current_user.id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return DisciplineOut(
        id=record.id,
        branch_id=record.branch_id,
        student_id=record.student_id,
        student_name=f"{student.first_name} {student.last_name or ''}".strip(),
        admission_no=student.admission_no,
        class_name=student.school_class.name if student.school_class else None,
        incident_date=record.incident_date,
        incident_type=record.incident_type,
        title=record.title,
        description=record.description,
        remarks=record.description,
        action_taken=record.action_taken,
        reported_by=payload.reported_by or (current_user.email if current_user else "Staff"),
        recorded_by_name=current_user.email,
    )


@router.delete("/{record_id}")
def delete_discipline_record(
    record_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    rec = db.query(DisciplineRecord).filter(DisciplineRecord.id == record_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Record not found")
    if branch_id is not None and rec.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    db.delete(rec)
    db.commit()
    return {"ok": True, "deleted_id": record_id}
