from datetime import date, datetime
from decimal import Decimal
from pydantic import BaseModel

from app.models.payroll import PayrollStatus


class SalaryStructureSet(BaseModel):
    staff_id: int
    basic_salary: Decimal = Decimal("0.00")
    medical_allowance: Decimal = Decimal("0.00")
    transport_allowance: Decimal = Decimal("0.00")
    other_allowances: Decimal = Decimal("0.00")
    tax_deduction: Decimal = Decimal("0.00")
    other_deductions: Decimal = Decimal("0.00")


class SalaryStructureOut(BaseModel):
    id: int
    staff_id: int
    staff_name: str | None = None
    basic_salary: Decimal
    medical_allowance: Decimal
    transport_allowance: Decimal
    other_allowances: Decimal
    tax_deduction: Decimal
    other_deductions: Decimal

    class Config:
        from_attributes = True


class PayrollGenerateIn(BaseModel):
    branch_id: int
    month: int
    year: int


class PayrollMarkPaidIn(BaseModel):
    payment_date: date | None = None
    payment_method: str = "bank_transfer"
    remarks: str | None = None


class PayrollSlipOut(BaseModel):
    id: int
    staff_id: int
    staff_name: str | None = None
    branch_id: int
    month: int
    year: int
    basic_salary: Decimal
    total_allowances: Decimal
    total_deductions: Decimal
    net_salary: Decimal
    status: PayrollStatus
    payment_date: date | None = None
    payment_method: str | None = None
    remarks: str | None = None
    created_at: datetime | None = None

    class Config:
        from_attributes = True
