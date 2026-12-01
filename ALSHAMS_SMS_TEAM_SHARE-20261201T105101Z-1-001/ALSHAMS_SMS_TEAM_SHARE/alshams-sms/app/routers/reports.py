import csv
import io
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, desc

from app.core.database import get_db
from app.core.deps import require_branch_scope, get_current_user
from app.models.academics import SchoolClass
from app.models.student import Student, StudentStatus
from app.models.staff import Staff
from app.models.fee import FeeInvoice, FeePayment, InvoiceStatus
from app.models.settings import SchoolProfile
from app.models.user import User
from app.core.timeutil import local_str, local_date, to_local

router = APIRouter(prefix="/reports", tags=["reports"])

REPORT_VIEWER_ROLES = {"super_admin", "branch_admin"}


def _require_viewer(current_user: User):
    if current_user.role.name not in REPORT_VIEWER_ROLES:
        raise HTTPException(status_code=403, detail="Only branch/super admin can view reports")


@router.get("/dashboard-stats")
def get_dashboard_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_viewer(current_user)
    today = date.today()
    curr_month = today.month
    curr_year = today.year

    # Students counts
    stu_q = db.query(Student)
    if branch_id is not None:
        stu_q = stu_q.filter(Student.branch_id == branch_id)
    total_students = stu_q.count()
    active_students = stu_q.filter(Student.status == StudentStatus.active).count()

    # Teachers count
    tch_q = db.query(Staff).filter(Staff.status == "active")
    if branch_id is not None:
        tch_q = tch_q.filter(Staff.branch_id == branch_id)
    total_teachers = tch_q.count()

    # Invoices in current month
    inv_q = db.query(FeeInvoice).filter(FeeInvoice.month == curr_month, FeeInvoice.year == curr_year)
    if branch_id is not None:
        inv_q = inv_q.filter(FeeInvoice.branch_id == branch_id)
    current_month_invoices = inv_q.all()

    # Current month collection (payments made in current month)
    pay_q = db.query(FeePayment).join(FeeInvoice)
    if branch_id is not None:
        pay_q = pay_q.filter(FeeInvoice.branch_id == branch_id)
    
    # Filter payments made this month
    all_payments = pay_q.all()
    curr_month_collection = sum(
        p.amount for p in all_payments if p.paid_at and p.paid_at.month == curr_month and p.paid_at.year == curr_year
    )

    # Outstanding fees across all unpaid/partial/overdue invoices (excluding cancelled)
    all_inv_q = db.query(FeeInvoice).filter(FeeInvoice.status != InvoiceStatus.cancelled)
    if branch_id is not None:
        all_inv_q = all_inv_q.filter(FeeInvoice.branch_id == branch_id)
    all_invoices = all_inv_q.all()

    total_receivable = sum(
        inv.total_amount - (inv.concession_amount or Decimal("0.00")) + (inv.fine_amount or Decimal("0.00"))
        for inv in all_invoices
    )
    total_collected_all = sum(inv.amount_paid for inv in all_invoices)

    # Collected today (paid_at is stored in UTC by the DB; compare in this computer's local time)
    def _local_date(dt):
        if dt is None:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone().date()

    today_collection = sum(p.amount for p in all_payments if _local_date(p.paid_at) == today)
    total_outstanding = max(Decimal("0.00"), total_receivable - total_collected_all)

    # Unpaid vouchers count
    unpaid_vouchers_count = sum(
        1 for inv in all_invoices if inv.status in (InvoiceStatus.unpaid, InvoiceStatus.partial, InvoiceStatus.overdue)
    )

    # Recent admissions (latest 6 students)
    recent_admissions_raw = stu_q.order_by(Student.id.desc()).limit(6).all()
    recent_admissions = [
        {
            "id": s.id,
            "admission_no": s.admission_no,
            "name": f"{s.first_name} {s.last_name or ''}".strip(),
            "father_name": s.father_name or (s.guardian.name if s.guardian else ""),
            "class_name": s.school_class.name if s.school_class else "Unassigned",
            "admission_date": s.admission_date.strftime("%d-%b-%Y") if s.admission_date else "",
            "status": s.status.value,
        }
        for s in recent_admissions_raw
    ]

    # Recent payments (latest 6 payments)
    recent_payments_raw = pay_q.order_by(FeePayment.id.desc()).limit(6).all()
    recent_payments = [
        {
            "id": p.id,
            "voucher_no": p.invoice.challan_no if p.invoice else "",
            "student_name": f"{p.invoice.student.first_name} {p.invoice.student.last_name or ''}".strip() if p.invoice and p.invoice.student else "Student",
            "class_name": p.invoice.student.school_class.name if p.invoice and p.invoice.student and p.invoice.student.school_class else "",
            "amount": float(p.amount),
            "method": p.method.upper(),
            "paid_at": local_str(p.paid_at),
        }
        for p in recent_payments_raw
    ]

    school = db.query(SchoolProfile).first()
    currency = school.currency_symbol if school else "Rs."

    return {
        "total_students": total_students,
        "active_students": active_students,
        "total_teachers": total_teachers,
        "current_month_collection": float(curr_month_collection),
        "outstanding_fees": float(total_outstanding),
        "unpaid_vouchers": unpaid_vouchers_count,
        "today_collection": float(today_collection),
        "current_month_vouchers": len(current_month_invoices),
        "current_month": curr_month,
        "current_year": curr_year,
        "currency": currency,
        "recent_admissions": recent_admissions,
        "recent_payments": recent_payments,
    }


