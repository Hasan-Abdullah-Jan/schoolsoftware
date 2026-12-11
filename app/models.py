"""The whole school in one schema.

Design rules
* Money is stored as whole rupees (Integer) - no float/Decimal rounding surprises.
* A student is never "moved": each academic year gets its own Enrollment row, so
  attendance, marks and fees from earlier years stay attached to the right class.
* Nothing financial is deleted. Payments are voided with a reason; invoices are cancelled.
"""
from datetime import date, datetime

from sqlalchemy import (JSON, Boolean, Column, Date, DateTime, ForeignKey, Integer, String, Text,
                        UniqueConstraint, Index)
from sqlalchemy.orm import relationship

from app.db import Base


def now():
    return datetime.now()


# ───────────────────────────── Organisation ─────────────────────────────

class School(Base):
    __tablename__ = "school"
    id = Column(Integer, primary_key=True)
    name = Column(String(150), nullable=False, default="AlShams School System")
    tagline = Column(String(200), default="")
    address = Column(String(255), default="")
    phone = Column(String(50), default="")
    email = Column(String(120), default="")
    logo = Column(Text, default="")                 # data URL, keeps the install self-contained
    currency = Column(String(10), default="Rs")
    bank_name = Column(String(100), default="")
    bank_title = Column(String(120), default="")
    bank_account = Column(String(60), default="")
    bank_iban = Column(String(60), default="")
    fee_due_day = Column(Integer, default=10)
    late_fee = Column(Integer, default=0)
    sibling_discount = Column(Integer, default=0)   # % off tuition for 2nd+ child
    pass_percent = Column(Integer, default=33)
    attendance_alert = Column(Integer, default=75)  # % below which a student is flagged
    working_days = Column(JSON, default=lambda: [0, 1, 2, 3, 4, 5])  # Mon..Sat
    grade_scale = Column(JSON, default=lambda: [
        {"min": 80, "grade": "A1", "remark": "Outstanding"},
        {"min": 70, "grade": "A", "remark": "Excellent"},
        {"min": 60, "grade": "B", "remark": "Very good"},
        {"min": 50, "grade": "C", "remark": "Good"},
        {"min": 40, "grade": "D", "remark": "Fair"},
        {"min": 33, "grade": "E", "remark": "Satisfactory"},
        {"min": 0, "grade": "F", "remark": "Needs improvement"},
    ])
    challan_note = Column(Text, default="")
    opening_cash = Column(Integer, default=0)       # cash in hand when the books were started
    opening_bank = Column(Integer, default=0)
    opening_date = Column(Date)
    demo = Column(Boolean, default=False)


class Campus(Base):
    __tablename__ = "campuses"
    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    code = Column(String(12), unique=True, nullable=False)
    address = Column(String(255), default="")
    phone = Column(String(50), default="")


class AcademicYear(Base):
    __tablename__ = "academic_years"
    id = Column(Integer, primary_key=True)
    name = Column(String(20), unique=True, nullable=False)   # 2026-27
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    is_current = Column(Boolean, default=False)


# ───────────────────────────── Access ─────────────────────────────

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    username = Column(String(120), unique=True, nullable=False, index=True)  # email or admission no
    password_hash = Column(String(200), nullable=False)
    role = Column(String(20), nullable=False)            # principal | accountant | teacher | student
    campus_id = Column(Integer, ForeignKey("campuses.id"), nullable=True)  # None = all campuses
    staff_id = Column(Integer, ForeignKey("staff.id"), nullable=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=True)
    is_active = Column(Boolean, default=True)
    must_change_password = Column(Boolean, default=False)
    token_version = Column(Integer, default=0)   # bump to sign out everywhere
    auth_id = Column(String(36), unique=True, nullable=True)   # Supabase Auth user id (Supabase mode)
    google_sub = Column(String(64), unique=True, nullable=True)  # linked Google account (never a password)
    google_email = Column(String(200), nullable=True)
    last_login_at = Column(DateTime)
    created_at = Column(DateTime, default=now)

    staff = relationship("Staff", foreign_keys=[staff_id])
    student = relationship("Student", foreign_keys=[student_id])
    campus = relationship("Campus")


