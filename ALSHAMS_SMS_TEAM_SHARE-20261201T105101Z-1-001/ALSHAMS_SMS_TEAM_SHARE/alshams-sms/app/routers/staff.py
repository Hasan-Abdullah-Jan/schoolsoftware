from fastapi import APIRouter, Depends, HTTPException, Response, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.core.database import get_db
from app.core.deps import require_branch_scope, get_current_user
from app.core.security import hash_password
from app.models.academics import Section
from app.models.leave import StaffLeaveRequest, LeaveStatus
from app.models.staff import Staff
from app.models.teacher_allocation import TeacherAllocation
from app.models.user import Role, User
from app.schemas.leave import LeaveRequestCreate, LeaveRequestOut, LeaveReviewIn
from app.schemas.staff import StaffCreate, StaffOut, StaffUpdate
from app.schemas.teacher_allocation import TeacherAllocationCreate, TeacherAllocationOut

router = APIRouter(prefix="/staff", tags=["staff"])

STAFF_MANAGER_ROLES = {"super_admin", "branch_admin"}


def _require_manager(current_user: User):
    if current_user.role.name not in STAFF_MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only branch/super admin can manage staff")


def _to_out(staff: Staff) -> StaffOut:
    full_name = f"{staff.first_name} {staff.last_name or ''}".strip()
    email = staff.email or (staff.user.email if staff.user else None)
    return StaffOut(
        id=staff.id,
        branch_id=staff.branch_id,
        first_name=staff.first_name,
        last_name=staff.last_name,
        name=full_name,
        father_name=staff.father_name,
        cnic=staff.cnic,
        dob=staff.dob,
        gender=staff.gender,
        phone=staff.phone,
        email=email,
        address=staff.address,
        qualification=staff.qualification,
        subject=staff.subject,
        designation=staff.designation or "Teacher",
        hire_date=staff.hire_date,
        salary=staff.salary or 0,
        photo_url=staff.photo_url,
        status=staff.status or "active",
    )


def _get_staff_or_404(db: Session, staff_id: int, branch_id: int | None) -> Staff:
    staff = db.query(Staff).filter(Staff.id == staff_id).first()
    if not staff:
        raise HTTPException(status_code=404, detail="Teacher/Staff not found")
    if branch_id is not None and staff.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")
    return staff


@router.get("", response_model=list[StaffOut])
def list_staff(
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
    search: str | None = None,
    status: str | None = None,
):
    query = db.query(Staff)
    if branch_id is not None:
        query = query.filter(Staff.branch_id == branch_id)
    if status:
        query = query.filter(Staff.status == status)

    if search:
        s = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Staff.first_name.ilike(s),
                Staff.last_name.ilike(s),
                Staff.father_name.ilike(s),
                Staff.cnic.ilike(s),
                Staff.phone.ilike(s),
                Staff.email.ilike(s),
                Staff.subject.ilike(s),
                Staff.designation.ilike(s),
            )
        )

    staff_members = query.order_by(Staff.id.asc()).all()
    return [_to_out(s) for s in staff_members]


