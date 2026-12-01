from datetime import date, datetime
from pydantic import BaseModel

from app.models.leave import LeaveStatus


class LeaveRequestCreate(BaseModel):
    from_date: date
    to_date: date
    reason: str | None = None


class LeaveReviewIn(BaseModel):
    status: LeaveStatus


class LeaveRequestOut(BaseModel):
    id: int
    staff_id: int
    from_date: date
    to_date: date
    reason: str | None
    status: LeaveStatus
    requested_at: datetime | None

    class Config:
        from_attributes = True