class AccessRequest(Base):
    """Someone signed in with Google whose Google account is not linked to any school account
    yet. Google alone grants nothing: the principal links the request to an existing account
    (which already has its role and profile) or rejects it."""
    __tablename__ = "access_requests"
    id = Column(Integer, primary_key=True)
    google_sub = Column(String(64), unique=True, nullable=False)
    email = Column(String(200), nullable=False)
    name = Column(String(150), default="")
    note = Column(String(300), default="")
    status = Column(String(12), default="pending", index=True)   # pending | approved | rejected
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    decided_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    decided_at = Column(DateTime)
    created_at = Column(DateTime, default=now)
    last_seen_at = Column(DateTime, default=now)

    user = relationship("User", foreign_keys=[user_id])


class AuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True)
    at = Column(DateTime, default=now, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    action = Column(String(40), nullable=False)
    entity = Column(String(40), nullable=False)
    entity_id = Column(Integer)
    summary = Column(String(400), default="")
    user = relationship("User")


# ───────────────────────────── Academic structure ─────────────────────────────

class SchoolClass(Base):
    __tablename__ = "classes"
    id = Column(Integer, primary_key=True)
    campus_id = Column(Integer, ForeignKey("campuses.id"), nullable=False)
    name = Column(String(60), nullable=False)
    level = Column(Integer, default=0)          # ordering + promotion target (level+1)
    tuition_fee = Column(Integer, default=0)    # monthly
    campus = relationship("Campus")
    sections = relationship("Section", back_populates="school_class", order_by="Section.name")
    __table_args__ = (UniqueConstraint("campus_id", "name"),)


class Section(Base):
    __tablename__ = "sections"
    id = Column(Integer, primary_key=True)
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(20), nullable=False)
    room = Column(String(30), default="")
    capacity = Column(Integer, default=35)
    class_teacher_id = Column(Integer, ForeignKey("staff.id"), nullable=True)
    school_class = relationship("SchoolClass", back_populates="sections")
    class_teacher = relationship("Staff")
    __table_args__ = (UniqueConstraint("class_id", "name"),)

    @property
    def label(self):
        return f"{self.school_class.name} {self.name}" if self.school_class else self.name


class Subject(Base):
    __tablename__ = "subjects"
    id = Column(Integer, primary_key=True)
    name = Column(String(60), unique=True, nullable=False)
    code = Column(String(12), default="")


class ClassSubject(Base):
    """Which subjects a class studies, and how many periods per week."""
    __tablename__ = "class_subjects"
    id = Column(Integer, primary_key=True)
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="CASCADE"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    periods_per_week = Column(Integer, default=5)
    subject = relationship("Subject")
    __table_args__ = (UniqueConstraint("class_id", "subject_id"),)


class TeachingAssignment(Base):
    """Teacher X teaches subject Y to section Z."""
    __tablename__ = "teaching_assignments"
    id = Column(Integer, primary_key=True)
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="CASCADE"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False)
    staff_id = Column(Integer, ForeignKey("staff.id", ondelete="CASCADE"), nullable=False)
    section = relationship("Section")
    subject = relationship("Subject")
    staff = relationship("Staff")
    __table_args__ = (UniqueConstraint("section_id", "subject_id"),)


class Period(Base):
    __tablename__ = "periods"
    id = Column(Integer, primary_key=True)
    number = Column(Integer, unique=True, nullable=False)
    label = Column(String(30), default="")
    start = Column(String(5), nullable=False)   # "08:00"
    end = Column(String(5), nullable=False)
    is_break = Column(Boolean, default=False)