@router.post("", response_model=StaffOut)
def create_staff(
    payload: StaffCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    if branch_id is not None and payload.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Cannot add teacher outside your branch")

    user_id = None
    if payload.email:
        existing_user = db.query(User).filter(User.email == payload.email.strip()).first()
        if existing_user:
            user_id = existing_user.id
        else:
            teacher_role = db.query(Role).filter(Role.name == "teacher").first()
            pwd = payload.password or "Teacher123"
            user = User(
                email=payload.email.strip(),
                hashed_password=hash_password(pwd),
                role_id=teacher_role.id if teacher_role else 1,
                branch_id=payload.branch_id,
                is_active=True,
            )
            db.add(user)
            db.flush()
            user_id = user.id

    staff = Staff(
        user_id=user_id,
        branch_id=payload.branch_id,
        first_name=payload.first_name.strip(),
        last_name=payload.last_name.strip() if payload.last_name else None,
        father_name=payload.father_name.strip() if payload.father_name else None,
        cnic=payload.cnic.strip() if payload.cnic else None,
        dob=payload.dob,
        gender=payload.gender,
        phone=payload.phone.strip() if payload.phone else None,
        email=payload.email.strip() if payload.email else None,
        address=payload.address.strip() if payload.address else None,
        qualification=payload.qualification.strip() if payload.qualification else None,
        subject=payload.subject.strip() if payload.subject else None,
        designation=payload.designation.strip() if payload.designation else "Teacher",
        hire_date=payload.hire_date,
        salary=payload.salary,
        photo_url=payload.photo_url,
        status=payload.status or "active",
    )
    db.add(staff)
    db.commit()
    db.refresh(staff)
    return _to_out(staff)


@router.get("/{staff_id:int}", response_model=StaffOut)
def get_staff(
    staff_id: int,
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    staff = _get_staff_or_404(db, staff_id, branch_id)
    return _to_out(staff)


@router.put("/{staff_id}", response_model=StaffOut)
def update_staff(
    staff_id: int,
    payload: StaffUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    staff = _get_staff_or_404(db, staff_id, branch_id)

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(staff, field, value)

    if updates.get("status") and staff.user:
        staff.user.is_active = updates["status"] != "left"

    db.commit()
    db.refresh(staff)
    return _to_out(staff)


@router.delete("/{staff_id}")
def delete_staff(
    staff_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    staff = _get_staff_or_404(db, staff_id, branch_id)

    # Check if teacher has allocations or attendance
    allocations = db.query(TeacherAllocation).filter(TeacherAllocation.teacher_id == staff_id).all()
    for a in allocations:
        db.delete(a)

    if staff.user:
        staff.user.is_active = False

    staff.status = "left"
    db.commit()
    return {"ok": True, "message": "Teacher record deactivated/marked as left"}


# ---------- Subject/class allocation ----------

@router.get("/{staff_id}/allocations", response_model=list[TeacherAllocationOut])
def list_allocations(
    staff_id: int,
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    _get_staff_or_404(db, staff_id, branch_id)
    return db.query(TeacherAllocation).filter(TeacherAllocation.teacher_id == staff_id).all()


@router.post("/{staff_id}/allocations", response_model=TeacherAllocationOut)
def create_allocation(
    staff_id: int,
    payload: TeacherAllocationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    staff = _get_staff_or_404(db, staff_id, branch_id)

    section = db.query(Section).filter(Section.id == payload.section_id).first()
    if not section:
        raise HTTPException(status_code=404, detail="Section not found")
    if section.school_class.branch_id != staff.branch_id:
        raise HTTPException(status_code=400, detail="Section does not belong to the teacher's branch")

    existing = db.query(TeacherAllocation).filter(
        TeacherAllocation.teacher_id == staff_id,
        TeacherAllocation.section_id == payload.section_id,
        TeacherAllocation.subject == payload.subject,
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Teacher is already allocated to this subject/section")

    allocation = TeacherAllocation(teacher_id=staff_id, **payload.model_dump())
    db.add(allocation)
    db.commit()
    db.refresh(allocation)
    return allocation


@router.delete("/allocations/{allocation_id}", status_code=204)
def delete_allocation(
    allocation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    allocation = db.query(TeacherAllocation).filter(TeacherAllocation.id == allocation_id).first()
    if not allocation:
        raise HTTPException(status_code=404, detail="Allocation not found")
    if branch_id is not None and allocation.teacher.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")
    db.delete(allocation)
    db.commit()
    return Response(status_code=204)


# ---------- Leave requests ----------

@router.get("/leave-requests", response_model=list[LeaveRequestOut])
def list_leave_requests(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
    status: LeaveStatus | None = None,
):
    query = db.query(StaffLeaveRequest).join(Staff)
    if branch_id is not None:
        query = query.filter(Staff.branch_id == branch_id)
    if current_user.role.name == "teacher":
        query = query.filter(Staff.user_id == current_user.id)
    if status is not None:
        query = query.filter(StaffLeaveRequest.status == status)
    return query.order_by(StaffLeaveRequest.requested_at.desc()).all()


@router.post("/{staff_id}/leave-requests", response_model=LeaveRequestOut)
def create_leave_request(
    staff_id: int,
    payload: LeaveRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    staff = _get_staff_or_404(db, staff_id, branch_id)
    if current_user.role.name == "teacher" and staff.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only request leave for yourself")
    if payload.to_date < payload.from_date:
        raise HTTPException(status_code=400, detail="to_date must be on or after from_date")

    leave = StaffLeaveRequest(staff_id=staff_id, **payload.model_dump())
    db.add(leave)
    db.commit()
    db.refresh(leave)
    return leave


@router.post("/leave-requests/{leave_id}/review", response_model=LeaveRequestOut)
def review_leave_request(
    leave_id: int,
    payload: LeaveReviewIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    leave = db.query(StaffLeaveRequest).filter(StaffLeaveRequest.id == leave_id).first()
    if not leave:
        raise HTTPException(status_code=404, detail="Leave request not found")
    if branch_id is not None and leave.staff.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")
    if payload.status == LeaveStatus.pending:
        raise HTTPException(status_code=400, detail="Cannot set status back to pending")

    leave.status = payload.status
    leave.reviewed_by = current_user.id
    db.commit()
    db.refresh(leave)
    return leave


teachers_router = APIRouter(prefix="/teachers", tags=["staff"])
teachers_router.add_api_route("", list_staff, methods=["GET"], response_model=list[StaffOut])
teachers_router.add_api_route("/{staff_id}", get_staff, methods=["GET"], response_model=StaffOut)

