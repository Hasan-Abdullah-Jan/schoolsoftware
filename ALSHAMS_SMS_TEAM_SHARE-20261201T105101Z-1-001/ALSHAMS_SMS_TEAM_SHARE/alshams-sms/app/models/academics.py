from sqlalchemy import Column, Integer, String, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class SchoolClass(Base):
    """e.g. 'Class 5', 'Matric I' — scoped per branch so each campus
    can structure its own grade levels independently."""
    __tablename__ = "classes"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    name = Column(String(50), nullable=False)

    branch = relationship("Branch")
    sections = relationship("Section", back_populates="school_class")


class Section(Base):
    """e.g. 'A', 'B' within a class."""
    __tablename__ = "sections"

    id = Column(Integer, primary_key=True, index=True)
    class_id = Column(Integer, ForeignKey("classes.id"), nullable=False)
    name = Column(String(20), nullable=False)

    school_class = relationship("SchoolClass", back_populates="sections")


class StudentPromotionLog(Base):
    """
    Maintains historical record of student promotions between classes and academic sessions.
    """
    __tablename__ = "student_promotion_logs"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False, index=True)
    from_class_id = Column(Integer, ForeignKey("classes.id"), nullable=False)
    to_class_id = Column(Integer, ForeignKey("classes.id"), nullable=True)
    academic_session = Column(String(30), nullable=False)
    result_status = Column(String(30), default="promoted")  # promoted, repeated, graduated
    remarks = Column(String(255), nullable=True)
    promoted_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    promoted_at = Column(DateTime(timezone=True), server_default=func.now())

    student = relationship("Student")
    from_class = relationship("SchoolClass", foreign_keys=[from_class_id])
    to_class = relationship("SchoolClass", foreign_keys=[to_class_id])
    promoter = relationship("User")