class TimetableSlot(Base):
    __tablename__ = "timetable"
    id = Column(Integer, primary_key=True)
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="CASCADE"), nullable=False)
    day = Column(Integer, nullable=False)        # 0 = Monday
    period = Column(Integer, nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id"), nullable=False)
    staff_id = Column(Integer, ForeignKey("staff.id"), nullable=True)
    room = Column(String(30), default="")
    section = relationship("Section")
    subject = relationship("Subject")
    staff = relationship("Staff")
    __table_args__ = (UniqueConstraint("section_id", "day", "period"),
                      Index("ix_tt_staff", "staff_id", "day", "period"))


# ───────────────────────────── People ─────────────────────────────

class Staff(Base):
    __tablename__ = "staff"
    id = Column(Integer, primary_key=True)
    campus_id = Column(Integer, ForeignKey("campuses.id"), nullable=True)
    employee_no = Column(String(20), unique=True, nullable=False)
    name = Column(String(120), nullable=False)
    designation = Column(String(80), default="Teacher")
    is_teaching = Column(Boolean, default=True)
    gender = Column(String(10), default="")
    phone = Column(String(30), default="")
    email = Column(String(120), default="")
    cnic = Column(String(20), default="")
    qualification = Column(String(120), default="")
    address = Column(String(255), default="")
    join_date = Column(Date)
    salary = Column(Integer, default=0)           # monthly basic
    allowances = Column(Integer, default=0)
    status = Column(String(12), default="active")  # active | left
    left_on = Column(Date)
    campus = relationship("Campus")


class Guardian(Base):
    __tablename__ = "guardians"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    relation = Column(String(30), default="Father")
    phone = Column(String(30), default="", index=True)
    alt_phone = Column(String(30), default="")
    cnic = Column(String(20), default="", index=True)
    email = Column(String(120), default="")
    occupation = Column(String(80), default="")
    address = Column(String(255), default="")
    students = relationship("Student", back_populates="guardian")


class Student(Base):
    __tablename__ = "students"
    id = Column(Integer, primary_key=True)
    admission_no = Column(String(30), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False, index=True)
    father_name = Column(String(120), default="")
    gender = Column(String(10), default="")
    dob = Column(Date)
    b_form = Column(String(20), default="")
    phone = Column(String(30), default="")
    address = Column(String(255), default="")
    photo = Column(Text, default="")
    blood_group = Column(String(5), default="")
    mother_name = Column(String(120), default="")
    religion = Column(String(30), default="Islam")
    nationality = Column(String(40), default="Pakistani")
    place_of_birth = Column(String(80), default="")
    emergency_name = Column(String(120), default="")
    emergency_phone = Column(String(30), default="")
    admission_class = Column(String(60), default="")     # class the child joined in
    previous_class = Column(String(60), default="")
    leaving_certificate_no = Column(String(40), default="")  # from the previous school
    medical_notes = Column(Text, default="")        # restricted: principal + class teacher
    previous_school = Column(String(150), default="")
    admission_date = Column(Date, default=date.today)
    guardian_id = Column(Integer, ForeignKey("guardians.id"), nullable=True)
    concession = Column(Integer, default=0)         # monthly rupees off tuition
    concession_reason = Column(String(120), default="")
    tuition_override = Column(Integer, nullable=True)   # custom monthly tuition instead of the class fee
    transport_fee = Column(Integer, default=0)          # monthly van/bus charge
    transport_route = Column(String(80), default="")
    status = Column(String(12), default="active")   # active | withdrawn | graduated
    left_on = Column(Date)
    left_reason = Column(String(200), default="")
    created_at = Column(DateTime, default=now)

    guardian = relationship("Guardian", back_populates="students")
    enrollments = relationship("Enrollment", back_populates="student", order_by="Enrollment.year_id")


class Enrollment(Base):
    __tablename__ = "enrollments"
    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    year_id = Column(Integer, ForeignKey("academic_years.id"), nullable=False)
    section_id = Column(Integer, ForeignKey("sections.id"), nullable=False)
    roll_no = Column(Integer)
    outcome = Column(String(12), default="")   # "", promoted, repeated, graduated, left
    student = relationship("Student", back_populates="enrollments")
    section = relationship("Section")
    year = relationship("AcademicYear")
    __table_args__ = (UniqueConstraint("student_id", "year_id"), Index("ix_enr_section", "section_id", "year_id"))


class StudentNote(Base):
    """Behaviour, achievements, counselling notes - the human part of the record."""
    __tablename__ = "student_notes"
    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(20), default="note")    # achievement | concern | discipline | note
    text = Column(Text, nullable=False)
    on = Column(Date, default=date.today)
    by_id = Column(Integer, ForeignKey("users.id"))
    by = relationship("User")


class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True)
    owner_type = Column(String(20), nullable=False)   # student | staff | homework
    owner_id = Column(Integer, nullable=False)
    title = Column(String(150), nullable=False)
    filename = Column(String(200), nullable=False)
    stored_as = Column(String(200), nullable=False)
    size = Column(Integer, default=0)
    uploaded_at = Column(DateTime, default=now)
    uploaded_by = Column(Integer, ForeignKey("users.id"))
    __table_args__ = (Index("ix_doc_owner", "owner_type", "owner_id"),)


# ───────────────────────────── Admissions ─────────────────────────────

