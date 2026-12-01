import calendar
import uuid
import shutil
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Form
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_, func

from app.core.database import get_db
from app.core.deps import require_branch_scope, get_current_user
from app.models.academics import SchoolClass, Section
from app.models.branch import Branch
from app.models.guardian import Guardian
from app.models.student import Student, StudentStatus, StudentDocument, CertificateRecord
from app.models.transfer import StudentTransfer
from app.models.fee import FeeInvoice, FeePayment, InvoiceStatus
from app.models.user import User
from app.schemas.student import (
    StudentCreate,
    StudentUpdate,
    StudentOut,
    StudentProfileOut,
    StudentFeeHistoryItem,
    StudentTransferRequest,
    StudentTransferOut,
    StudentDocumentOut,
    CertificateOut,
    CertificateCreateIn,
)

from app.models.settings import SchoolProfile
from app.core.timeutil import local_str, local_date, to_local

router = APIRouter(prefix="/students", tags=["students"])

UPLOAD_DOCS_DIR = Path(__file__).resolve().parent.parent / "static" / "uploads" / "documents"
UPLOAD_PHOTOS_DIR = Path(__file__).resolve().parent.parent / "static" / "uploads" / "photos"
UPLOAD_DOCS_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_PHOTOS_DIR.mkdir(parents=True, exist_ok=True)

STUDENT_MANAGER_ROLES = {"super_admin", "branch_admin"}



def _require_manager(current_user: User):
    if current_user.role.name not in STUDENT_MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only branch/super admin can manage students")


def _calculate_student_balance(db: Session, student_id: int) -> tuple[Decimal, Decimal, Decimal]:
    invoices = db.query(FeeInvoice).filter(FeeInvoice.student_id == student_id, FeeInvoice.status != InvoiceStatus.cancelled).all()
    total_inv = sum(inv.total_amount - (inv.concession_amount or Decimal("0.00")) + (inv.fine_amount or Decimal("0.00")) for inv in invoices)
    total_pd = sum(inv.amount_paid for inv in invoices)
    balance = total_inv - total_pd
    return total_inv, total_pd, max(Decimal("0.00"), balance)


def _bulk_balances(db: Session, student_ids: list[int]) -> dict[int, Decimal]:
    """Outstanding balance for many students in ONE query (instead of one query per student)."""
    if not student_ids:
        return {}
    net = (
        FeeInvoice.total_amount
        - func.coalesce(FeeInvoice.concession_amount, 0)
        + func.coalesce(FeeInvoice.fine_amount, 0)
        - FeeInvoice.amount_paid
    )
    rows = (
        db.query(FeeInvoice.student_id, func.sum(net))
        .filter(FeeInvoice.status != InvoiceStatus.cancelled)
        .group_by(FeeInvoice.student_id)
        .all()
    )
    wanted = set(student_ids)
    return {
        sid: max(Decimal("0.00"), Decimal(str(total or 0))).quantize(Decimal("0.01"))
        for sid, total in rows
        if sid in wanted
    }


def _to_out(student: Student, db: Session | None = None, balances: dict[int, Decimal] | None = None) -> StudentOut:
    guardian = student.guardian
    father_name = student.father_name or (guardian.name if guardian else None)
    phone = student.phone or (guardian.phone if guardian else None)
    parent_phone = student.parent_phone or (guardian.phone if guardian else None)
    address = student.address or (guardian.address if guardian else None)

    class_name = student.school_class.name if student.school_class else None
    section_name = student.section.name if student.section else None

    balance = Decimal("0.00")
    if balances is not None:
        balance = balances.get(student.id, Decimal("0.00"))
    elif db:
        _, _, balance = _calculate_student_balance(db, student.id)

    age = None
    if student.dob:
        today = date.today()
        age = today.year - student.dob.year - ((today.month, today.day) < (student.dob.month, student.dob.day))

    return StudentOut(
        id=student.id,
        branch_id=student.branch_id,
        admission_no=student.admission_no,
        roll_no=student.roll_no,
        first_name=student.first_name,
        last_name=student.last_name,
        father_name=father_name,
        mother_name=student.mother_name,
        dob=student.dob,
        age=age,
        gender=student.gender,
        b_form_no=student.b_form_no,
        father_cnic=student.father_cnic,
        class_id=student.class_id,
        section_id=student.section_id,
        guardian_id=student.guardian_id,
        admission_date=student.admission_date,
        academic_session=student.academic_session,
        phone=phone,
        parent_phone=parent_phone,
        whatsapp_no=student.whatsapp_no,
        email=student.email,
        address=address,
        previous_school=student.previous_school,
        previous_class=student.previous_class,
        previous_academic_record=student.previous_academic_record,
        monthly_fee=student.monthly_fee,
        monthly_discount=student.monthly_discount or Decimal("0.00"),
        status=student.status,
        photo_url=student.photo_url,
        qr_code_id=student.qr_code_id,
        class_name=class_name,
        section_name=section_name,
        outstanding_balance=balance,
    )



