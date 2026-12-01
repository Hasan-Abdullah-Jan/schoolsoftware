from sqlalchemy import Column, Integer, String, ForeignKey
from sqlalchemy.orm import relationship

from app.core.database import Base


class Guardian(Base):
    """
    A student's parent/guardian. user_id is nullable — a guardian record
    can exist purely as a contact, or be linked to a portal login later
    when the Parent Portal module is built.
    """
    __tablename__ = "guardians"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    name = Column(String(150), nullable=False)
    phone = Column(String(30))
    email = Column(String(255))
    cnic = Column(String(20))
    address = Column(String(255))

    user = relationship("User")
    students = relationship("Student", back_populates="guardian")
