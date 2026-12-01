from sqlalchemy import Column, Integer, String, Boolean, ForeignKey
from sqlalchemy.orm import relationship

from app.core.database import Base


class TeacherAllocation(Base):
    """
    Which subject a teacher is authorized to teach in a given section —
    independent of the period-level timetable, so exam mark-entry and the
    future teacher portal can ask "what can this teacher touch" without
    scanning every timetable slot.
    """
    __tablename__ = "teacher_allocations"

    id = Column(Integer, primary_key=True, index=True)
    teacher_id = Column(Integer, ForeignKey("staff.id"), nullable=False)
    section_id = Column(Integer, ForeignKey("sections.id"), nullable=False)
    subject = Column(String(100), nullable=False)
    is_class_teacher = Column(Boolean, default=False)

    teacher = relationship("Staff")
    section = relationship("Section")