@router.get("", response_model=list[StudentOut])
def list_students(
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
    search: str | None = None,
    class_id: int | None = None,
    status: StudentStatus | None = None,
):
    query = db.query(Student)
    if branch_id is not None:
        query = query.filter(Student.branch_id == branch_id)
    if class_id is not None:
        query = query.filter(Student.class_id == class_id)
    if status is not None:
        query = query.filter(Student.status == status)

    if search:
        s = f"%{search.strip()}%"
        query = query.outerjoin(SchoolClass, Student.class_id == SchoolClass.id).filter(
            or_(
                Student.first_name.ilike(s),
                Student.last_name.ilike(s),
                Student.father_name.ilike(s),
                Student.mother_name.ilike(s),
                Student.b_form_no.ilike(s),
                Student.father_cnic.ilike(s),
                Student.admission_no.ilike(s),
                Student.roll_no.ilike(s),
                Student.phone.ilike(s),
                Student.parent_phone.ilike(s),
                Student.whatsapp_no.ilike(s),
                SchoolClass.name.ilike(s),
            )
        )

    students = (
        query.options(
            joinedload(Student.guardian),
            joinedload(Student.school_class),
            joinedload(Student.section),
        )
        .order_by(Student.admission_no.asc())
        .all()
    )
    balances = _bulk_balances(db, [st.id for st in students])
    return [_to_out(st, db, balances) for st in students]


