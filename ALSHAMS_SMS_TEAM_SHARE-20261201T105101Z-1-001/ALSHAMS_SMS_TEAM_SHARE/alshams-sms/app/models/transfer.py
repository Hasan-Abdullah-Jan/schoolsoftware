from sqlalchemy import Column, Integer, String, ForeignKey, DateTime
from sqlalchemy.sql import func

from app.core.database import Base


class StudentTransfer(Base):
    """Audit log entry for an inter-branch student transfer (e.g. Roza <-> Fast Track)."""
    __tablename__ = "student_transfers"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    from_branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    to_branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    transferred_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    reason = Column(String(255))
    transferred_at = Column(DateTime(timezone=True), server_default=func.now())
