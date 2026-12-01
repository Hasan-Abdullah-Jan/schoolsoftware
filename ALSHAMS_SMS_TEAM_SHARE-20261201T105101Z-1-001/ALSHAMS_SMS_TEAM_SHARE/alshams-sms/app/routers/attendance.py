from datetime import date
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import require_branch_scope, get_current_user
from app.models.student import Student, StudentStatus
from app.models.staff import Staff
from app.models.attendance import StudentAttendance, StaffAttendance, AttendanceStatus, AttendanceMethod
from app.models.biometric import BiometricDevice
from app.models.user import User

router = APIRouter(prefix="/attendance", tags=["attendance"])

ATTENDANCE_MARKER_ROLES = {"super_admin", "branch_admin", "teacher"}


def _require_marker(current_user: User):
    if current_user.role.name not in ATTENDANCE_MARKER_ROLES:
        raise HTTPException(status_code=403, detail="Only admin/teacher can mark attendance")


def _require_device_key(x_device_key: str | None):
    if not x_device_key or x_device_key != settings.DEVICE_API_KEY:
        raise HTTPException(status_code=401, detail="Invalid or missing device key")


class ManualAttendanceIn(BaseModel):
    student_id: int
    date: date
    status: AttendanceStatus


class StaffManualAttendanceIn(BaseModel):
    staff_id: int
    date: date
    status: AttendanceStatus


class StudentAttendanceItem(BaseModel):
    student_id: int
    status: AttendanceStatus


class BulkStudentAttendanceIn(BaseModel):
    date: date
    class_id: int | None = None
    section_id: int | None = None
    records: list[StudentAttendanceItem]


class StaffAttendanceItem(BaseModel):
    staff_id: int
    status: AttendanceStatus


class BulkStaffAttendanceIn(BaseModel):
    date: date
    records: list[StaffAttendanceItem]


class DeviceLogIn(BaseModel):
    device_serial: str
    admission_no: str
    timestamp: date


