from datetime import date
from decimal import Decimal
from pydantic import BaseModel

from app.models.library import BookIssueStatus


class BookCreate(BaseModel):
    branch_id: int = 1
    title: str
    author: str
    isbn: str | None = None
    category: str | None = None
    total_copies: int = 1
    shelf_location: str | None = None


class BookOut(BaseModel):
    id: int
    branch_id: int
    title: str
    author: str
    isbn: str | None = None
    category: str | None = None
    total_copies: int
    available_copies: int
    shelf_location: str | None = None

    class Config:
        from_attributes = True


class BookIssueCreate(BaseModel):
    book_id: int
    student_id: int | None = None
    staff_id: int | None = None
    issue_date: date
    due_date: date


class BookReturnIn(BaseModel):
    return_date: date | None = None
    fine_amount: Decimal = Decimal("0.00")


class BookIssueOut(BaseModel):
    id: int
    book_id: int
    book_title: str | None = None
    student_id: int | None = None
    student_name: str | None = None
    staff_id: int | None = None
    staff_name: str | None = None
    issue_date: date
    due_date: date
    return_date: date | None = None
    fine_amount: Decimal
    status: BookIssueStatus

    class Config:
        from_attributes = True
