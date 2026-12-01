from sqlalchemy import Column, Integer, String, Numeric, Date, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class ExpenseCategory(Base):
    """Categories for school operational expenses (Utilities, Rent, Salaries, Supplies, Maintenance, etc.)."""
    __tablename__ = "expense_categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(80), unique=True, nullable=False)
    description = Column(String(200), nullable=True)

    expenses = relationship("Expense", back_populates="category")


class Expense(Base):
    """Detailed expenditure voucher per campus."""
    __tablename__ = "expenses"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    category_id = Column(Integer, ForeignKey("expense_categories.id"), nullable=False)
    title = Column(String(120), nullable=False)
    amount = Column(Numeric(10, 2), nullable=False)
    date = Column(Date, nullable=False)
    payment_method = Column(String(30), default="cash")  # cash, bank, cheque, online
    receipt_no = Column(String(60), nullable=True)
    paid_to = Column(String(100), nullable=True)
    notes = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    branch = relationship("Branch")
    category = relationship("ExpenseCategory", back_populates="expenses")
    creator = relationship("User")