@router.get("/daily-collection")
def get_daily_collection(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
    start_date: date | None = None,
    end_date: date | None = None,
):
    _require_viewer(current_user)
    query = db.query(FeePayment).join(FeeInvoice)
    if branch_id is not None:
        query = query.filter(FeeInvoice.branch_id == branch_id)

    payments = query.order_by(FeePayment.paid_at.desc()).all()

    # Filter date range if supplied
    if start_date:
        payments = [p for p in payments if p.paid_at and local_date(p.paid_at) >= start_date]
    if end_date:
        payments = [p for p in payments if p.paid_at and local_date(p.paid_at) <= end_date]

    records = []
    total = Decimal("0.00")
    for p in payments:
        total += p.amount
        inv = p.invoice
        stu = inv.student if inv else None
        records.append({
            "payment_id": p.id,
            "receipt_no": f"RCP-{p.id:05d}",
            "paid_at": local_str(p.paid_at),
            "date": local_str(p.paid_at, "%Y-%m-%d"),
            "student_name": f"{stu.first_name} {stu.last_name or ''}".strip() if stu else "Unknown",
            "admission_no": stu.admission_no if stu else "",
            "class_name": stu.school_class.name if stu and stu.school_class else "",
            "voucher_no": inv.challan_no if inv else "",
            "amount": float(p.amount),
            "method": p.method.upper(),
            "remarks": p.reference_no or "",
        })

    return {"records": records, "total_collected": float(total), "count": len(records)}


@router.get("/class-wise")
def get_class_wise_report(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
    month: int | None = None,
    year: int | None = None,
):
    _require_viewer(current_user)
    today = date.today()
    target_month = month or today.month
    target_year = year or today.year

    classes_q = db.query(SchoolClass)
    if branch_id is not None:
        classes_q = classes_q.filter(SchoolClass.branch_id == branch_id)
    classes = classes_q.order_by(SchoolClass.id.asc()).all()

    report = []
    overall_students = 0
    overall_invoiced = Decimal("0.00")
    overall_collected = Decimal("0.00")
    overall_outstanding = Decimal("0.00")

    for cls in classes:
        students = db.query(Student).filter(Student.class_id == cls.id, Student.status == StudentStatus.active).all()
        student_count = len(students)
        overall_students += student_count

        invoices = (
            db.query(FeeInvoice)
            .join(Student)
            .filter(
                Student.class_id == cls.id,
                FeeInvoice.month == target_month,
                FeeInvoice.year == target_year,
                FeeInvoice.status != InvoiceStatus.cancelled,
            )
            .all()
        )

        invoiced = sum(inv.total_amount - (inv.concession_amount or Decimal("0.00")) + (inv.fine_amount or Decimal("0.00")) for inv in invoices)
        paid = sum(inv.amount_paid for inv in invoices)
        balance = max(Decimal("0.00"), invoiced - paid)

        overall_invoiced += invoiced
        overall_collected += paid
        overall_outstanding += balance

        report.append({
            "class_id": cls.id,
            "class_name": cls.name,
            "student_count": student_count,
            "vouchers_generated": len(invoices),
            "total_invoiced": float(invoiced),
            "total_collected": float(paid),
            "total_outstanding": float(balance),
            "collection_rate": round((float(paid) / float(invoiced) * 100), 1) if invoiced > 0 else 0,
        })

    return {
        "month": target_month,
        "year": target_year,
        "classes": report,
        "overall": {
            "total_students": overall_students,
            "total_invoiced": float(overall_invoiced),
            "total_collected": float(overall_collected),
            "total_outstanding": float(overall_outstanding),
        },
    }


