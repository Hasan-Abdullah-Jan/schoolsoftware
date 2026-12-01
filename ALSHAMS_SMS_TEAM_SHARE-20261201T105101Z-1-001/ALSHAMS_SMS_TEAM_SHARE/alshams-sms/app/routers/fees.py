import calendar
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload, selectinload
from sqlalchemy import or_

from app.core.database import get_db
from app.core.deps import require_branch_scope, get_current_user
from app.models.branch import Branch
from app.models.student import Student, StudentStatus
from app.models.fee import FeeStructure, FeeInvoice, FeeInvoiceItem, FeePayment, InvoiceStatus
from app.models.settings import SchoolProfile
from app.models.transport import StudentTransport
from app.models.user import User
from app.core.timeutil import local_str
from app.schemas.fee import (
    FeeStructureCreate,
    FeeStructureOut,
    InvoiceGenerateRequest,
    FeeInvoiceOut,
    FeePaymentCreate,
)

router = APIRouter(prefix="/fees", tags=["fees"])

FEE_MANAGER_ROLES = {"super_admin", "branch_admin"}
DUPLICATE_PAYMENT_WINDOW_SECONDS = 20


def _require_fee_manager(current_user: User):
    if current_user.role.name not in FEE_MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only branch/super admin can manage fees")


def _to_invoice_out(inv: FeeInvoice) -> FeeInvoiceOut:
    student = inv.student
    student_name = f"{student.first_name} {student.last_name or ''}".strip() if student else "Unknown"
    adm_no = student.admission_no if student else ""
    cls_name = student.school_class.name if student and student.school_class else ""
    if student and student.section:
        cls_name = f"{cls_name} - {student.section.name}"

    # Auto detect overdue if today > due_date and unpaid/partial
    status = inv.status
    if inv.due_date and date.today() > inv.due_date and status in (InvoiceStatus.unpaid, InvoiceStatus.partial):
        status = InvoiceStatus.overdue

    return FeeInvoiceOut(
        id=inv.id,
        student_id=inv.student_id,
        branch_id=inv.branch_id,
        challan_no=inv.challan_no or f"{inv.year}-{inv.month:02d}-{inv.student_id}",
        month=inv.month,
        year=inv.year,
        due_date=inv.due_date,
        total_amount=inv.total_amount,
        concession_amount=inv.concession_amount or Decimal("0.00"),
        concession_reason=inv.concession_reason,
        fine_amount=inv.fine_amount or Decimal("0.00"),
        amount_paid=inv.amount_paid,
        status=status,
        created_at=inv.created_at,
        items=[{"id": it.id, "description": it.description, "amount": it.amount} for it in inv.items],
        payments=[
            {
                "id": p.id,
                "amount": p.amount,
                "method": p.method,
                "reference_no": p.reference_no,
                "received_by": p.received_by,
                "paid_at": p.paid_at,
            }
            for p in inv.payments
        ],
        student_name=student_name,
        admission_no=adm_no,
        class_name=cls_name,
    )


