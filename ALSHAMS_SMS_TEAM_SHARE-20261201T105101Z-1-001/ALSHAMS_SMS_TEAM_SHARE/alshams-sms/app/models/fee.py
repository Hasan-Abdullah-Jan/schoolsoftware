import enum
from sqlalchemy import Column, Integer, String, Numeric, ForeignKey, Enum, DateTime, Boolean, UniqueConstraint, Date
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class InvoiceStatus(str, enum.Enum):
    unpaid = "unpaid"
    partial = "partial"
    paid = "paid"
    overdue = "overdue"
    cancelled = "cancelled"


class FeeStructure(Base):
    """A recurring fee head, e.g. 'Monthly Tuition Fee' or 'Transport Fee'.
    class_id=None means it applies to every class in the branch."""
    __tablename__ = "fee_structures"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=True)
    name = Column(String(100), nullable=False)
    amount = Column(Numeric(10, 2), nullable=False)
    is_active = Column(Boolean, default=True)

    branch = relationship("Branch")
    school_class = relationship("SchoolClass")


class FeeInvoice(Base):
    """One invoice per student per billing month, aggregating applicable fee structures."""
    __tablename__ = "fee_invoices"
    __table_args__ = (UniqueConstraint("student_id", "month", "year", name="uq_invoice_student_period"),)

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    challan_no = Column(String(40), unique=True, nullable=True, index=True)
    month = Column(Integer, nullable=False)  # 1-12
    year = Column(Integer, nullable=False)
    due_date = Column(Date, nullable=True)
    total_amount = Column(Numeric(10, 2), nullable=False, default=0)
    concession_amount = Column(Numeric(10, 2), nullable=False, default=0)
    concession_reason = Column(String(100), nullable=True)
    fine_amount = Column(Numeric(10, 2), nullable=False, default=0)
    amount_paid = Column(Numeric(10, 2), nullable=False, default=0)
    status = Column(Enum(InvoiceStatus), default=InvoiceStatus.unpaid)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    student = relationship("Student")
    branch = relationship("Branch")
    items = relationship("FeeInvoiceItem", back_populates="invoice", cascade="all, delete-orphan")
    payments = relationship("FeePayment", back_populates="invoice", cascade="all, delete-orphan")


class FeeInvoiceItem(Base):
    __tablename__ = "fee_invoice_items"

    id = Column(Integer, primary_key=True, index=True)
    invoice_id = Column(Integer, ForeignKey("fee_invoices.id"), nullable=False)
    description = Column(String(100), nullable=False)
    amount = Column(Numeric(10, 2), nullable=False)

    invoice = relationship("FeeInvoice", back_populates="items")


class FeePayment(Base):
    __tablename__ = "fee_payments"

    id = Column(Integer, primary_key=True, index=True)
    invoice_id = Column(Integer, ForeignKey("fee_invoices.id"), nullable=False)
    amount = Column(Numeric(10, 2), nullable=False)
    method = Column(String(30), default="cash")  # cash / bank / online
    reference_no = Column(String(60))
    received_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    paid_at = Column(DateTime(timezone=True), server_default=func.now())

    invoice = relationship("FeeInvoice", back_populates="payments")