@router.get("/defaulters")
def get_defaulters_report(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
    class_id: int | None = None,
):
    _require_viewer(current_user)
    query = db.query(FeeInvoice).join(Student).options(joinedload(FeeInvoice.student).joinedload(Student.school_class), joinedload(FeeInvoice.student).joinedload(Student.guardian)).filter(FeeInvoice.status.in_([InvoiceStatus.unpaid, InvoiceStatus.partial, InvoiceStatus.overdue]))
    if branch_id is not None:
        query = query.filter(FeeInvoice.branch_id == branch_id)
    if class_id is not None:
        query = query.filter(Student.class_id == class_id)

    invoices = query.order_by(FeeInvoice.due_date.asc(), FeeInvoice.id.desc()).all()

    today = date.today()
    records = []
    total_due = Decimal("0.00")

    for inv in invoices:
        net = inv.total_amount - (inv.concession_amount or Decimal("0.00")) + (inv.fine_amount or Decimal("0.00"))
        bal = max(Decimal("0.00"), net - inv.amount_paid)
        total_due += bal

        stu = inv.student
        guardian = stu.guardian if stu else None
        phone = stu.parent_phone or stu.phone or (guardian.phone if guardian else "N/A")
        days_overdue = (today - inv.due_date).days if inv.due_date and today > inv.due_date else 0

        records.append({
            "invoice_id": inv.id,
            "voucher_no": inv.challan_no,
            "student_id": stu.id if stu else 0,
            "admission_no": stu.admission_no if stu else "",
            "student_name": f"{stu.first_name} {stu.last_name or ''}".strip() if stu else "Unknown",
            "father_name": stu.father_name or (guardian.name if guardian else ""),
            "class_name": stu.school_class.name if stu and stu.school_class else "",
            "parent_phone": phone,
            "billing_month": f"{inv.month}/{inv.year}",
            "due_date": inv.due_date.strftime("%d-%b-%Y") if inv.due_date else "",
            "days_overdue": max(0, days_overdue),
            "amount": float(net),
            "paid": float(inv.amount_paid),
            "balance_due": float(bal),
            "status": inv.status.value.upper(),
        })

    return {"records": records, "total_defaulter_amount": float(total_due), "count": len(records)}


@router.get("/export-csv")
def export_csv(
    report_type: str = Query(..., description="payments, vouchers, students, or defaulters"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_viewer(current_user)
    output = io.StringIO()
    writer = csv.writer(output)

    if report_type == "payments":
        writer.writerow(["Receipt No", "Date", "Student Name", "Admission No", "Class", "Voucher No", "Amount", "Method", "Remarks"])
        query = db.query(FeePayment).join(FeeInvoice)
        if branch_id is not None:
            query = query.filter(FeeInvoice.branch_id == branch_id)
        for p in query.order_by(FeePayment.paid_at.desc()).all():
            stu = p.invoice.student if p.invoice else None
            writer.writerow([
                f"RCP-{p.id:05d}",
                local_str(p.paid_at, "%Y-%m-%d %H:%M"),
                f"{stu.first_name} {stu.last_name or ''}".strip() if stu else "",
                stu.admission_no if stu else "",
                stu.school_class.name if stu and stu.school_class else "",
                p.invoice.challan_no if p.invoice else "",
                float(p.amount),
                p.method.upper(),
                p.reference_no or "",
            ])
        filename = f"payments_{date.today().isoformat()}.csv"

    elif report_type == "defaulters" or report_type == "unpaid":
        writer.writerow(["Voucher No", "Admission No", "Student Name", "Father Name", "Class", "Phone", "Month/Year", "Due Date", "Total Payable", "Paid", "Balance Due", "Status"])
        query = db.query(FeeInvoice).join(Student).options(joinedload(FeeInvoice.student).joinedload(Student.school_class), joinedload(FeeInvoice.student).joinedload(Student.guardian)).filter(FeeInvoice.status.in_([InvoiceStatus.unpaid, InvoiceStatus.partial, InvoiceStatus.overdue]))
        if branch_id is not None:
            query = query.filter(FeeInvoice.branch_id == branch_id)
        for inv in query.all():
            net = inv.total_amount - (inv.concession_amount or Decimal("0.00")) + (inv.fine_amount or Decimal("0.00"))
            bal = max(Decimal("0.00"), net - inv.amount_paid)
            stu = inv.student
            phone = stu.parent_phone or stu.phone or (stu.guardian.phone if stu and stu.guardian else "")
            writer.writerow([
                inv.challan_no,
                stu.admission_no if stu else "",
                f"{stu.first_name} {stu.last_name or ''}".strip() if stu else "",
                stu.father_name or (stu.guardian.name if stu and stu.guardian else ""),
                stu.school_class.name if stu and stu.school_class else "",
                phone,
                f"{inv.month}/{inv.year}",
                inv.due_date.isoformat() if inv.due_date else "",
                float(net),
                float(inv.amount_paid),
                float(bal),
                inv.status.value.upper(),
            ])
        filename = f"defaulters_{date.today().isoformat()}.csv"

    else:
        # Default students export
        writer.writerow(["Admission No", "Roll No", "Name", "Father Name", "Class", "Section", "Gender", "Phone", "Parent Phone", "Address", "Monthly Fee", "Discount", "Status"])
        query = db.query(Student)
        if branch_id is not None:
            query = query.filter(Student.branch_id == branch_id)
        for s in query.order_by(Student.admission_no.asc()).all():
            writer.writerow([
                s.admission_no,
                s.roll_no or "",
                f"{s.first_name} {s.last_name or ''}".strip(),
                s.father_name or (s.guardian.name if s.guardian else ""),
                s.school_class.name if s.school_class else "",
                s.section.name if s.section else "",
                s.gender or "",
                s.phone or "",
                s.parent_phone or "",
                s.address or "",
                float(s.monthly_fee or 0),
                float(s.monthly_discount or 0),
                s.status.value,
            ])
        filename = f"students_{date.today().isoformat()}.csv"

    output.seek(0)
    csv_bytes = ("\ufeff" + output.getvalue()).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
