import enum
from sqlalchemy import Column, Integer, String, Numeric, Date, DateTime, ForeignKey, Enum, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class PayrollStatus(str, enum.Enum):
    unpaid = "unpaid"
    paid = "paid"


class SalaryStructure(Base):
    """Configured monthly base salary and fixed allowances/deductions per staff member."""
    __tablename__ = "salary_structures"

    id = Column(Integer, primary_key=True, index=True)
    staff_id = Column(Integer, ForeignKey("staff.id"), unique=True, nullable=False)
    basic_salary = Column(Numeric(10, 2), nullable=False, default=0)
    medical_allowance = Column(Numeric(10, 2), default=0)
    transport_allowance = Column(Numeric(10, 2), default=0)
    other_allowances = Column(Numeric(10, 2), default=0)
    tax_deduction = Column(Numeric(10, 2), default=0)
    other_deductions = Column(Numeric(10, 2), default=0)

    staff = relationship("Staff")


class PayrollSlip(Base):
    """Monthly salary slip generated per staff member."""
    __tablename__ = "payroll_slips"
    __table_args__ = (UniqueConstraint("staff_id", "month", "year", name="uq_payroll_staff_period"),)

    id = Column(Integer, primary_key=True, index=True)
    staff_id = Column(Integer, ForeignKey("staff.id"), nullable=False)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    month = Column(Integer, nullable=False)  # 1-12
    year = Column(Integer, nullable=False)
    basic_salary = Column(Numeric(10, 2), nullable=False)
    total_allowances = Column(Numeric(10, 2), default=0)
    total_deductions = Column(Numeric(10, 2), default=0)
    net_salary = Column(Numeric(10, 2), nullable=False)
    status = Column(Enum(PayrollStatus), default=PayrollStatus.unpaid, nullable=False)
    payment_date = Column(Date, nullable=True)
    payment_method = Column(String(30), default="bank_transfer")  # cash, bank_transfer, cheque
    remarks = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    staff = relationship("Staff")
    branch = relationship("Branch")
