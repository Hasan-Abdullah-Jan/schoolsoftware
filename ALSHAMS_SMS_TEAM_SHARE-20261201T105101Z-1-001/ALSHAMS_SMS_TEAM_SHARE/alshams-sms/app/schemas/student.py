from datetime import date, datetime
from decimal import Decimal
from pydantic import BaseModel
from app.models.student import StudentStatus


class StudentCreate(BaseModel):
    branch_id: int = 1
    admission_no: str | None = None  # Auto-generated if omitted
    roll_no: str | None = None
    first_name: str
    last_name: str | None = None
    father_name: str | None = None
    mother_name: str | None = None
    dob: date | None = None
    gender: str | None = None
    b_form_no: str | None = None
    father_cnic: str | None = None
    class_id: int | None = None
    section_id: int | None = None
    guardian_id: int | None = None
    admission_date: date | None = None
    academic_session: str | None = "2025-2026"
    phone: str | None = None
    parent_phone: str | None = None
    whatsapp_no: str | None = None
    email: str | None = None
    address: str | None = None
    previous_school: str | None = None
    previous_class: str | None = None
    previous_academic_record: str | None = None
    monthly_fee: Decimal | None = None
    monthly_discount: Decimal | None = Decimal("0.00")
    photo_url: str | None = None
    status: StudentStatus = StudentStatus.active


class StudentUpdate(BaseModel):
    admission_no: str | None = None
    roll_no: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    father_name: str | None = None
    mother_name: str | None = None
    dob: date | None = None
    gender: str | None = None
    b_form_no: str | None = None
    father_cnic: str | None = None
    class_id: int | None = None
    section_id: int | None = None
    admission_date: date | None = None
    academic_session: str | None = None
    phone: str | None = None
    parent_phone: str | None = None
    whatsapp_no: str | None = None
    email: str | None = None
    address: str | None = None
    previous_school: str | None = None
    previous_class: str | None = None
    previous_academic_record: str | None = None
    monthly_fee: Decimal | None = None
    monthly_discount: Decimal | None = None
    photo_url: str | None = None
    status: StudentStatus | None = None


class StudentDocumentOut(BaseModel):
    id: int
    student_id: int
    document_type: str
    title: str
    file_path: str
    file_name: str
    uploaded_at: datetime | None = None

    class Config:
        from_attributes = True


class CertificateOut(BaseModel):
    id: int
    branch_id: int
    student_id: int
    certificate_type: str
    certificate_no: str
    issue_date: date
    leaving_date: date | None = None
    reason: str | None = None
    conduct: str | None = "Good"
    remarks: str | None = None
    created_at: datetime | None = None

    class Config:
        from_attributes = True


class CertificateCreateIn(BaseModel):
    certificate_type: str  # school_leaving, character, transfer
    reason: str | None = None
    conduct: str = "Good"
    remarks: str | None = None
    leaving_date: date | None = None


class StudentOut(BaseModel):
    id: int
    branch_id: int
    admission_no: str
    roll_no: str | None = None
    first_name: str
    last_name: str | None = None
    father_name: str | None = None
    mother_name: str | None = None
    dob: date | None = None
    age: int | None = None
    gender: str | None = None
    b_form_no: str | None = None
    father_cnic: str | None = None
    class_id: int | None = None
    section_id: int | None = None
    guardian_id: int | None = None
    admission_date: date | None = None
    academic_session: str | None = None
    phone: str | None = None
    parent_phone: str | None = None
    whatsapp_no: str | None = None
    email: str | None = None
    address: str | None = None
    previous_school: str | None = None
    previous_class: str | None = None
    previous_academic_record: str | None = None
    monthly_fee: Decimal | None = None
    monthly_discount: Decimal | None = None
    status: StudentStatus
    photo_url: str | None = None
    qr_code_id: str | None = None

    class_name: str | None = None
    section_name: str | None = None
    outstanding_balance: Decimal = Decimal("0.00")

    class Config:
        from_attributes = True


class StudentFeeHistoryItem(BaseModel):
    voucher_id: int
    voucher_no: str | None
    month: int
    month_name: str
    year: int
    amount: Decimal
    paid: Decimal
    balance: Decimal
    status: str
    due_date: date | None


class StudentProfileOut(BaseModel):
    student: StudentOut
    total_invoiced: Decimal
    total_paid: Decimal
    outstanding_balance: Decimal
    fee_history: list[StudentFeeHistoryItem]
    recent_payments: list[dict]
    documents: list[StudentDocumentOut] = []
    certificates: list[CertificateOut] = []



class StudentTransferRequest(BaseModel):
    to_branch_id: int
    reason: str | None = None


class StudentTransferOut(BaseModel):
    id: int
    student_id: int
    from_branch_id: int
    to_branch_id: int
    transferred_by: int
    reason: str | None
    transferred_at: datetime

    class Config:
        from_attributes = True
