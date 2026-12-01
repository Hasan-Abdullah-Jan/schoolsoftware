from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class Notice(Base):
    """Institutional announcements & circulars."""
    __tablename__ = "notices"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=True)  # Null = All Branches
    title = Column(String(150), nullable=False)
    content = Column(Text, nullable=False)
    target_audience = Column(String(30), default="all")  # all, students, guardians, staff
    priority = Column(String(20), default="normal")      # normal, urgent
    is_active = Column(Boolean, default=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    branch = relationship("Branch")
    creator = relationship("User")


class NotificationLog(Base):
    """Outbox log for SMS and WhatsApp messages sent to parents/staff."""
    __tablename__ = "notification_logs"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=True)
    recipient_type = Column(String(30), default="guardian")  # guardian, staff, student
    recipient_name = Column(String(100), nullable=False)
    recipient_contact = Column(String(40), nullable=False)
    channel = Column(String(20), default="whatsapp")        # whatsapp, sms
    trigger_event = Column(String(50), nullable=True)        # fee_challan, fee_payment, absence, exam_result, notice
    message = Column(Text, nullable=False)
    status = Column(String(20), default="sent")              # sent, delivered, failed
    sent_at = Column(DateTime(timezone=True), server_default=func.now())

    branch = relationship("Branch")
