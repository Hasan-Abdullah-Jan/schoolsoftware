from datetime import datetime
from pydantic import BaseModel


class NoticeCreate(BaseModel):
    branch_id: int | None = None  # None = all branches (super_admin only)
    title: str
    content: str
    target_audience: str = "all"
    priority: str = "normal"


class NoticeUpdate(BaseModel):
    title: str | None = None
    content: str | None = None
    target_audience: str | None = None
    priority: str | None = None
    is_active: bool | None = None


class NoticeOut(BaseModel):
    id: int
    branch_id: int | None = None
    title: str
    content: str
    target_audience: str
    priority: str
    is_active: bool
    created_at: datetime | None = None

    class Config:
        from_attributes = True


class NotificationLogOut(BaseModel):
    id: int
    branch_id: int | None = None
    recipient_type: str
    recipient_name: str
    recipient_contact: str
    channel: str
    trigger_event: str | None = None
    message: str
    status: str
    sent_at: datetime | None = None

    class Config:
        from_attributes = True


class SendMessageIn(BaseModel):
    recipient_type: str = "guardian"
    recipient_name: str
    recipient_contact: str
    channel: str = "whatsapp"
    trigger_event: str = "custom"
    message: str


class FeeReminderIn(BaseModel):
    voucher_id: int | None = None
    student_id: int | None = None
    channel: str = "whatsapp"

