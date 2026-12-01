from sqlalchemy import Column, Integer, String, Date, Numeric, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship

from app.core.database import Base


class Exam(Base):
    """A single exam/term event (e.g. 'Mid Term 2026') that marks get entered
    against. Scoped per branch since campuses run terms independently."""
    __tablename__ = "exams"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    name = Column(String(100), nullable=False)
    # monthly_test / mid_term / final_term / annual / other
    exam_type = Column(String(30), nullable=True, default="other")
    start_date = Column(Date)
    end_date = Column(Date)

    branch = relationship("Branch")


class ExamMark(Base):
    """
    One student's marks in one subject for one exam. max_marks is stored per
    row rather than in a separate subject-config table, so different
    classes/sections can use different totals for the same subject name
    without an extra model — matches how `subject` is already free text
    everywhere else (timetable, teacher allocations).
    """
    __tablename__ = "exam_marks"
    __table_args__ = (UniqueConstraint("exam_id", "student_id", "subject", name="uq_exam_student_subject"),)

    id = Column(Integer, primary_key=True, index=True)
    exam_id = Column(Integer, ForeignKey("exams.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    subject = Column(String(100), nullable=False)
    marks_obtained = Column(Numeric(6, 2), nullable=False)
    max_marks = Column(Numeric(6, 2), nullable=False)
    entered_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    exam = relationship("Exam")
    student = relationship("Student")
