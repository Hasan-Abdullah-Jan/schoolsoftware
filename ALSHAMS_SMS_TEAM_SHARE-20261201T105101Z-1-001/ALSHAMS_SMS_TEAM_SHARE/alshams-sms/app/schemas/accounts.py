from datetime import date, datetime
from decimal import Decimal
from pydantic import BaseModel


class ExpenseCategoryCreate(BaseModel):
    name: str
    description: str | None = None


class ExpenseCategoryOut(BaseModel):
    id: int
    name: str
    description: str | None = None

    class Config:
        from_attributes = True


class ExpenseCreate(BaseModel):
    branch_id: int = 1
    category_id: int | None = None
    category_name: str | None = None  # used to find-or-create a category when category_id is omitted
    title: str
    amount: Decimal
    date: date
    payment_method: str = "cash"
    receipt_no: str | None = None
    paid_to: str | None = None
    notes: str | None = None


class ExpenseOut(BaseModel):
    id: int
    branch_id: int
    category_id: int
    category_name: str | None = None
    title: str
    amount: Decimal
    date: date
    payment_method: str
    receipt_no: str | None = None
    paid_to: str | None = None
    notes: str | None = None
    created_at: datetime | None = None

    class Config:
        from_attributes = True


class AccountsSummaryOut(BaseModel):
    month: int
    year: int
    total_fee_collection: Decimal
    total_expenses: Decimal
    net: Decimal
    expenses_by_category: list[dict]
