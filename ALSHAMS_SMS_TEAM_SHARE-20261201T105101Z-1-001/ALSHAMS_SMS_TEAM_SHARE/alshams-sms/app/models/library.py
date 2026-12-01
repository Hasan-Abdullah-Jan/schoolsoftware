import enum
from sqlalchemy import Column, Integer, String, Numeric, Date, ForeignKey, Enum
from sqlalchemy.orm import relationship

from app.core.database import Base


class BookIssueStatus(str, enum.Enum):
    issued = "issued"
    returned = "returned"
    overdue = "overdue"


class Book(Base):
    """Library book catalog."""
    __tablename__ = "library_books"

    id = Column(Integer, primary_key=True, index=True)
    branch_id = Column(Integer, ForeignKey("branches.id"), nullable=False)
    title = Column(String(150), nullable=False)
    author = Column(String(120), nullable=False)
    isbn = Column(String(50), nullable=True, index=True)
    category = Column(String(60), nullable=True)  # Science, Literature, Islamic, Mathematics
    total_copies = Column(Integer, default=1, nullable=False)
    available_copies = Column(Integer, default=1, nullable=False)
    shelf_location = Column(String(50), nullable=True)

    branch = relationship("Branch")
    issues = relationship("BookIssue", back_populates="book")


class BookIssue(Base):
    """Circulation ledger: borrowing and return tracking."""
    __tablename__ = "library_book_issues"

    id = Column(Integer, primary_key=True, index=True)
    book_id = Column(Integer, ForeignKey("library_books.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=True)
    staff_id = Column(Integer, ForeignKey("staff.id"), nullable=True)
    issue_date = Column(Date, nullable=False)
    due_date = Column(Date, nullable=False)
    return_date = Column(Date, nullable=True)
    fine_amount = Column(Numeric(10, 2), default=0)
    status = Column(Enum(BookIssueStatus), default=BookIssueStatus.issued, nullable=False)

    book = relationship("Book", back_populates="issues")
    student = relationship("Student")
    staff = relationship("Staff")
