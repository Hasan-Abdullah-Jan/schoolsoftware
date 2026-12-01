from datetime import time
from pydantic import BaseModel
from app.models.timetable import DayOfWeek


class TimetableEntryCreate(BaseModel):
    branch_id: int
    section_id: int
    day_of_week: DayOfWeek
    period_number: int
    subject: str
    teacher_id: int | None = None
    room: str | None = None
    start_time: time | None = None
    end_time: time | None = None


class TimetableEntryOut(BaseModel):
    id: int
    branch_id: int
    section_id: int
    day_of_week: DayOfWeek
    period_number: int
    subject: str
    teacher_id: int | None
    room: str | None
    start_time: time | None
    end_time: time | None

    class Config:
        from_attributes = True
