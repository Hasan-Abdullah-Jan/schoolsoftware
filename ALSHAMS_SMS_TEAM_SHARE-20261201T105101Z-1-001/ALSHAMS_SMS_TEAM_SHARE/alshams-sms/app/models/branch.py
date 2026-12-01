from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.sql import func

from app.core.database import Base


class Branch(Base):
    """
    Roza Campus, Fast Track Campus, and any future campus.
    Every branch-scoped table (students, staff, attendance, etc.)
    carries a branch_id foreign key back to this table.
    """
    __tablename__ = "branches"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)          # e.g. "Roza Campus"
    code = Column(String(20), unique=True, nullable=False)  # e.g. "ROZA"
    address = Column(String(255))
    phone = Column(String(30))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
