from datetime import date
from decimal import Decimal
from pydantic import BaseModel


class StaffCreate(BaseModel):
    branch_id: int = 1
    first_name: str
    last_name: str | None = None
    father_name: str | None = None
    cnic: str | None = None
    dob: date | None = None
    gender: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    qualification: str | None = None
    subject: str | None = None
    designation: str = "Teacher"
    hire_date: date | None = None
    salary: Decimal = Decimal("0.00")
    photo_url: str | None = None
    status: str = "active"
    password: str | None = None  # optional


class StaffUpdate(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    father_name: str | None = None
    cnic: str | None = None
    dob: date | None = None
    gender: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    qualification: str | None = None
    subject: str | None = None
    designation: str | None = None
    hire_date: date | None = None
    salary: Decimal | None = None
    photo_url: str | None = None
    status: str | None = None


class StaffOut(BaseModel):
    id: int
    branch_id: int
    first_name: str
    last_name: str | None = None
    name: str | None = None
    father_name: str | None = None
    cnic: str | None = None
    dob: date | None = None
    gender: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    qualification: str | None = None
    subject: str | None = None
    designation: str | None = None
    hire_date: date | None = None
    salary: Decimal = Decimal("0.00")
    photo_url: str | None = None
    status: str = "active"

    class Config:
        from_attributes = True
