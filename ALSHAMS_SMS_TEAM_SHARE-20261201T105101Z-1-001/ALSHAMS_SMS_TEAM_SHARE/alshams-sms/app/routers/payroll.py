from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_branch_scope, get_current_user
from app.models.payroll import SalaryStructure, PayrollSlip, PayrollStatus
from app.models.staff import Staff
from app.models.user import User
from app.schemas.payroll import (
    SalaryStructureSet,
    SalaryStructureOut,
    PayrollGenerateIn,
    PayrollMarkPaidIn,
    PayrollSlipOut,
)

router = APIRouter(prefix="/payroll", tags=["payroll"])

PAYROLL_MANAGER_ROLES = {"super_admin", "branch_admin"}


def _require_manager(current_user: User):
    if current_user.role.name not in PAYROLL_MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only branch/super admin can manage payroll")


def _staff_name(staff: Staff | None) -> str | None:
    if not staff:
        return None
    return f"{staff.first_name} {staff.last_name or ''}".strip()


def _structure_to_out(s: SalaryStructure) -> SalaryStructureOut:
    return SalaryStructureOut(
        id=s.id,
        staff_id=s.staff_id,
        staff_name=_staff_name(s.staff),
        basic_salary=s.basic_salary,
        medical_allowance=s.medical_allowance or 0,
        transport_allowance=s.transport_allowance or 0,
        other_allowances=s.other_allowances or 0,
        tax_deduction=s.tax_deduction or 0,
        other_deductions=s.other_deductions or 0,
    )


def _slip_to_out(slip: PayrollSlip) -> PayrollSlipOut:
    return PayrollSlipOut(
        id=slip.id,
        staff_id=slip.staff_id,
        staff_name=_staff_name(slip.staff),
        branch_id=slip.branch_id,
        month=slip.month,
        year=slip.year,
        basic_salary=slip.basic_salary,
        total_allowances=slip.total_allowances or 0,
        total_deductions=slip.total_deductions or 0,
        net_salary=slip.net_salary,
        status=slip.status,
        payment_date=slip.payment_date,
        payment_method=slip.payment_method,
        remarks=slip.remarks,
        created_at=slip.created_at,
    )


@router.get("/salary-structures", response_model=list[SalaryStructureOut])
def list_salary_structures(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    query = db.query(SalaryStructure).join(Staff)
    if branch_id is not None:
        query = query.filter(Staff.branch_id == branch_id)
    return [_structure_to_out(s) for s in query.all()]


@router.put("/salary-structures", response_model=SalaryStructureOut)
def set_salary_structure(
    payload: SalaryStructureSet,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    staff = db.query(Staff).filter(Staff.id == payload.staff_id).first()
    if not staff:
        raise HTTPException(status_code=404, detail="Staff not found")
    if branch_id is not None and staff.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    structure = db.query(SalaryStructure).filter(SalaryStructure.staff_id == payload.staff_id).first()
    if not structure:
        structure = SalaryStructure(staff_id=payload.staff_id)
        db.add(structure)

    data = payload.model_dump(exclude={"staff_id"})
    for field, value in data.items():
        setattr(structure, field, value)

    db.commit()
    db.refresh(structure)
    return _structure_to_out(structure)


@router.get("/slips", response_model=list[PayrollSlipOut])
def list_payroll_slips(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
    month: int | None = None,
    year: int | None = None,
):
    _require_manager(current_user)
    query = db.query(PayrollSlip)
    if branch_id is not None:
        query = query.filter(PayrollSlip.branch_id == branch_id)
    if month is not None:
        query = query.filter(PayrollSlip.month == month)
    if year is not None:
        query = query.filter(PayrollSlip.year == year)
    slips = query.order_by(PayrollSlip.year.desc(), PayrollSlip.month.desc()).all()
    return [_slip_to_out(s) for s in slips]


@router.post("/generate", response_model=list[PayrollSlipOut])
def generate_payroll(
    payload: PayrollGenerateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    if branch_id is not None and payload.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Cannot generate payroll outside your branch")

    staff_members = (
        db.query(Staff)
        .filter(Staff.branch_id == payload.branch_id, Staff.status == "active")
        .all()
    )

    generated: list[PayrollSlip] = []
    for staff in staff_members:
        existing = (
            db.query(PayrollSlip)
            .filter(
                PayrollSlip.staff_id == staff.id,
                PayrollSlip.month == payload.month,
                PayrollSlip.year == payload.year,
            )
            .first()
        )
        if existing:
            continue

        structure = db.query(SalaryStructure).filter(SalaryStructure.staff_id == staff.id).first()
        if not structure:
            continue

        allowances = (structure.medical_allowance or 0) + (structure.transport_allowance or 0) + (structure.other_allowances or 0)
        deductions = (structure.tax_deduction or 0) + (structure.other_deductions or 0)
        net = structure.basic_salary + allowances - deductions

        slip = PayrollSlip(
            staff_id=staff.id,
            branch_id=payload.branch_id,
            month=payload.month,
            year=payload.year,
            basic_salary=structure.basic_salary,
            total_allowances=allowances,
            total_deductions=deductions,
            net_salary=net,
            status=PayrollStatus.unpaid,
        )
        db.add(slip)
        generated.append(slip)

    db.commit()
    for slip in generated:
        db.refresh(slip)
    return [_slip_to_out(s) for s in generated]


@router.post("/slips/{slip_id}/mark-paid", response_model=PayrollSlipOut)
def mark_slip_paid(
    slip_id: int,
    payload: PayrollMarkPaidIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    slip = db.query(PayrollSlip).filter(PayrollSlip.id == slip_id).first()
    if not slip:
        raise HTTPException(status_code=404, detail="Payroll slip not found")
    if branch_id is not None and slip.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    from datetime import date as _date
    slip.status = PayrollStatus.paid
    slip.payment_date = payload.payment_date or _date.today()
    slip.payment_method = payload.payment_method
    slip.remarks = payload.remarks

    db.commit()
    db.refresh(slip)
    return _slip_to_out(slip)
