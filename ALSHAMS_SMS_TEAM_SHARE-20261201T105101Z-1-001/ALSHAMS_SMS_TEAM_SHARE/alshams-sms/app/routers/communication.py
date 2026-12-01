from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_branch_scope, get_current_user
from app.models.communication import Notice
from app.models.user import User
from app.schemas.communication import NoticeCreate, NoticeUpdate, NoticeOut

router = APIRouter(prefix="/communication", tags=["communication"])

NOTICE_MANAGER_ROLES = {"super_admin", "branch_admin"}


def _require_manager(current_user: User):
    if current_user.role.name not in NOTICE_MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only branch/super admin can manage notices")


@router.get("/notices", response_model=list[NoticeOut])
def list_notices(
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
    active_only: bool = True,
):
    query = db.query(Notice)
    if branch_id is not None:
        # Branch-scoped users see their branch's notices plus all-branch notices.
        query = query.filter(or_(Notice.branch_id == branch_id, Notice.branch_id.is_(None)))
    if active_only:
        query = query.filter(Notice.is_active.is_(True))
    return query.order_by(Notice.created_at.desc()).all()


@router.post("/notices", response_model=NoticeOut)
def create_notice(
    payload: NoticeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    if branch_id is not None:
        if payload.branch_id is None:
            raise HTTPException(status_code=403, detail="Only super admin can post an all-branches notice")
        if payload.branch_id != branch_id:
            raise HTTPException(status_code=403, detail="Cannot post a notice outside your branch")

    notice = Notice(
        branch_id=payload.branch_id,
        title=payload.title.strip(),
        content=payload.content.strip(),
        target_audience=payload.target_audience,
        priority=payload.priority,
        created_by=current_user.id,
    )
    db.add(notice)
    db.commit()
    db.refresh(notice)
    return notice


@router.put("/notices/{notice_id}", response_model=NoticeOut)
def update_notice(
    notice_id: int,
    payload: NoticeUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    notice = db.query(Notice).filter(Notice.id == notice_id).first()
    if not notice:
        raise HTTPException(status_code=404, detail="Notice not found")
    if branch_id is not None and notice.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(notice, field, value)

    db.commit()
    db.refresh(notice)
    return notice


@router.delete("/notices/{notice_id}")
def delete_notice(
    notice_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    notice = db.query(Notice).filter(Notice.id == notice_id).first()
    if not notice:
        raise HTTPException(status_code=404, detail="Notice not found")
    if branch_id is not None and notice.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    db.delete(notice)
    db.commit()
    return {"ok": True, "message": "Notice deleted successfully"}


def _clean_phone(phone: str | None) -> str:
    if not phone:
        return ""
    digits = "".join(ch for ch in phone if ch.isdigit())
    if digits.startswith("03") and len(digits) == 11:
        return "92" + digits[1:]
    if digits.startswith("923") and len(digits) == 12:
        return digits
    return digits


from datetime import date
import urllib.parse
from app.models.communication import NotificationLog
from app.models.student import Student
from app.models.fee import FeeInvoice, InvoiceStatus
from app.models.attendance import StudentAttendance, AttendanceStatus
from app.models.settings import SchoolProfile
from app.schemas.communication import NotificationLogOut, SendMessageIn, FeeReminderIn


@router.get("/logs", response_model=list[NotificationLogOut])
def list_notification_logs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
    limit: int = 50,
):
    _require_manager(current_user)
    query = db.query(NotificationLog)
    if branch_id is not None:
        query = query.filter(or_(NotificationLog.branch_id == branch_id, NotificationLog.branch_id.is_(None)))
    return query.order_by(NotificationLog.sent_at.desc()).limit(limit).all()


@router.post("/send-message")
def send_custom_message(
    payload: SendMessageIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    clean_p = _clean_phone(payload.recipient_contact)
    log = NotificationLog(
        branch_id=branch_id or 1,
        recipient_type=payload.recipient_type,
        recipient_name=payload.recipient_name,
        recipient_contact=payload.recipient_contact,
        channel=payload.channel,
        trigger_event=payload.trigger_event,
        message=payload.message,
        status="sent",
    )
    db.add(log)
    db.commit()
    db.refresh(log)

    encoded = urllib.parse.quote(payload.message)
    whatsapp_url = f"https://wa.me/{clean_p}?text={encoded}" if clean_p else None

    return {
        "ok": True,
        "log_id": log.id,
        "recipient_contact": payload.recipient_contact,
        "clean_phone": clean_p,
        "whatsapp_url": whatsapp_url,
        "message": "Message logged and dispatched successfully",
    }


@router.post("/send-fee-reminder")
def send_fee_reminder(
    payload: FeeReminderIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    school = db.query(SchoolProfile).first()
    school_name = school.school_name if school else "AlShams School System"

    voucher = None
    if payload.voucher_id:
        voucher = db.query(FeeInvoice).filter(FeeInvoice.id == payload.voucher_id).first()
    elif payload.student_id:
        voucher = db.query(FeeInvoice).filter(
            FeeInvoice.student_id == payload.student_id,
            FeeInvoice.status != InvoiceStatus.paid,
            FeeInvoice.status != InvoiceStatus.cancelled,
        ).order_by(FeeInvoice.id.desc()).first()

    if not voucher:
        raise HTTPException(status_code=404, detail="Fee voucher not found")

    student = voucher.student
    guardian = student.guardian
    recipient_phone = student.whatsapp_no or student.parent_phone or (guardian.phone if guardian else None)
    if not recipient_phone:
        raise HTTPException(status_code=400, detail="Student has no parent mobile number registered")

    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    m_name = months[voucher.month - 1] if 1 <= voucher.month <= 12 else str(voucher.month)
    balance = (voucher.total_amount - (voucher.concession_amount or 0) + (voucher.fine_amount or 0)) - voucher.amount_paid
    due_str = voucher.due_date.strftime("%d-%b-%Y") if voucher.due_date else "10th of the month"

    msg = (
        f"السلام علیکم ورحمۃ اللہ\n\n"
        f"محترم {student.father_name or 'والد/سرپرست'}،\n"
        f"طالب علم: *{student.first_name} {student.last_name or ''}* (داخلہ نمبر: {student.admission_no})\n"
        f"کلاس: {student.school_class.name if student.school_class else '—'}\n"
        f"واؤچر نمبر: *{voucher.challan_no}*\n"
        f"ماہ: {m_name} {voucher.year}\n"
        f"بقایا رقم: *Rs. {balance:,.0f}*\n"
        f"آخری تاریخ: {due_str}\n\n"
        f"برائے مہربانی اسکول فیس بروقت جمع کروا کر رسید حاصل فرمائیں۔\n"
        f"شکریہ!\n*{school_name}*\nفون: {school.contact_phone if school else ''}"
    )

    clean_p = _clean_phone(recipient_phone)
    log = NotificationLog(
        branch_id=voucher.branch_id,
        recipient_type="guardian",
        recipient_name=student.father_name or student.first_name,
        recipient_contact=recipient_phone,
        channel="whatsapp",
        trigger_event="fee_reminder",
        message=msg,
        status="sent",
    )
    db.add(log)
    db.commit()

    encoded = urllib.parse.quote(msg)
    whatsapp_url = f"https://wa.me/{clean_p}?text={encoded}" if clean_p else None

    return {
        "ok": True,
        "log_id": log.id,
        "student_name": f"{student.first_name} {student.last_name or ''}".strip(),
        "recipient_contact": recipient_phone,
        "whatsapp_url": whatsapp_url,
        "message_text": msg,
    }


@router.post("/send-absentees-alert")
def send_absentees_alert(
    target_date: date | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    check_date = target_date or date.today()
    school = db.query(SchoolProfile).first()
    school_name = school.school_name if school else "AlShams School System"

    query = db.query(StudentAttendance).filter(
        StudentAttendance.date == check_date,
        StudentAttendance.status == AttendanceStatus.absent,
    )
    if branch_id is not None:
        query = query.join(Student).filter(Student.branch_id == branch_id)

    absentees = query.all()
    results = []
    for att in absentees:
        st = att.student
        phone = st.whatsapp_no or st.parent_phone or (st.guardian.phone if st.guardian else None)
        if not phone:
            continue

        c_name = st.school_class.name if st.school_class else "Class"
        msg = (
            f"محترم والدین،\n"
            f"آپ کا بچہ *{st.first_name} {st.last_name or ''}* ({c_name}) آج تاریخ {check_date.strftime('%d-%b-%Y')} اسکول سے غیر حاضر ہے۔\n"
            f"کسی بھی ایمرجنسی یا چھٹی کی اطلاع کے لیے برائے مہربانی اسکول انتظامیہ سے رابطہ فرمائیں۔\n"
            f"شکریہ!\n*{school_name}*\nفون: {school.contact_phone if school else ''}"
        )
        clean_p = _clean_phone(phone)
        log = NotificationLog(
            branch_id=st.branch_id,
            recipient_type="guardian",
            recipient_name=st.father_name or st.first_name,
            recipient_contact=phone,
            channel="whatsapp",
            trigger_event="absence",
            message=msg,
            status="sent",
        )
        db.add(log)
        encoded = urllib.parse.quote(msg)
        results.append({
            "student_id": st.id,
            "student_name": f"{st.first_name} {st.last_name or ''}".strip(),
            "class_name": c_name,
            "phone": phone,
            "clean_phone": clean_p,
            "whatsapp_url": f"https://wa.me/{clean_p}?text={encoded}",
            "message": msg,
        })

    db.commit()
    return {
        "ok": True,
        "date": str(check_date),
        "total_absentees": len(absentees),
        "alerts_generated": len(results),
        "alerts": results,
    }