class Application(Base):
    __tablename__ = "applications"
    id = Column(Integer, primary_key=True)
    campus_id = Column(Integer, ForeignKey("campuses.id"), nullable=True)
    name = Column(String(120), nullable=False)
    father_name = Column(String(120), default="")
    phone = Column(String(30), default="")
    gender = Column(String(10), default="")
    dob = Column(Date)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=True)
    previous_school = Column(String(150), default="")
    source = Column(String(40), default="Walk-in")
    stage = Column(String(12), default="inquiry")   # inquiry | test | offered | enrolled | declined
    test_date = Column(Date)
    test_score = Column(Integer)
    follow_up = Column(Date)
    notes = Column(Text, default="")
    student_id = Column(Integer, ForeignKey("students.id"), nullable=True)
    created_at = Column(DateTime, default=now)
    school_class = relationship("SchoolClass")


# ───────────────────────────── Daily operations ─────────────────────────────

class Attendance(Base):
    __tablename__ = "attendance"
    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    section_id = Column(Integer, ForeignKey("sections.id"), nullable=False)
    on = Column(Date, nullable=False)
    status = Column(String(1), nullable=False)    # P present, A absent, L late, E excused (leave), H half-day
    note = Column(String(120), default="")
    marked_by = Column(Integer, ForeignKey("users.id"))
    __table_args__ = (UniqueConstraint("student_id", "on"), Index("ix_att_section_date", "section_id", "on"),
                      Index("ix_att_date", "on"))


class StaffAttendance(Base):
    __tablename__ = "staff_attendance"
    id = Column(Integer, primary_key=True)
    staff_id = Column(Integer, ForeignKey("staff.id", ondelete="CASCADE"), nullable=False)
    on = Column(Date, nullable=False)
    status = Column(String(1), nullable=False)    # P A L E(leave) H
    check_in = Column(String(5), default="")
    check_out = Column(String(5), default="")
    __table_args__ = (UniqueConstraint("staff_id", "on"),)


class LeaveRequest(Base):
    __tablename__ = "leave_requests"
    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=True)
    staff_id = Column(Integer, ForeignKey("staff.id", ondelete="CASCADE"), nullable=True)
    from_date = Column(Date, nullable=False)
    to_date = Column(Date, nullable=False)
    reason = Column(String(300), nullable=False)
    status = Column(String(10), default="pending")   # pending | approved | rejected
    requested_by = Column(Integer, ForeignKey("users.id"))
    reviewed_by = Column(Integer, ForeignKey("users.id"))
    reviewed_at = Column(DateTime)
    created_at = Column(DateTime, default=now)
    student = relationship("Student")
    staff = relationship("Staff")


class Event(Base):
    __tablename__ = "events"
    id = Column(Integer, primary_key=True)
    title = Column(String(150), nullable=False)
    start = Column(Date, nullable=False)
    end = Column(Date, nullable=False)
    kind = Column(String(12), default="event")   # holiday | exam | event | meeting
    campus_id = Column(Integer, ForeignKey("campuses.id"), nullable=True)


# ───────────────────────────── Learning ─────────────────────────────

class Homework(Base):
    __tablename__ = "homework"
    id = Column(Integer, primary_key=True)
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="CASCADE"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id"), nullable=False)
    staff_id = Column(Integer, ForeignKey("staff.id"), nullable=True)
    title = Column(String(200), nullable=False)
    details = Column(Text, default="")
    assigned_on = Column(Date, default=date.today)
    due_on = Column(Date, nullable=False)
    created_at = Column(DateTime, default=now)
    section = relationship("Section")
    subject = relationship("Subject")
    staff = relationship("Staff")


