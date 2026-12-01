import enum
from sqlalchemy import Column, Integer, Date, ForeignKey, Enum
from sqlalchemy.orm import relationship

from app.core.database import Base


class AttendanceStatus(str, enum.Enum):
    present = "present"
    absent = "absent"
    leave = "leave"
    late = "late"
    half_day = "half_day"


class AttendanceMethod(str, enum.Enum):
    manual = "manual"       # marked by a teacher/admin in the app
    biometric = "biometric"  # pushed from a fingerprint/face device
    qr = "qr"               # scanned via the student ID card


class StudentAttendance(Base):
    __tablename__ = "attendance_students"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    date = Column(Date, nullable=False)
    status = Column(Enum(AttendanceStatus), nullable=False)
    method = Column(Enum(AttendanceMethod), default=AttendanceMethod.manual)
    device_id = Column(Integer, ForeignKey("biometric_devices.id"), nullable=True)
    marked_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    student = relationship("Student")
    device = relationship("BiometricDevice")


class StaffAttendance(Base):
    __tablename__ = "attendance_staff"

    id = Column(Integer, primary_key=True, index=True)
    staff_id = Column(Integer, ForeignKey("staff.id"), nullable=False)
    date = Column(Date, nullable=False)
    status = Column(Enum(AttendanceStatus), nullable=False)
    method = Column(Enum(AttendanceMethod), default=AttendanceMethod.manual)
    device_id = Column(Integer, ForeignKey("biometric_devices.id"), nullable=True)

    staff = relationship("Staff")
    device = relationship("BiometricDevice")