@router.get("/students")
def get_student_attendance(
    class_id: int,
    section_id: int | None = None,
    target_date: date | None = Query(default=None, alias="date"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    """
    Returns roster of students for the class/section with their attendance status
    for target_date (defaults to today). Unmarked students will have status 'unmarked'.
    """
    check_date = target_date or date.today()

    query = db.query(Student).filter(
        Student.class_id == class_id,
        Student.status == StudentStatus.active,
    )
    if branch_id is not None:
        query = query.filter(Student.branch_id == branch_id)
    if section_id is not None:
        query = query.filter(Student.section_id == section_id)

    students = query.order_by(Student.roll_no.asc(), Student.admission_no.asc()).all()

    student_ids = [s.id for s in students]
    records = db.query(StudentAttendance).filter(
        StudentAttendance.student_id.in_(student_ids),
        StudentAttendance.date == check_date,
    ).all() if student_ids else []

    record_map = {r.student_id: r for r in records}

    counts = {"total": len(students), "present": 0, "absent": 0, "late": 0, "leave": 0, "half_day": 0, "unmarked": 0}
    items = []

    for s in students:
        rec = record_map.get(s.id)
        st = rec.status.value if rec else "unmarked"
        if st in counts:
            counts[st] += 1
        else:
            counts["unmarked"] += 1

        items.append({
            "student_id": s.id,
            "admission_no": s.admission_no,
            "roll_no": s.roll_no or "",
            "student_name": f"{s.first_name} {s.last_name or ''}".strip(),
            "father_name": s.father_name or (s.guardian.name if s.guardian else ""),
            "status": st,
            "method": rec.method.value if rec else None,
        })

    return {
        "date": check_date.isoformat(),
        "class_id": class_id,
        "section_id": section_id,
        "summary": counts,
        "records": items,
    }


@router.post("/students/bulk")
def mark_students_bulk_attendance(
    payload: BulkStudentAttendanceIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_marker(current_user)
    updated_count = 0
    created_count = 0

    for item in payload.records:
        student = db.query(Student).filter(Student.id == item.student_id).first()
        if not student:
            continue
        if branch_id is not None and student.branch_id != branch_id:
            continue

        existing = db.query(StudentAttendance).filter(
            StudentAttendance.student_id == item.student_id,
            StudentAttendance.date == payload.date,
        ).first()

        if existing:
            existing.status = item.status
            existing.method = AttendanceMethod.manual
            existing.marked_by = current_user.id
            updated_count += 1
        else:
            rec = StudentAttendance(
                student_id=item.student_id,
                date=payload.date,
                status=item.status,
                method=AttendanceMethod.manual,
                marked_by=current_user.id,
            )
            db.add(rec)
            created_count += 1

    db.commit()
    return {
        "ok": True,
        "date": payload.date.isoformat(),
        "created_count": created_count,
        "updated_count": updated_count,
        "total_marked": created_count + updated_count,
    }


@router.get("/staff")
def get_staff_attendance(
    target_date: date | None = Query(default=None, alias="date"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    """
    Returns roster of staff for the branch with their attendance status for target_date.
    """
    check_date = target_date or date.today()

    query = db.query(Staff).filter(Staff.status == "active")
    if branch_id is not None:
        query = query.filter(Staff.branch_id == branch_id)

    staff_members = query.order_by(Staff.id.asc()).all()
    staff_ids = [st.id for st in staff_members]

    records = db.query(StaffAttendance).filter(
        StaffAttendance.staff_id.in_(staff_ids),
        StaffAttendance.date == check_date,
    ).all() if staff_ids else []

    record_map = {r.staff_id: r for r in records}

    counts = {"total": len(staff_members), "present": 0, "absent": 0, "late": 0, "leave": 0, "half_day": 0, "unmarked": 0}
    items = []

    for s in staff_members:
        rec = record_map.get(s.id)
        st = rec.status.value if rec else "unmarked"
        if st in counts:
            counts[st] += 1
        else:
            counts["unmarked"] += 1

        items.append({
            "staff_id": s.id,
            "staff_name": f"{s.first_name} {s.last_name or ''}".strip(),
            "designation": s.designation or "Teacher",
            "phone": s.phone or "",
            "status": st,
            "method": rec.method.value if rec else None,
        })

    return {
        "date": check_date.isoformat(),
        "summary": counts,
        "records": items,
    }


@router.post("/staff/bulk")
def mark_staff_bulk_attendance(
    payload: BulkStaffAttendanceIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_marker(current_user)
    updated_count = 0
    created_count = 0

    for item in payload.records:
        staff = db.query(Staff).filter(Staff.id == item.staff_id).first()
        if not staff:
            continue
        if branch_id is not None and staff.branch_id != branch_id:
            continue

        existing = db.query(StaffAttendance).filter(
            StaffAttendance.staff_id == item.staff_id,
            StaffAttendance.date == payload.date,
        ).first()

        if existing:
            existing.status = item.status
            existing.method = AttendanceMethod.manual
            updated_count += 1
        else:
            rec = StaffAttendance(
                staff_id=item.staff_id,
                date=payload.date,
                status=item.status,
                method=AttendanceMethod.manual,
            )
            db.add(rec)
            created_count += 1

    db.commit()
    return {
        "ok": True,
        "date": payload.date.isoformat(),
        "created_count": created_count,
        "updated_count": updated_count,
        "total_marked": created_count + updated_count,
    }


@router.post("/manual")
def mark_manual_attendance(
    payload: ManualAttendanceIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_marker(current_user)
    student = db.query(Student).filter(Student.id == payload.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if branch_id is not None and student.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    existing = db.query(StudentAttendance).filter(
        StudentAttendance.student_id == student.id,
        StudentAttendance.date == payload.date,
    ).first()

    if existing:
        existing.status = payload.status
        existing.method = AttendanceMethod.manual
        existing.marked_by = current_user.id
    else:
        record = StudentAttendance(
            student_id=student.id,
            date=payload.date,
            status=payload.status,
            method=AttendanceMethod.manual,
            marked_by=current_user.id,
        )
        db.add(record)

    db.commit()
    return {"ok": True}


@router.post("/staff/manual")
def mark_staff_attendance(
    payload: StaffManualAttendanceIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_marker(current_user)
    staff = db.query(Staff).filter(Staff.id == payload.staff_id).first()
    if not staff:
        raise HTTPException(status_code=404, detail="Staff not found")
    if branch_id is not None and staff.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    existing = db.query(StaffAttendance).filter(
        StaffAttendance.staff_id == staff.id,
        StaffAttendance.date == payload.date,
    ).first()

    if existing:
        existing.status = payload.status
        existing.method = AttendanceMethod.manual
    else:
        record = StaffAttendance(
            staff_id=staff.id,
            date=payload.date,
            status=payload.status,
            method=AttendanceMethod.manual,
        )
        db.add(record)

    db.commit()
    return {"ok": True}


@router.post("/device-log")
def device_attendance_log(
    payload: DeviceLogIn,
    db: Session = Depends(get_db),
    x_device_key: str | None = Header(default=None),
):
    _require_device_key(x_device_key)
    device = db.query(BiometricDevice).filter(
        BiometricDevice.device_serial == payload.device_serial
    ).first()
    if not device:
        raise HTTPException(status_code=404, detail="Unknown device")

    student = db.query(Student).filter(
        Student.admission_no == payload.admission_no,
        Student.branch_id == device.branch_id,
    ).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found for this branch")

    existing = db.query(StudentAttendance).filter(
        StudentAttendance.student_id == student.id,
        StudentAttendance.date == payload.timestamp,
    ).first()

    if existing:
        existing.status = AttendanceStatus.present
        existing.method = AttendanceMethod.biometric
        existing.device_id = device.id
    else:
        record = StudentAttendance(
            student_id=student.id,
            date=payload.timestamp,
            status=AttendanceStatus.present,
            method=AttendanceMethod.biometric,
            device_id=device.id,
        )
        db.add(record)

    db.commit()
    return {"ok": True}


from datetime import datetime

class BiometricDeviceCreate(BaseModel):
    device_serial: str
    location: str = "Main Gate"
    device_type: str = "fingerprint"
    branch_id: int = 1

class BiometricPunchSimulateIn(BaseModel):
    identifier: str  # admission_no or staff_id / phone
    is_staff: bool = False
    device_serial: str | None = None


@router.get("/biometric/devices")
def list_biometric_devices(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    query = db.query(BiometricDevice)
    if branch_id is not None:
        query = query.filter(BiometricDevice.branch_id == branch_id)
    devices = query.all()
    if not devices:
        default_dev = BiometricDevice(
            branch_id=branch_id or 1,
            device_serial="ZK-TECO-GATE-01",
            location="Campus Main Gate (Turnstile 1)",
            device_type="fingerprint_rfid",
            last_sync=datetime.now(),
        )
        db.add(default_dev)
        db.commit()
        db.refresh(default_dev)
        devices = [default_dev]

    return [
        {
            "id": d.id,
            "branch_id": d.branch_id,
            "device_serial": d.device_serial,
            "location": d.location,
            "device_type": d.device_type,
            "last_sync": d.last_sync.strftime("%Y-%m-%d %H:%M:%S") if d.last_sync else "Never",
            "is_online": True if d.last_sync else False,
        }
        for d in devices
    ]


@router.post("/biometric/devices")
def register_biometric_device(
    payload: BiometricDeviceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_marker(current_user)
    existing = db.query(BiometricDevice).filter(BiometricDevice.device_serial == payload.device_serial.strip()).first()
    if existing:
        raise HTTPException(status_code=400, detail="Device serial already registered")

    dev = BiometricDevice(
        branch_id=branch_id or payload.branch_id,
        device_serial=payload.device_serial.strip(),
        location=payload.location.strip(),
        device_type=payload.device_type,
        last_sync=datetime.now(),
    )
    db.add(dev)
    db.commit()
    db.refresh(dev)
    return {"ok": True, "device_id": dev.id, "device_serial": dev.device_serial}


@router.post("/biometric/simulate-punch")
def simulate_biometric_punch(
    payload: BiometricPunchSimulateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_marker(current_user)
    today = date.today()
    ident = payload.identifier.strip()
    device = None
    if payload.device_serial:
        device = db.query(BiometricDevice).filter(BiometricDevice.device_serial == payload.device_serial).first()
    if not device:
        device = db.query(BiometricDevice).first()
        if not device:
            device = BiometricDevice(
                branch_id=1,
                device_serial="ZK-TECO-GATE-01",
                location="Main Gate",
                last_sync=datetime.now(),
            )
            db.add(device)
            db.commit()

    device.last_sync = datetime.now()

    if payload.is_staff:
        staff = None
        if ident.isdigit():
            staff = db.query(Staff).filter(Staff.id == int(ident)).first()
        if not staff:
            staff = db.query(Staff).filter((Staff.phone == ident) | (Staff.cnic == ident)).first()
        if not staff:
            raise HTTPException(status_code=404, detail="Staff member not found")

        att = db.query(StaffAttendance).filter(
            StaffAttendance.staff_id == staff.id,
            StaffAttendance.date == today,
        ).first()
        if att:
            att.status = AttendanceStatus.present
            att.method = AttendanceMethod.biometric
            att.device_id = device.id
        else:
            att = StaffAttendance(
                staff_id=staff.id,
                date=today,
                status=AttendanceStatus.present,
                method=AttendanceMethod.biometric,
                device_id=device.id,
            )
            db.add(att)
        db.commit()
        return {
            "ok": True,
            "type": "staff",
            "name": f"{staff.first_name} {staff.last_name or ''}".strip(),
            "identifier": f"ID {staff.id}",
            "device": device.device_serial,
            "time": datetime.now().strftime("%H:%M:%S"),
            "message": f"Biometric punch recorded: {staff.first_name} marked Present!",
        }
    else:
        student = db.query(Student).filter(
            (Student.admission_no == ident) | (Student.roll_no == ident) | (Student.b_form_no == ident)
        ).first()
        if not student:
            raise HTTPException(status_code=404, detail=f"Student '{ident}' not found")

        att = db.query(StudentAttendance).filter(
            StudentAttendance.student_id == student.id,
            StudentAttendance.date == today,
        ).first()
        if att:
            att.status = AttendanceStatus.present
            att.method = AttendanceMethod.biometric
            att.device_id = device.id
        else:
            att = StudentAttendance(
                student_id=student.id,
                date=today,
                status=AttendanceStatus.present,
                method=AttendanceMethod.biometric,
                device_id=device.id,
            )
            db.add(att)
        db.commit()
        return {
            "ok": True,
            "type": "student",
            "name": f"{student.first_name} {student.last_name or ''}".strip(),
            "identifier": student.admission_no,
            "class_name": student.school_class.name if student.school_class else "",
            "device": device.device_serial,
            "time": datetime.now().strftime("%H:%M:%S"),
            "message": f"Biometric punch recorded: {student.first_name} marked Present!",
        }

