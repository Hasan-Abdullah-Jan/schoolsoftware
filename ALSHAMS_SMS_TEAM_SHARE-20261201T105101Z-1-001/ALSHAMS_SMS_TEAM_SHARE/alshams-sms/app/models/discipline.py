import enum
from sqlalchemy import Column, Integer, String, Text, Date, DateTime, ForeignKey, Enum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class DisciplineType(str, enum.Enum):
    misbehavior = "misbehavior"
    fighting = "fighting"
    late_arrival = "late_arrival"
    unexcused_absence = "unexcused_absence"
    warning = "warning"
    counseling = "counseling"
    suspension = "suspension"
    other = "other"


class DisciplineRecord(Base):
    """
    Tracks discipline events, teacher warnings, counseling, and misconduct logs.
    """
    __tablename__ = "discipline_records"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False, default=1)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    incident_date = Column(Date, nullable=False)
    incident_type = Column(Enum(DisciplineType), default=DisciplineType.warning, nullable=False)
    title = Column(String(150), nullable=False)
    description = Column(Text, nullable=True)
    action_taken = Column(String(200), nullable=True)
    recorded_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    student = relationship("Student")
    branch = relationship("Branch")
    recorder = relationship("User")
