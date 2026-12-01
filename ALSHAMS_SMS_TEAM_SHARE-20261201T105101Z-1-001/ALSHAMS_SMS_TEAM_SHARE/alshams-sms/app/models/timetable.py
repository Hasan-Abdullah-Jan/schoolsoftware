import enum
from sqlalchemy import Column, Integer, String, ForeignKey, Enum, Time, UniqueConstraint
from sqlalchemy.orm import relationship

from app.core.database import Base


class DayOfWeek(str, enum.Enum):
    monday = "monday"
    tuesday = "tuesday"
    wednesday = "wednesday"
    thursday = "thursday"
    friday = "friday"
    saturday = "saturday"


class TimetableEntry(Base):
    """One scheduled period: a subject taught to one section on one day.
    A (section, day, period) triple is unique — that's the core conflict guard
    at the DB level; teacher double-booking is checked in the router since a
    teacher isn't tied to a single section."""
    __tablename__ = "timetable_entries"
    __table_args__ = (
        UniqueConstraint("section_id", "day_of_week", "period_number", name="uq_section_day_period"),
    )

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    section_id = Column(Integer, ForeignKey("sections.id"), nullable=False)
    day_of_week = Column(Enum(DayOfWeek), nullable=False)
    period_number = Column(Integer, nullable=False)
    start_time = Column(Time, nullable=True)
    end_time = Column(Time, nullable=True)
    subject = Column(String(80), nullable=False)
    teacher_id = Column(Integer, ForeignKey("staff.id"), nullable=True)
    room = Column(String(50), nullable=True)

    branch = relationship("Branch")
    section = relationship("Section")
    teacher = relationship("Staff")
