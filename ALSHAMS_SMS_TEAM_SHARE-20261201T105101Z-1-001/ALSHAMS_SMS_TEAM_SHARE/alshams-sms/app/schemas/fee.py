from datetime import datetime, date
from decimal import Decimal
from pydantic import BaseModel
from app.models.fee import InvoiceStatus


class FeeStructureCreate(BaseModel):
    branch_id: int
    class_id: int | None = None
    name: str
    amount: Decimal


class FeeStructureOut(BaseModel):
    id: int
    branch_id: int
    class_id: int | None
    name: str
    amount: Decimal
    is_active: bool

    class Config:
        from_attributes = True


class InvoiceGenerateRequest(BaseModel):
    branch_id: int
    month: int
    year: int
    class_id: int | None = None
    due_date: date | None = None
    # Names of the extra fee types (exam, computer, …) to put on THIS month's vouchers.
    # None = old behaviour (all of them). Tuition is always added; transport only for
    # students who have a bus route; admission fee never.
    extra_fee_names: list[str] | None = None


class FeeInvoiceItemOut(BaseModel):
    id: int
    description: str
    amount: Decimal

    class Config:
        from_attributes = True


class FeePaymentCreate(BaseModel):
    amount: Decimal
    method: str = "cash"
    reference_no: str | None = None


class FeePaymentOut(BaseModel):
    id: int
    amount: Decimal
    method: str
    reference_no: str | None
    received_by: int
    paid_at: datetime

    class Config:
        from_attributes = True


class FeeInvoiceOut(BaseModel):
    id: int
    student_id: int
    branch_id: int
    challan_no: str | None = None
    month: int
    year: int
    due_date: date | None = None
    total_amount: Decimal
    concession_amount: Decimal = Decimal("0.00")
    concession_reason: str | None = None
    fine_amount: Decimal = Decimal("0.00")
    amount_paid: Decimal
    status: InvoiceStatus
    created_at: datetime
    items: list[FeeInvoiceItemOut] = []
    payments: list[FeePaymentOut] = []

    # Joined helper attributes
    student_name: str | None = None
    admission_no: str | None = None
    class_name: str | None = None

    class Config:
        from_attributes = True


class ChallanPrintOut(BaseModel):
    invoice_id: int
    challan_no: str
    branch_name: str
    student_name: str
    admission_no: str
    father_name: str | None
    class_name: str
    section_name: str | None
    month_name: str
    year: int
    due_date: str | None
    items: list[dict]
    gross_amount: Decimal
    concession_amount: Decimal
    fine_amount: Decimal
    net_payable: Decimal
    amount_paid: Decimal
    balance_due: Decimal
    bank_name: str
    account_title: str
    account_number: str
    iban: str
    instructions: str
