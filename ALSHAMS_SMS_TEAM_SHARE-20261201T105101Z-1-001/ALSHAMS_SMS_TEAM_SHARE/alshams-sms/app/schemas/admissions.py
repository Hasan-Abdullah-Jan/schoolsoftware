from datetime import datetime
from pydantic import BaseModel

from app.models.admissions import InquiryStatus


class InquiryCreate(BaseModel):
    branch_id: int = 1
    student_name: str
    guardian_name: str
    phone: str
    email: str | None = None
    target_class_id: int | None = None
    previous_school: str | None = None
    notes: str | None = None


class InquiryUpdate(BaseModel):
    student_name: str | None = None
    guardian_name: str | None = None
    phone: str | None = None
    email: str | None = None
    target_class_id: int | None = None
    previous_school: str | None = None
    status: InquiryStatus | None = None
    notes: str | None = None


class InquiryOut(BaseModel):
    id: int
    branch_id: int
    student_name: str
    guardian_name: str
    phone: str
    email: str | None = None
    target_class_id: int | None = None
    target_class_name: str | None = None
    previous_school: str | None = None
    status: InquiryStatus
    notes: str | None = None
    created_at: datetime | None = None

    class Config:
        from_attributes = True
