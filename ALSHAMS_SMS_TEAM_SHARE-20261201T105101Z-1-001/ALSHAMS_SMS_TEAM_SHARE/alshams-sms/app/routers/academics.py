from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_branch_scope, get_current_user
from app.models.academics import SchoolClass, Section
from app.models.user import User
from app.schemas.academics import SchoolClassCreate, SchoolClassOut, SectionCreate, SectionOut

router = APIRouter(prefix="/classes", tags=["academics"])

ACADEMICS_MANAGER_ROLES = {"super_admin", "branch_admin"}


def _require_manager(current_user: User):
    if current_user.role.name not in ACADEMICS_MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only branch/super admin can manage classes")


@router.get("", response_model=list[SchoolClassOut])
def list_classes(
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    query = db.query(SchoolClass)
    if branch_id is not None:
        query = query.filter(SchoolClass.branch_id == branch_id)
    return query.all()


@router.post("", response_model=SchoolClassOut)
def create_class(
    payload: SchoolClassCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    if branch_id is not None and payload.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Cannot create a class outside your branch")

    school_class = SchoolClass(**payload.model_dump())
    db.add(school_class)
    db.commit()
    db.refresh(school_class)
    return school_class


@router.post("/{class_id}/sections", response_model=SectionOut)
def create_section(
    class_id: int,
    payload: SectionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    school_class = db.query(SchoolClass).filter(SchoolClass.id == class_id).first()
    if not school_class:
        raise HTTPException(status_code=404, detail="Class not found")
    if branch_id is not None and school_class.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    section = Section(class_id=class_id, name=payload.name)
    db.add(section)
    db.commit()
    db.refresh(section)
    return section


@router.delete("/{class_id}")
def delete_class(
    class_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    school_class = db.query(SchoolClass).filter(SchoolClass.id == class_id).first()
    if not school_class:
        raise HTTPException(status_code=404, detail="Class not found")
    if branch_id is not None and school_class.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    from app.models.student import Student
    has_students = db.query(Student).filter(Student.class_id == class_id).first()
    if has_students:
        raise HTTPException(status_code=400, detail="Cannot delete class with active students enrolled. Reassign students first.")

    # Delete empty sections first
    db.query(Section).filter(Section.class_id == class_id).delete()
    db.delete(school_class)
    db.commit()
    return {"ok": True, "message": "Class and sections deleted successfully"}


@router.delete("/{class_id}/sections/{section_id}")
def delete_section(
    class_id: int,
    section_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    section = db.query(Section).filter(Section.id == section_id, Section.class_id == class_id).first()
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")
    if branch_id is not None and section.school_class.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    from app.models.student import Student
    has_students = db.query(Student).filter(Student.section_id == section_id).first()
    if has_students:
        raise HTTPException(status_code=400, detail="Cannot delete section with active students enrolled. Reassign students first.")

    db.delete(section)
    db.commit()
    return {"ok": True, "message": "Section deleted successfully"}


from pydantic import BaseModel
from app.models.academics import StudentPromotionLog
from app.models.student import Student, StudentStatus


class PromotionItem(BaseModel):
    student_id: int
    action: str = "promote"  # "promote", "repeat", "graduate"
    target_section_id: int | None = None
    remarks: str | None = None


class BatchPromotionIn(BaseModel):
    from_class_id: int
    to_class_id: int | None = None
    target_academic_session: str
    students: list[PromotionItem]


@router.post("/promote-batch")
def promote_students_batch(
    payload: BatchPromotionIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)

    from_class = db.query(SchoolClass).filter(SchoolClass.id == payload.from_class_id).first()
    if not from_class:
        raise HTTPException(status_code=404, detail="Source class not found")
    if branch_id is not None and from_class.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    to_class = None
    if payload.to_class_id:
        to_class = db.query(SchoolClass).filter(SchoolClass.id == payload.to_class_id).first()
        if not to_class:
            raise HTTPException(status_code=404, detail="Target class not found")

    promoted_count = 0
    repeated_count = 0
    graduated_count = 0

    for item in payload.students:
        student = db.query(Student).filter(Student.id == item.student_id, Student.class_id == payload.from_class_id).first()
        if not student:
            continue

        if item.action == "promote" and to_class:
            student.class_id = to_class.id
            student.section_id = item.target_section_id
            student.academic_session = payload.target_academic_session
            promoted_count += 1
            res_status = "promoted"
        elif item.action == "graduate":
            student.status = StudentStatus.graduated
            graduated_count += 1
            res_status = "graduated"
        else:  # repeat
            student.academic_session = payload.target_academic_session
            repeated_count += 1
            res_status = "repeated"

        log = StudentPromotionLog(
            student_id=student.id,
            from_class_id=from_class.id,
            to_class_id=to_class.id if (item.action == "promote" and to_class) else None,
            academic_session=payload.target_academic_session,
            result_status=res_status,
            remarks=item.remarks,
            promoted_by=current_user.id,
        )
        db.add(log)

    db.commit()
    return {
        "ok": True,
        "promoted_count": promoted_count,
        "repeated_count": repeated_count,
        "graduated_count": graduated_count,
        "total_processed": len(payload.students),
    }


@router.get("/promotions/logs")
def get_promotion_logs(
    class_id: int | None = None,
    session: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    q = db.query(StudentPromotionLog).join(Student, StudentPromotionLog.student_id == Student.id)
    if branch_id is not None:
        q = q.filter(Student.branch_id == branch_id)
    if class_id is not None:
        q = q.filter(StudentPromotionLog.from_class_id == class_id)
    if session is not None:
        q = q.filter(StudentPromotionLog.academic_session == session)

    logs = q.order_by(StudentPromotionLog.promoted_at.desc()).limit(100).all()
    results = []
    for l in logs:
        st = l.student
        results.append({
            "id": l.id,
            "student_id": l.student_id,
            "student_name": f"{st.first_name} {st.last_name or ''}".strip() if st else "N/A",
            "admission_no": st.admission_no if st else "N/A",
            "from_class": l.from_class.name if l.from_class else "N/A",
            "from_class_name": l.from_class.name if l.from_class else "N/A",
            "to_class": l.to_class.name if l.to_class else "N/A",
            "to_class_name": l.to_class.name if l.to_class else "N/A",
            "academic_session": l.academic_session,
            "new_academic_session": l.academic_session,
            "result_status": l.result_status,
            "action": l.result_status,
            "remarks": l.remarks,
            "promoted_at": l.promoted_at.isoformat() if l.promoted_at else None,
        })
    return results