class HomeworkCheck(Base):
    __tablename__ = "homework_checks"
    id = Column(Integer, primary_key=True)
    homework_id = Column(Integer, ForeignKey("homework.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(10), nullable=False)   # done | late | missing
    remark = Column(String(200), default="")
    __table_args__ = (UniqueConstraint("homework_id", "student_id"),)


class Exam(Base):
    __tablename__ = "exams"
    id = Column(Integer, primary_key=True)
    year_id = Column(Integer, ForeignKey("academic_years.id"), nullable=False)
    name = Column(String(100), nullable=False)
    kind = Column(String(12), default="term")     # test | term | final
    start_date = Column(Date)
    weight = Column(Integer, default=100)         # contribution to the annual result
    published = Column(Boolean, default=False)
    published_at = Column(DateTime)
    year = relationship("AcademicYear")


class ExamSubject(Base):
    """Total marks for a subject in an exam for a given class."""
    __tablename__ = "exam_subjects"
    id = Column(Integer, primary_key=True)
    exam_id = Column(Integer, ForeignKey("exams.id", ondelete="CASCADE"), nullable=False)
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="CASCADE"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id"), nullable=False)
    max_marks = Column(Integer, default=100)
    on = Column(Date)
    subject = relationship("Subject")
    __table_args__ = (UniqueConstraint("exam_id", "class_id", "subject_id"),)


class Mark(Base):
    __tablename__ = "marks"
    id = Column(Integer, primary_key=True)
    exam_id = Column(Integer, ForeignKey("exams.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id"), nullable=False)
    obtained = Column(Integer)          # None + absent=False means "not entered yet"
    absent = Column(Boolean, default=False)
    entered_by = Column(Integer, ForeignKey("users.id"))
    updated_at = Column(DateTime, default=now, onupdate=now)
    __table_args__ = (UniqueConstraint("exam_id", "student_id", "subject_id"), Index("ix_mark_exam", "exam_id"))


class ExamRemark(Base):
    __tablename__ = "exam_remarks"
    id = Column(Integer, primary_key=True)
    exam_id = Column(Integer, ForeignKey("exams.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    remark = Column(String(300), default="")
    __table_args__ = (UniqueConstraint("exam_id", "student_id"),)


# ───────────────────────────── Fees ─────────────────────────────

class FeeHead(Base):
    """Charges beyond tuition. monthly = added to every monthly voucher;
    once = charged on demand (admission, exam, annual, trip…)."""
    __tablename__ = "fee_heads"
    id = Column(Integer, primary_key=True)
    name = Column(String(80), nullable=False)
    amount = Column(Integer, nullable=False)
    frequency = Column(String(10), default="monthly")   # monthly | once
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="CASCADE"), nullable=True)  # None = all
    campus_id = Column(Integer, ForeignKey("campuses.id"), nullable=True)
    is_active = Column(Boolean, default=True)
    school_class = relationship("SchoolClass")


class Invoice(Base):
    __tablename__ = "invoices"
    id = Column(Integer, primary_key=True)
    number = Column(String(20), unique=True, nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    section_id = Column(Integer, ForeignKey("sections.id"), nullable=True)
    period = Column(String(7), nullable=True, index=True)    # "2026-12" for monthly vouchers
    title = Column(String(120), nullable=False)
    issue_date = Column(Date, default=date.today)
    due_date = Column(Date, nullable=False)
    total = Column(Integer, nullable=False, default=0)        # sum of lines (after concessions)
    paid = Column(Integer, nullable=False, default=0)
    cancelled = Column(Boolean, default=False)
    created_at = Column(DateTime, default=now)
    student = relationship("Student")
    section = relationship("Section")
    lines = relationship("InvoiceLine", back_populates="invoice", cascade="all, delete-orphan")
    # SQLite treats NULLs as distinct, so one-off invoices (period=None) are unconstrained
    # while a student can never be billed twice for the same month.
    __table_args__ = (UniqueConstraint("student_id", "period", name="uq_invoice_monthly"),)

    @property
    def balance(self):
        return 0 if self.cancelled else max(self.total - self.paid, 0)

    def status_on(self, today):
        if self.cancelled:
            return "cancelled"
        if self.paid >= self.total:
            return "paid"
        if self.due_date < today:
            return "overdue"
        return "partial" if self.paid > 0 else "unpaid"


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"
    id = Column(Integer, primary_key=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False)
    label = Column(String(100), nullable=False)
    amount = Column(Integer, nullable=False)      # negative = discount
    invoice = relationship("Invoice", back_populates="lines")


class Payment(Base):
    __tablename__ = "payments"
    id = Column(Integer, primary_key=True)
    receipt_no = Column(String(20), nullable=False, index=True)   # one receipt may cover several invoices
    invoice_id = Column(Integer, ForeignKey("invoices.id"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    amount = Column(Integer, nullable=False)
    method = Column(String(20), default="Cash")
    reference = Column(String(80), default="")
    received_on = Column(Date, default=date.today, index=True)
    received_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=now)
    voided = Column(Boolean, default=False)
    void_reason = Column(String(200), default="")
    invoice = relationship("Invoice")
    student = relationship("Student")
    receiver = relationship("User")


# ───────────────────────────── Finance ─────────────────────────────

class Expense(Base):
    __tablename__ = "expenses"
    id = Column(Integer, primary_key=True)
    campus_id = Column(Integer, ForeignKey("campuses.id"), nullable=True)
    on = Column(Date, default=date.today, index=True)
    category = Column(String(40), nullable=False)
    description = Column(String(200), default="")
    vendor = Column(String(100), default="")
    amount = Column(Integer, nullable=False)
    method = Column(String(20), default="Cash")
    recorded_by = Column(Integer, ForeignKey("users.id"))
    payslip_id = Column(Integer, ForeignKey("payslips.id"), nullable=True)  # salary expenses link back
    created_at = Column(DateTime, default=now)


class Payslip(Base):
    __tablename__ = "payslips"
    id = Column(Integer, primary_key=True)
    staff_id = Column(Integer, ForeignKey("staff.id"), nullable=False)
    period = Column(String(7), nullable=False)      # 2026-11
    basic = Column(Integer, default=0)
    allowances = Column(Integer, default=0)
    absent_days = Column(Integer, default=0)
    deductions = Column(Integer, default=0)         # absence + advances + other
    deduction_note = Column(String(200), default="")
    net = Column(Integer, default=0)
    paid_on = Column(Date)
    method = Column(String(20), default="")
    staff = relationship("Staff")
    __table_args__ = (UniqueConstraint("staff_id", "period"),)


# ───────────────────────────── Communication ─────────────────────────────

class Announcement(Base):
    __tablename__ = "announcements"
    id = Column(Integer, primary_key=True)
    title = Column(String(200), nullable=False)
    body = Column(Text, default="")
    audience = Column(String(20), default="all")     # all | staff | students | section
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="CASCADE"), nullable=True)
    campus_id = Column(Integer, ForeignKey("campuses.id"), nullable=True)
    pinned = Column(Boolean, default=False)
    urgent = Column(Boolean, default=False)
    author_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=now, index=True)
    author = relationship("User")
    section = relationship("Section")


class AnnouncementRead(Base):
    __tablename__ = "announcement_reads"
    id = Column(Integer, primary_key=True)
    announcement_id = Column(Integer, ForeignKey("announcements.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    read_at = Column(DateTime, default=now)
    __table_args__ = (UniqueConstraint("announcement_id", "user_id"),)


# ───────────────────────────── Accounts: heads, other income, certificates ─────────────────────────────

class AccountHead(Base):
    """School-defined heads for expenses (Electricity, Rent, Welfare…) and other income (Canteen, Uniform…)."""
    __tablename__ = "account_heads"
    id = Column(Integer, primary_key=True)
    name = Column(String(80), nullable=False)
    kind = Column(String(10), nullable=False, default="expense")   # expense | income
    is_active = Column(Boolean, default=True)
    __table_args__ = (UniqueConstraint("name", "kind"),)


class OtherIncome(Base):
    """Money received that is not a student fee: canteen, uniforms, books, donations, rent…"""
    __tablename__ = "other_income"
    id = Column(Integer, primary_key=True)
    campus_id = Column(Integer, ForeignKey("campuses.id"), nullable=True)
    on = Column(Date, default=date.today, index=True)
    head = Column(String(80), nullable=False)
    description = Column(String(200), default="")
    received_from = Column(String(120), default="")
    amount = Column(Integer, nullable=False)
    method = Column(String(20), default="Cash")
    recorded_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=now)


class Certificate(Base):
    """Issued certificates — school leaving, character, bonafide, provisional — with a permanent register."""
    __tablename__ = "certificates"
    id = Column(Integer, primary_key=True)
    number = Column(String(20), unique=True, nullable=False)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    kind = Column(String(20), nullable=False)   # leaving | character | bonafide | provisional
    issued_on = Column(Date, default=date.today)
    details = Column(JSON, default=dict)        # conduct, reason, last class, dates, remarks…
    issued_by = Column(Integer, ForeignKey("users.id"))
    student = relationship("Student")
    issuer = relationship("User")


class CashTransfer(Base):
    """Cash deposited into the bank (or withdrawn from it) — moves money between the drawer and the bank."""
    __tablename__ = "cash_transfers"
    id = Column(Integer, primary_key=True)
    campus_id = Column(Integer, ForeignKey("campuses.id"), nullable=True)
    on = Column(Date, default=date.today, index=True)
    kind = Column(String(10), nullable=False, default="deposit")   # deposit (cash → bank) | withdrawal (bank → cash)
    amount = Column(Integer, nullable=False)
    note = Column(String(200), default="")
    recorded_by = Column(Integer, ForeignKey("users.id"))