@router.get("/{student_id}/id-card")
def get_student_id_card_data(
    student_id: int,
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if branch_id is not None and student.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    school = db.query(SchoolProfile).first()
    cls_name = student.school_class.name if student.school_class else "N/A"
    sec_name = student.section.name if student.section else "A"
    guardian = student.guardian
    emergency_phone = student.parent_phone or student.phone or (guardian.phone if guardian else "")

    return {
        "school_name": school.school_name if school else "AlShams School System",
        "school_logo": school.logo_url if school else "/icon.png",
        "school_phone": school.contact_phone if school else "",
        "session": student.academic_session or (school.current_session if school else "2025-2026"),
        "student_name": f"{student.first_name} {student.last_name or ''}".strip(),
        "father_name": student.father_name or (guardian.name if guardian else ""),
        "admission_no": student.admission_no,
        "roll_no": student.roll_no or "N/A",
        "class_name": f"{cls_name} ({sec_name})",
        "dob": student.dob.strftime("%d-%b-%Y") if student.dob else "N/A",
        "emergency_contact": emergency_phone,
        "address": student.address or (guardian.address if guardian else ""),
        "qr_data": f"ALSHAMS:{student.admission_no}:{student.first_name}:{cls_name}",
        "photo_url": student.photo_url or "",
    }


@router.post("", response_model=StudentOut)
def create_student(
    payload: StudentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    if branch_id is not None and payload.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Cannot create student outside your branch")

    # Auto-generate admission number if not provided
    if not payload.admission_no or not payload.admission_no.strip():
        cur_year = date.today().year
        count = db.query(Student).filter(Student.admission_no.like(f"ADM-{cur_year}-%")).count() + 1
        admission_no = f"ADM-{cur_year}-{count:04d}"
        while db.query(Student).filter(Student.admission_no == admission_no).first():
            count += 1
            admission_no = f"ADM-{cur_year}-{count:04d}"
    else:
        admission_no = payload.admission_no.strip()
        existing = db.query(Student).filter(Student.admission_no == admission_no).first()
        if existing:
            raise HTTPException(status_code=400, detail=f"Admission number {admission_no} already exists")

    guardian_id = payload.guardian_id
    if guardian_id is None and (payload.father_name or payload.parent_phone or payload.address):
        guardian = Guardian(
            name=payload.father_name or "Parent",
            phone=payload.parent_phone or payload.phone,
            address=payload.address,
        )
        db.add(guardian)
        db.flush()
        guardian_id = guardian.id

    student = Student(
        branch_id=payload.branch_id,
        admission_no=admission_no,
        roll_no=payload.roll_no.strip() if payload.roll_no else None,
        first_name=payload.first_name.strip(),
        last_name=payload.last_name.strip() if payload.last_name else None,
        father_name=payload.father_name.strip() if payload.father_name else None,
        mother_name=payload.mother_name.strip() if payload.mother_name else None,
        dob=payload.dob,
        gender=payload.gender,
        b_form_no=payload.b_form_no.strip() if payload.b_form_no else None,
        father_cnic=payload.father_cnic.strip() if payload.father_cnic else None,
        class_id=payload.class_id,
        section_id=payload.section_id,
        guardian_id=guardian_id,
        admission_date=payload.admission_date or date.today(),
        academic_session=payload.academic_session or "2025-2026",
        phone=payload.phone,
        parent_phone=payload.parent_phone,
        whatsapp_no=payload.whatsapp_no,
        email=payload.email,
        address=payload.address,
        previous_school=payload.previous_school,
        previous_class=payload.previous_class,
        previous_academic_record=payload.previous_academic_record,
        monthly_fee=payload.monthly_fee,
        monthly_discount=payload.monthly_discount or Decimal("0.00"),
        status=payload.status,
        photo_url=payload.photo_url,
        qr_code_id=str(uuid.uuid4()),
    )
    db.add(student)
    db.commit()
    db.refresh(student)
    return _to_out(student, db)


@router.get("/{student_id}", response_model=StudentOut)
def get_student(
    student_id: int,
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if branch_id is not None and student.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")
    return _to_out(student, db)


@router.get("/{student_id}/profile", response_model=StudentProfileOut)
def get_student_profile(
    student_id: int,
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if branch_id is not None and student.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    invoices = (
        db.query(FeeInvoice)
        .filter(FeeInvoice.student_id == student_id)
        .order_by(FeeInvoice.year.desc(), FeeInvoice.month.desc())
        .all()
    )

    fee_history: list[StudentFeeHistoryItem] = []
    total_inv = Decimal("0.00")
    total_pd = Decimal("0.00")
    recent_payments: list[dict] = []

    for inv in invoices:
        net_amount = inv.total_amount - (inv.concession_amount or Decimal("0.00")) + (inv.fine_amount or Decimal("0.00"))
        if inv.status == InvoiceStatus.cancelled:
            bal = Decimal("0.00")
        else:
            bal = max(Decimal("0.00"), net_amount - inv.amount_paid)
            total_inv += net_amount
            total_pd += inv.amount_paid
        m_name = calendar.month_name[inv.month] if 1 <= inv.month <= 12 else str(inv.month)

        fee_history.append(
            StudentFeeHistoryItem(
                voucher_id=inv.id,
                voucher_no=inv.challan_no or f"{inv.year}-{inv.month:02d}-{inv.student_id}",
                month=inv.month,
                month_name=m_name,
                year=inv.year,
                amount=net_amount,
                paid=inv.amount_paid,
                balance=bal,
                status=inv.status.value,
                due_date=inv.due_date,
            )
        )

        for p in inv.payments:
            recent_payments.append({
                "id": p.id,
                "amount": float(p.amount),
                "method": p.method,
                "reference_no": p.reference_no,
                "paid_at": to_local(p.paid_at).isoformat() if p.paid_at else None,
                "voucher_no": inv.challan_no,
            })

    balance = max(Decimal("0.00"), total_inv - total_pd)

    docs = [
        StudentDocumentOut(
            id=d.id,
            student_id=d.student_id,
            document_type=d.document_type,
            title=d.title,
            file_path=d.file_path,
            file_name=d.file_name,
            uploaded_at=d.uploaded_at,
        )
        for d in (student.documents or [])
    ]

    certs = [
        CertificateOut(
            id=c.id,
            branch_id=c.branch_id,
            student_id=c.student_id,
            certificate_type=c.certificate_type,
            certificate_no=c.certificate_no,
            issue_date=c.issue_date,
            leaving_date=c.leaving_date,
            reason=c.reason,
            conduct=c.conduct,
            remarks=c.remarks,
            created_at=c.created_at,
        )
        for c in (student.certificates or [])
    ]

    return StudentProfileOut(
        student=_to_out(student, db),
        total_invoiced=total_inv,
        total_paid=total_pd,
        outstanding_balance=balance,
        fee_history=fee_history,
        recent_payments=recent_payments[:15],
        documents=docs,
        certificates=certs,
    )



@router.put("/{student_id}", response_model=StudentOut)
def update_student(
    student_id: int,
    payload: StudentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if branch_id is not None and student.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    data = payload.model_dump(exclude_unset=True)
    for field, val in data.items():
        setattr(student, field, val)

    # Sync guardian if father_name or parent_phone updated
    if student.guardian:
        if "father_name" in data and data["father_name"]:
            student.guardian.name = data["father_name"]
        if "parent_phone" in data and data["parent_phone"]:
            student.guardian.phone = data["parent_phone"]
        if "address" in data and data["address"]:
            student.guardian.address = data["address"]

    db.commit()
    db.refresh(student)
    return _to_out(student, db)


@router.delete("/{student_id}")
def delete_student(
    student_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if branch_id is not None and student.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    # If student has fee invoices, mark as left rather than hard deleting to preserve audit trails
    has_invoices = db.query(FeeInvoice).filter(FeeInvoice.student_id == student_id).first()
    if has_invoices:
        student.status = StudentStatus.left
        db.commit()
        return {"ok": True, "message": "Student has fee records; marked as Left School"}

    db.delete(student)
    db.commit()
    return {"ok": True, "message": "Student deleted successfully"}


@router.post("/{student_id}/transfer", response_model=StudentTransferOut)
def transfer_student(
    student_id: int,
    payload: StudentTransferRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if branch_id is not None and student.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    to_branch = db.query(Branch).filter(Branch.id == payload.to_branch_id).first()
    if not to_branch:
        raise HTTPException(status_code=404, detail="Destination branch not found")

    if payload.to_branch_id == student.branch_id:
        raise HTTPException(status_code=400, detail="Student is already in this branch")

    transfer = StudentTransfer(
        student_id=student.id,
        from_branch_id=student.branch_id,
        to_branch_id=payload.to_branch_id,
        transferred_by=current_user.id,
        reason=payload.reason,
    )
    db.add(transfer)

    student.branch_id = payload.to_branch_id
    student.class_id = None
    student.section_id = None

    db.commit()
    db.refresh(transfer)
    return transfer


@router.post("/{student_id}/documents", response_model=StudentDocumentOut)
def upload_student_document(
    student_id: int,
    document_type: str = Form("other"),
    title: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if branch_id is not None and student.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    ext = Path(file.filename or "doc.pdf").suffix.lower()
    unique_filename = f"std_{student_id}_{uuid.uuid4().hex[:8]}{ext}"
    dest_path = UPLOAD_DOCS_DIR / unique_filename
    with open(dest_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    doc_record = StudentDocument(
        student_id=student_id,
        document_type=document_type,
        title=title,
        file_path=f"/uploads/documents/{unique_filename}",
        file_name=file.filename or unique_filename,
    )
    db.add(doc_record)
    db.commit()
    db.refresh(doc_record)
    return doc_record


@router.get("/{student_id}/documents", response_model=list[StudentDocumentOut])
def list_student_documents(
    student_id: int,
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if branch_id is not None and student.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")
    return db.query(StudentDocument).filter(StudentDocument.student_id == student_id).order_by(StudentDocument.uploaded_at.desc()).all()


@router.get("/{student_id}/certificates", response_model=list[CertificateOut])
def list_student_certificates(
    student_id: int,
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if branch_id is not None and student.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")
    return db.query(CertificateRecord).filter(CertificateRecord.student_id == student_id).order_by(CertificateRecord.created_at.desc()).all()


@router.delete("/{student_id}/documents/{document_id}")
def delete_student_document(
    student_id: int,
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    doc = db.query(StudentDocument).filter(StudentDocument.id == document_id, StudentDocument.student_id == student_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    try:
        fpath = Path(__file__).resolve().parent.parent / "static" / doc.file_path.lstrip("/")
        if fpath.exists():
            fpath.unlink()
    except Exception:
        pass
    db.delete(doc)
    db.commit()
    return {"ok": True, "deleted_id": document_id}


@router.post("/{student_id}/photo")
def upload_student_photo(
    student_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if branch_id is not None and student.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    ext = Path(file.filename or "photo.jpg").suffix.lower()
    unique_filename = f"std_photo_{student_id}_{uuid.uuid4().hex[:8]}{ext}"
    dest_path = UPLOAD_PHOTOS_DIR / unique_filename
    with open(dest_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    student.photo_url = f"/uploads/photos/{unique_filename}"
    db.commit()
    return {"ok": True, "photo_url": student.photo_url}


@router.post("/{student_id}/certificates", response_model=CertificateOut)
def issue_certificate(
    student_id: int,
    payload: CertificateCreateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if branch_id is not None and student.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    count = db.query(CertificateRecord).filter(CertificateRecord.branch_id == student.branch_id).count() + 1
    code_map = {"school_leaving": "SLC", "character": "CC", "transfer": "TC"}
    code = code_map.get(payload.certificate_type, "CERT")
    cert_no = f"{code}-{date.today().year}-{count:04d}"

    cert = CertificateRecord(
        branch_id=student.branch_id,
        student_id=student.id,
        certificate_type=payload.certificate_type,
        certificate_no=cert_no,
        issue_date=date.today(),
        leaving_date=payload.leaving_date or date.today(),
        reason=payload.reason,
        conduct=payload.conduct,
        remarks=payload.remarks,
        issued_by=current_user.id,
    )

    # Automatically update student status if leaving/transferring
    if payload.certificate_type == "school_leaving":
        student.status = StudentStatus.left
    elif payload.certificate_type == "transfer":
        student.status = StudentStatus.transferred

    db.add(cert)
    db.commit()
    db.refresh(cert)
    return cert


@router.get("/{student_id}/certificates/{certificate_id}/print")
def get_printable_certificate(
    student_id: int,
    certificate_id: int,
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    cert = db.query(CertificateRecord).filter(CertificateRecord.id == certificate_id, CertificateRecord.student_id == student_id).first()
    if not cert:
        raise HTTPException(status_code=404, detail="Certificate not found")
    student = cert.student
    school = db.query(SchoolProfile).first()
    return {
        "certificate_no": cert.certificate_no,
        "certificate_type": cert.certificate_type,
        "issue_date": cert.issue_date.strftime("%d-%b-%Y"),
        "leaving_date": cert.leaving_date.strftime("%d-%b-%Y") if cert.leaving_date else "N/A",
        "reason": cert.reason or "Completion of studies / Relocation",
        "conduct": cert.conduct or "Good",
        "remarks": cert.remarks or "N/A",
        "student_name": f"{student.first_name} {student.last_name or ''}".strip(),
        "father_name": student.father_name or (student.guardian.name if student.guardian else "N/A"),
        "admission_no": student.admission_no,
        "roll_no": student.roll_no or "N/A",
        "b_form_no": student.b_form_no or "N/A",
        "dob": student.dob.strftime("%d-%b-%Y") if student.dob else "N/A",
        "class_name": student.school_class.name if student.school_class else "N/A",
        "school_name": school.school_name if school else "AlShams School System",
        "school_address": school.address if school else "Karachi, Pakistan",
        "school_phone": school.contact_phone if school else "",
        "school_logo": school.logo_url if school else "/icon.png",
    }

