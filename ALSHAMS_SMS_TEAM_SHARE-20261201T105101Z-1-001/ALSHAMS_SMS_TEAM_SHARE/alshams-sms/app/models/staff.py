from sqlalchemy import Column, Integer, String, Date, Numeric, ForeignKey
from sqlalchemy.orm import relationship

from app.core.database import Base


class Staff(Base):
    """
    Teacher & Staff records for school administration.
    """
    __tablename__ = "staff"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False, default=1)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=True)
    father_name = Column(String(100), nullable=True)
    cnic = Column(String(25), nullable=True)
    dob = Column(Date, nullable=True)
    gender = Column(String(10), nullable=True)
    phone = Column(String(30), nullable=True)
    email = Column(String(100), nullable=True)
    address = Column(String(255), nullable=True)
    qualification = Column(String(120), nullable=True)
    subject = Column(String(100), nullable=True)
    designation = Column(String(100), default="Teacher")
    hire_date = Column(Date, nullable=True)  # Joining date
    salary = Column(Numeric(10, 2), default=0)
    photo_url = Column(String(255), nullable=True)
    status = Column(String(20), default="active")  # active, inactive, left

    user = relationship("User")
    branch = relationship("Branch")
