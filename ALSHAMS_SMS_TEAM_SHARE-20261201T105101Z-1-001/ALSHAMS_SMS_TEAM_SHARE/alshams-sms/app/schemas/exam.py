from datetime import date
from decimal import Decimal
from pydantic import BaseModel


class ExamCreate(BaseModel):
    branch_id: int
    name: str
    exam_type: str | None = "other"
    start_date: date | None = None
    end_date: date | None = None


class ExamOut(BaseModel):
    id: int
    branch_id: int
    name: str
    exam_type: str | None = None
    start_date: date | None
    end_date: date | None

    class Config:
        from_attributes = True


class ExamMarkIn(BaseModel):
    student_id: int
    subject: str
    marks_obtained: Decimal
    max_marks: Decimal


class ExamMarkOut(BaseModel):
    id: int
    exam_id: int
    student_id: int
    subject: str
    marks_obtained: Decimal
    max_marks: Decimal
    percentage: float
    grade: str

    class Config:
        from_attributes = True


class BulkMarkItem(BaseModel):
    student_id: int
    marks_obtained: Decimal


class BulkExamMarksIn(BaseModel):
    subject: str
    max_marks: Decimal
    marks: list[BulkMarkItem]


class ReportCardOut(BaseModel):
    student_id: int
    exam_id: int
    student_name: str | None = None
    father_name: str | None = None
    admission_no: str | None = None
    roll_no: str | None = None
    class_name: str | None = None
    exam_name: str | None = None
    session: str | None = None
    school_name: str | None = None
    school_logo: str | None = None
    school_phone: str | None = None
    school_address: str | None = None
    rank: str | None = None
    remarks: str | None = None
    subjects: list[ExamMarkOut]
    total_obtained: Decimal
    total_max: Decimal
    percentage: float
    grade: str

