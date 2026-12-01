import enum
from sqlalchemy import Column, Integer, String, Date, DateTime, Numeric, ForeignKey, Enum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class StudentStatus(str, enum.Enum):
    active = "active"
    inactive = "inactive"
    left = "left"
    transferred = "transferred"
    graduated = "graduated"
    expelled = "expelled"


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False, default=1)
    admission_no = Column(String(30), unique=True, nullable=False, index=True)
    roll_no = Column(String(30), nullable=True, index=True)

    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=True)
    father_name = Column(String(100), nullable=True)
    mother_name = Column(String(100), nullable=True)
    dob = Column(Date, nullable=True)
    gender = Column(String(10), nullable=True)
    b_form_no = Column(String(50), nullable=True, index=True)
    father_cnic = Column(String(25), nullable=True)

    class_id = Column(Integer, ForeignKey("classes.id"), nullable=True)
    section_id = Column(Integer, ForeignKey("sections.id"), nullable=True)
    guardian_id = Column(Integer, ForeignKey("guardians.id"), nullable=True)

    admission_date = Column(Date, nullable=True)
    academic_session = Column(String(30), nullable=True, default="2025-2026")
    phone = Column(String(30), nullable=True)
    parent_phone = Column(String(30), nullable=True)
    whatsapp_no = Column(String(30), nullable=True)
    email = Column(String(100), nullable=True)
    address = Column(String(255), nullable=True)
    previous_school = Column(String(150), nullable=True)
    previous_class = Column(String(50), nullable=True)
    previous_academic_record = Column(String(255), nullable=True)

    monthly_fee = Column(Numeric(10, 2), nullable=True)
    monthly_discount = Column(Numeric(10, 2), default=0)
    status = Column(Enum(StudentStatus), default=StudentStatus.active, nullable=False)
    photo_url = Column(String(255), nullable=True)

    # QR code identifier for digital ID / scanning
    qr_code_id = Column(String(64), unique=True, nullable=True)

    branch = relationship("Branch")
    school_class = relationship("SchoolClass")
    section = relationship("Section")
    guardian = relationship("Guardian", back_populates="students")
    documents = relationship("StudentDocument", back_populates="student", cascade="all, delete-orphan")
    certificates = relationship("CertificateRecord", back_populates="student", cascade="all, delete-orphan")


class StudentDocument(Base):
    """Uploaded attachments for student profile (B-Form, CNIC, Previous School Cert, Birth Cert, etc.)"""
    __tablename__ = "student_documents"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    document_type = Column(String(50), nullable=False)  # b_form, father_cnic, mother_cnic, school_cert, birth_cert, photo, other
    title = Column(String(150), nullable=False)
    file_path = Column(String(255), nullable=False)
    file_name = Column(String(150), nullable=False)
    uploaded_at = Column(DateTime(timezone=True), server_default=func.now())

    student = relationship("Student", back_populates="documents")


class CertificateRecord(Base):
    """Audit log and metadata for issued certificates (SLC, Character, Transfer)."""
    __tablename__ = "certificate_records"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    certificate_type = Column(String(40), nullable=False)  # school_leaving, character, transfer
    certificate_no = Column(String(50), unique=True, nullable=False, index=True)
    issue_date = Column(Date, nullable=False)
    leaving_date = Column(Date, nullable=True)
    reason = Column(String(255), nullable=True)
    conduct = Column(String(100), default="Good")
    remarks = Column(String(255), nullable=True)
    issued_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    student = relationship("Student", back_populates="certificates")
    branch = relationship("Branch")

