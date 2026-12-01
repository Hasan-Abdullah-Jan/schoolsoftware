from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_branch_scope, get_current_user
from app.models.admissions import StudentInquiry, InquiryStatus
from app.models.user import User
from app.schemas.admissions import InquiryCreate, InquiryUpdate, InquiryOut

router = APIRouter(prefix="/admissions", tags=["admissions"])

ADMISSIONS_MANAGER_ROLES = {"super_admin", "branch_admin"}


def _require_manager(current_user: User):
    if current_user.role.name not in ADMISSIONS_MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only branch/super admin can manage admissions")


def _to_out(inquiry: StudentInquiry) -> InquiryOut:
    return InquiryOut(
        id=inquiry.id,
        branch_id=inquiry.branch_id,
        student_name=inquiry.student_name,
        guardian_name=inquiry.guardian_name,
        phone=inquiry.phone,
        email=inquiry.email,
        target_class_id=inquiry.target_class_id,
        target_class_name=inquiry.school_class.name if inquiry.school_class else None,
        previous_school=inquiry.previous_school,
        status=inquiry.status,
        notes=inquiry.notes,
        created_at=inquiry.created_at,
    )


@router.get("/inquiries", response_model=list[InquiryOut])
def list_inquiries(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
    status: InquiryStatus | None = None,
):
    _require_manager(current_user)
    query = db.query(StudentInquiry)
    if branch_id is not None:
        query = query.filter(StudentInquiry.branch_id == branch_id)
    if status is not None:
        query = query.filter(StudentInquiry.status == status)
    inquiries = query.order_by(StudentInquiry.created_at.desc()).all()
    return [_to_out(i) for i in inquiries]


@router.post("/inquiries", response_model=InquiryOut)
def create_inquiry(
    payload: InquiryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    if branch_id is not None and payload.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Cannot log an inquiry outside your branch")

    inquiry = StudentInquiry(**payload.model_dump())
    db.add(inquiry)
    db.commit()
    db.refresh(inquiry)
    return _to_out(inquiry)


@router.put("/inquiries/{inquiry_id}", response_model=InquiryOut)
def update_inquiry(
    inquiry_id: int,
    payload: InquiryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    inquiry = db.query(StudentInquiry).filter(StudentInquiry.id == inquiry_id).first()
    if not inquiry:
        raise HTTPException(status_code=404, detail="Inquiry not found")
    if branch_id is not None and inquiry.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(inquiry, field, value)

    db.commit()
    db.refresh(inquiry)
    return _to_out(inquiry)


@router.delete("/inquiries/{inquiry_id}")
def delete_inquiry(
    inquiry_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    inquiry = db.query(StudentInquiry).filter(StudentInquiry.id == inquiry_id).first()
    if not inquiry:
        raise HTTPException(status_code=404, detail="Inquiry not found")
    if branch_id is not None and inquiry.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    db.delete(inquiry)
    db.commit()
    return {"ok": True, "message": "Inquiry deleted successfully"}
