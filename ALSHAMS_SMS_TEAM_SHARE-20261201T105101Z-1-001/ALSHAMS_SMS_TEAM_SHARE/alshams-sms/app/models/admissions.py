import enum
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Enum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class InquiryStatus(str, enum.Enum):
    inquiry = "inquiry"
    test_scheduled = "test_scheduled"
    interview = "interview"
    approved = "approved"
    enrolled = "enrolled"
    rejected = "rejected"


class StudentInquiry(Base):
    """Prospective admissions pipeline: track inquiries, test/interviews, and conversions."""
    __tablename__ = "student_inquiries"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    student_name = Column(String(100), nullable=False)
    guardian_name = Column(String(100), nullable=False)
    phone = Column(String(30), nullable=False)
    email = Column(String(100), nullable=True)
    target_class_id = Column(Integer, ForeignKey("classes.id"), nullable=True)
    previous_school = Column(String(150), nullable=True)
    status = Column(Enum(InquiryStatus), default=InquiryStatus.inquiry, nullable=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    branch = relationship("Branch")
    school_class = relationship("SchoolClass")