@router.post("/structures", response_model=FeeStructureOut)
def create_fee_structure(
    payload: FeeStructureCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_fee_manager(current_user)
    if branch_id is not None and payload.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Cannot create fee structure outside your branch")

    structure = FeeStructure(**payload.model_dump())
    db.add(structure)
    db.commit()
    db.refresh(structure)
    return structure


@router.get("/structures", response_model=list[FeeStructureOut])
def list_fee_structures(
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    query = db.query(FeeStructure)
    if branch_id is not None:
        query = query.filter(FeeStructure.branch_id == branch_id)
    return query.all()


@router.delete("/structures/{structure_id}")
def delete_fee_structure(
    structure_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_fee_manager(current_user)
    structure = db.query(FeeStructure).filter(FeeStructure.id == structure_id).first()
    if not structure:
        raise HTTPException(status_code=404, detail="Fee structure not found")
    if branch_id is not None and structure.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    structure.is_active = False
    db.commit()
    return {"ok": True, "message": "Fee structure deactivated"}


@router.post("/invoices/generate", response_model=list[FeeInvoiceOut])
def generate_invoices(
    payload: InvoiceGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
    student_id: int | None = None,
):
    _require_fee_manager(current_user)
    if branch_id is not None and payload.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Cannot generate invoices outside your branch")

    branch = db.query(Branch).filter(Branch.id == payload.branch_id).first()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    if not (1 <= payload.month <= 12):
        raise HTTPException(status_code=400, detail="Month must be between 1 and 12")

    students_query = db.query(Student).filter(
        Student.branch_id == payload.branch_id,
        Student.status == StudentStatus.active,
    )
    if student_id is not None:
        students_query = students_query.filter(Student.id == student_id)
    elif payload.class_id is not None:
        students_query = students_query.filter(Student.class_id == payload.class_id)

    students = students_query.all()
    if not students:
        return []

    structures = db.query(FeeStructure).filter(
        FeeStructure.branch_id == payload.branch_id,
        FeeStructure.is_active.is_(True),
    ).all()

    # Due date: the 10th of the billing month — but never already in the past, or every
    # voucher made after the 10th would show "Overdue" the moment it is printed.
    due_date = payload.due_date
    if not due_date:
        due_date = date(payload.year, payload.month, 10)
        if due_date < date.today():
            due_date = date.today() + timedelta(days=7)

    extra_names = None
    if payload.extra_fee_names is not None:
        extra_names = {n.strip().lower() for n in payload.extra_fee_names}

    # Bus route per student (only students on a route pay transport).
    student_ids = [s.id for s in students]
    routes_by_student = {
        a.student_id: a.route
        for a in db.query(StudentTransport)
        .options(joinedload(StudentTransport.route))
        .filter(StudentTransport.student_id.in_(student_ids))
        .all()
    }

    created = []
    for student in students:
        already_exists = db.query(FeeInvoice).filter(
            FeeInvoice.student_id == student.id,
            FeeInvoice.month == payload.month,
            FeeInvoice.year == payload.year,
        ).first()
        if already_exists:
            continue

        # The admission fee is a one-time charge (it is on the admission voucher), never part of a monthly voucher.
        applicable = [
            s for s in structures
            if (s.class_id is None or s.class_id == student.class_id) and "admission" not in s.name.lower()
        ]
        # A class-specific fee type replaces the "all classes" one with the same name.
        class_specific = {s.name.strip().lower() for s in applicable if s.class_id is not None}
        applicable = [s for s in applicable if s.class_id is not None or s.name.strip().lower() not in class_specific]

        route = routes_by_student.get(student.id)
        items_data = []
        has_tuition = has_transport = False
        for s in applicable:
            lname = s.name.lower()
            amt = s.amount
            if "tuition" in lname:
                has_tuition = True
                # A custom monthly fee on the student's profile overrides the class tuition.
                if student.monthly_fee and student.monthly_fee > 0:
                    amt = student.monthly_fee
            elif "transport" in lname or "bus" in lname or "van" in lname:
                # Only children who use school transport pay it; the route's fare wins if set.
                if route is None:
                    continue
                has_transport = True
                if route.fare and route.fare > 0:
                    amt = route.fare
            elif extra_names is not None and s.name.strip().lower() not in extra_names:
                continue  # extra fee type not chosen for this month (e.g. exam fee)
            items_data.append({"description": s.name, "amount": amt})

        if not has_tuition:
            tuition = student.monthly_fee if student.monthly_fee and student.monthly_fee > 0 else Decimal("5000.00")
            items_data.insert(0, {"description": "Monthly Tuition Fee", "amount": tuition})
        if route is not None and not has_transport and route.fare and route.fare > 0:
            items_data.append({"description": "Transport Fee", "amount": route.fare})

        # Calculate arrears from previous unpaid invoices
        prev_invoices = db.query(FeeInvoice).filter(
            FeeInvoice.student_id == student.id,
            FeeInvoice.status.in_([InvoiceStatus.unpaid, InvoiceStatus.partial, InvoiceStatus.overdue]),
            or_(FeeInvoice.year < payload.year, (FeeInvoice.year == payload.year) & (FeeInvoice.month < payload.month)),
        ).all()
        arrears = sum(
            (inv.total_amount - (inv.concession_amount or Decimal("0.00")) + (inv.fine_amount or Decimal("0.00")) - inv.amount_paid)
            for inv in prev_invoices
        )
        if arrears > 0:
            items_data.append({"description": "Previous Arrears (Carried Forward)", "amount": arrears})

        gross_amount = sum(it["amount"] for it in items_data)
        discount = student.monthly_discount or Decimal("0.00")
        if discount > gross_amount:
            discount = gross_amount

        challan_no = f"{payload.year}{payload.month:02d}-{student.admission_no.replace(' ', '')}"

        invoice = FeeInvoice(
            student_id=student.id,
            branch_id=student.branch_id,
            challan_no=challan_no,
            month=payload.month,
            year=payload.year,
            due_date=due_date,
            total_amount=gross_amount,
            concession_amount=discount,
            concession_reason="Standard Student Discount" if discount > 0 else None,
            fine_amount=Decimal("0.00"),
            amount_paid=Decimal("0.00"),
            status=InvoiceStatus.unpaid,
        )
        invoice.items = [FeeInvoiceItem(description=it["description"], amount=it["amount"]) for it in items_data]
        db.add(invoice)
        created.append(invoice)

    db.commit()
    for invoice in created:
        db.refresh(invoice)
    return [_to_invoice_out(inv) for inv in created]


@router.get("/admission-voucher/{student_id}")
def get_admission_voucher(
    student_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if branch_id is not None and student.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    school = db.query(SchoolProfile).first()
    structures = db.query(FeeStructure).filter(
        FeeStructure.branch_id == student.branch_id,
        FeeStructure.is_active.is_(True),
    ).all()

    # Only fee heads for every class, or for this student's class.
    structures = [s for s in structures if s.class_id is None or s.class_id == student.class_id]

    admission_fee = Decimal("0.00")
    other_charges = Decimal("0.00")
    class_tuition = Decimal("0.00")

    for s in structures:
        name_l = s.name.lower()
        if "admission" in name_l:
            admission_fee += s.amount
        elif "tuition" in name_l:
            class_tuition += s.amount
        else:
            other_charges += s.amount

    # A blank/0 personal fee means "use the class's normal tuition fee" — same rule as monthly vouchers.
    if student.monthly_fee and student.monthly_fee > 0:
        tuition_fee = student.monthly_fee
    elif class_tuition > 0:
        tuition_fee = class_tuition
    else:
        tuition_fee = Decimal("5000.00")

    if admission_fee == 0:
        admission_fee = Decimal("5000.00")

    discount = student.monthly_discount or Decimal("0.00")
    total_amount = max(Decimal("0.00"), admission_fee + tuition_fee + other_charges - discount)
    receipt_no = f"ADM-REC-{student.admission_no.replace(' ', '')}"

    cls_name = student.school_class.name if student.school_class else "N/A"
    sec_name = student.section.name if student.section else "A"

    return {
        "receipt_no": receipt_no,
        "school_name": school.school_name if school else "AlShams School System",
        "school_logo": school.logo_url if school else "/icon.png",
        "school_address": school.address if school else "Karachi, Pakistan",
        "school_phone": school.contact_phone if school else "",
        "bank_name": school.bank_name if school else "Meezan Bank",
        "bank_account_number": school.bank_account_number if school else "",
        "bank_iban": school.bank_iban if school else "",
        "currency_symbol": school.currency_symbol if school else "Rs.",
        "student_id": student.id,
        "student_name": f"{student.first_name} {student.last_name or ''}".strip(),
        "admission_no": student.admission_no,
        "father_name": student.father_name or (student.guardian.name if student.guardian else "N/A"),
        "father_cnic": student.father_cnic or "N/A",
        "phone": student.parent_phone or student.phone or "N/A",
        "class_name": f"{cls_name} ({sec_name})",
        "admission_date": student.admission_date.strftime("%d-%b-%Y") if student.admission_date else date.today().strftime("%d-%b-%Y"),
        "academic_session": student.academic_session or "2025-2026",
        "admission_fee": float(admission_fee),
        "tuition_fee": float(tuition_fee),
        "other_charges": float(other_charges),
        "discount": float(discount),
        "total_amount": float(total_amount),
        "amount_received": 0.0,
        "remaining_amount": float(total_amount),
        "payment_method": "Cash / Bank Deposit",
    }



@router.get("/invoices", response_model=list[FeeInvoiceOut])
def list_invoices(
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
    student_id: int | None = None,
    class_id: int | None = None,
    month: int | None = None,
    year: int | None = None,
    status: InvoiceStatus | None = None,
    search: str | None = None,
):
    query = (
        db.query(FeeInvoice)
        .join(Student)
        .options(
            joinedload(FeeInvoice.student).joinedload(Student.school_class),
            joinedload(FeeInvoice.student).joinedload(Student.section),
            selectinload(FeeInvoice.items),
            selectinload(FeeInvoice.payments),
        )
    )
    if branch_id is not None:
        query = query.filter(FeeInvoice.branch_id == branch_id)
    if student_id is not None:
        query = query.filter(FeeInvoice.student_id == student_id)
    if class_id is not None:
        query = query.filter(Student.class_id == class_id)
    if month is not None:
        query = query.filter(FeeInvoice.month == month)
    if year is not None:
        query = query.filter(FeeInvoice.year == year)
    if status is not None:
        if status == InvoiceStatus.overdue:
            query = query.filter(
                FeeInvoice.status.in_([InvoiceStatus.unpaid, InvoiceStatus.partial]),
                FeeInvoice.due_date < date.today(),
            )
        else:
            query = query.filter(FeeInvoice.status == status)

    if search:
        s = f"%{search.strip()}%"
        query = query.filter(
            or_(
                FeeInvoice.challan_no.ilike(s),
                Student.first_name.ilike(s),
                Student.last_name.ilike(s),
                Student.admission_no.ilike(s),
            )
        )

    invoices = query.order_by(FeeInvoice.year.desc(), FeeInvoice.month.desc(), FeeInvoice.id.desc()).all()
    return [_to_invoice_out(inv) for inv in invoices]


@router.get("/invoices/{invoice_id}", response_model=FeeInvoiceOut)
def get_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    invoice = db.query(FeeInvoice).filter(FeeInvoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="Voucher not found")
    if branch_id is not None and invoice.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")
    return _to_invoice_out(invoice)


@router.get("/invoices/{invoice_id}/voucher-print")
def get_voucher_print_data(
    invoice_id: int,
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    invoice = db.query(FeeInvoice).filter(FeeInvoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="Voucher not found")
    if branch_id is not None and invoice.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    student = invoice.student
    school = db.query(SchoolProfile).first()
    guardian = student.guardian if student else None
    father_name = student.father_name or (guardian.name if guardian else "")

    cls_name = student.school_class.name if student and student.school_class else "N/A"
    sec_name = student.section.name if student and student.section else "A"
    m_name = calendar.month_name[invoice.month] if 1 <= invoice.month <= 12 else str(invoice.month)

    payable = invoice.total_amount - (invoice.concession_amount or Decimal("0.00")) + (invoice.fine_amount or Decimal("0.00"))
    remaining = max(Decimal("0.00"), payable - invoice.amount_paid)

    return {
        "invoice_id": invoice.id,
        "voucher_no": invoice.challan_no or f"{invoice.year}-{invoice.month:02d}-{invoice.student_id}",
        "school_name": school.school_name if school else "AlShams School System",
        "school_tagline": school.tagline if school else "Admin Portal",
        "school_address": school.address if school else "Main Campus",
        "school_phone": school.contact_phone if school else "",
        "school_logo": school.logo_url if school else "/icon.png",
        "branch_name": invoice.branch.name if invoice.branch else "Main Branch",
        "student_name": f"{student.first_name} {student.last_name or ''}".strip(),
        "father_name": father_name,
        "admission_no": student.admission_no,
        "roll_no": student.roll_no or "",
        "class_name": f"{cls_name} ({sec_name})",
        "billing_month": f"{m_name} {invoice.year}",
        "due_date": invoice.due_date.strftime("%d-%b-%Y") if invoice.due_date else "N/A",
        "issue_date": invoice.created_at.strftime("%d-%b-%Y") if invoice.created_at else date.today().strftime("%d-%b-%Y"),
        "items": [{"description": it.description, "amount": float(it.amount)} for it in invoice.items],
        "total_gross": float(invoice.total_amount),
        "discount": float(invoice.concession_amount or 0),
        "fine": float(invoice.fine_amount or 0),
        "total_payable": float(payable),
        "amount_paid": float(invoice.amount_paid),
        "remaining_balance": float(remaining),
        "status": invoice.status.value.upper(),
        "currency": school.currency_symbol if school else "Rs.",
        "bank_name": school.bank_name if school else "Meezan Bank",
        "account_title": school.bank_account_title if school else "School Account",
        "account_no": school.bank_account_number if school else "0101-0102030405",
        "iban": school.bank_iban if school else "",
        "instructions": school.challan_instructions if school else "Please pay by due date to avoid late fine.",
    }


@router.post("/invoices/{invoice_id}/payments")
def record_payment(
    invoice_id: int,
    payload: FeePaymentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_fee_manager(current_user)
    invoice = db.query(FeeInvoice).filter(FeeInvoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="Voucher not found")
    if branch_id is not None and invoice.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    if payload.amount <= 0:
        raise HTTPException(status_code=400, detail="Payment amount must be positive")

    net_payable = invoice.total_amount - (invoice.concession_amount or Decimal("0.00")) + (invoice.fine_amount or Decimal("0.00"))
    remaining = net_payable - invoice.amount_paid
    if payload.amount > remaining:
        raise HTTPException(status_code=400, detail=f"Payment of {payload.amount} exceeds remaining balance of {remaining}")

    # Atomic "add to amount_paid only if it still fits". Two clicks/PCs paying the same voucher
    # at the same moment can't both pass the balance check above and overpay it: the second
    # UPDATE matches 0 rows once the first has committed.
    updated = (
        db.query(FeeInvoice)
        .filter(
            FeeInvoice.id == invoice.id,
            FeeInvoice.amount_paid + payload.amount <= net_payable + Decimal("0.005"),
        )
        .update({FeeInvoice.amount_paid: FeeInvoice.amount_paid + payload.amount}, synchronize_session=False)
    )
    if not updated:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="This voucher's balance just changed (another payment was recorded). Please refresh and check before paying again.",
        )

    # Double-click guard: the same amount on the same voucher within a few seconds is almost
    # certainly an accidental second submit (this check runs while holding the write lock taken
    # by the UPDATE above, so it sees a payment committed by a simultaneous request).
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=DUPLICATE_PAYMENT_WINDOW_SECONDS)
    duplicate = (
        db.query(FeePayment.id)
        .filter(
            FeePayment.invoice_id == invoice.id,
            FeePayment.amount == payload.amount,
            FeePayment.paid_at >= cutoff,
        )
        .first()
    )
    if duplicate:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="This exact payment was already recorded a moment ago, so it was not saved twice. Refresh to see it.",
        )

    payment = FeePayment(
        invoice_id=invoice.id,
        amount=payload.amount,
        method=payload.method,
        reference_no=payload.reference_no,
        received_by=current_user.id,
    )
    db.add(payment)
    db.flush()

    db.refresh(invoice)
    if invoice.amount_paid >= net_payable:
        invoice.status = InvoiceStatus.paid
    elif invoice.amount_paid > 0:
        invoice.status = InvoiceStatus.partial
    else:
        invoice.status = InvoiceStatus.unpaid

    db.commit()
    db.refresh(invoice)
    db.refresh(payment)

    receipt_no = f"RCP-{payment.id:05d}"
    return {
        "invoice": _to_invoice_out(invoice),
        "receipt": {
            "receipt_no": receipt_no,
            "payment_id": payment.id,
            "amount_paid": float(payment.amount),
            "payment_date": payment.paid_at.strftime("%d-%b-%Y %I:%M %p") if payment.paid_at else date.today().strftime("%d-%b-%Y"),
            "method": payment.method,
            "remarks": payment.reference_no,
            "remaining_balance": float(max(Decimal("0.00"), net_payable - invoice.amount_paid)),
            "student_name": f"{invoice.student.first_name} {invoice.student.last_name or ''}".strip(),
            "admission_no": invoice.student.admission_no,
            "voucher_no": invoice.challan_no,
        },
    }


@router.get("/payments/{payment_id}/receipt")
def get_payment_receipt(
    payment_id: int,
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    payment = db.query(FeePayment).filter(FeePayment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment record not found")

    invoice = payment.invoice
    if branch_id is not None and invoice.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    student = invoice.student
    school = db.query(SchoolProfile).first()

    net_payable = invoice.total_amount - (invoice.concession_amount or Decimal("0.00")) + (invoice.fine_amount or Decimal("0.00"))
    remaining = max(Decimal("0.00"), net_payable - invoice.amount_paid)

    return {
        "receipt_no": f"RCP-{payment.id:05d}",
        "payment_date": local_str(payment.paid_at),
        "school_name": school.school_name if school else "AlShams School System",
        "school_phone": school.contact_phone if school else "",
        "school_address": school.address if school else "",
        "currency": school.currency_symbol if school else "Rs.",
        "student_name": f"{student.first_name} {student.last_name or ''}".strip(),
        "father_name": student.father_name or (student.guardian.name if student.guardian else ""),
        "admission_no": student.admission_no,
        "class_name": student.school_class.name if student.school_class else "",
        "voucher_no": invoice.challan_no,
        "billing_period": f"{calendar.month_name[invoice.month]} {invoice.year}",
        "amount_paid": float(payment.amount),
        "payment_method": payment.method.upper(),
        "remarks": payment.reference_no or "",
        "total_voucher_amount": float(net_payable),
        "total_paid_to_date": float(invoice.amount_paid),
        "remaining_balance": float(remaining),
        "received_by": payment.received_by,
    }


@router.post("/invoices/{invoice_id}/cancel")
def cancel_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_fee_manager(current_user)
    invoice = db.query(FeeInvoice).filter(FeeInvoice.id == invoice_id).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="Voucher not found")
    if branch_id is not None and invoice.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")
    if invoice.amount_paid > 0:
        raise HTTPException(status_code=400, detail="Cannot cancel a voucher with recorded payments")

    invoice.status = InvoiceStatus.cancelled
    db.commit()
    return {"ok": True, "message": "Voucher cancelled successfully"}
