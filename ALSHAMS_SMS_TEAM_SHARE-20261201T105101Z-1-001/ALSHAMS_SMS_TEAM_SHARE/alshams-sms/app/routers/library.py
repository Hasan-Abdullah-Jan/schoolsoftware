from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_branch_scope, get_current_user
from app.models.library import Book, BookIssue, BookIssueStatus
from app.models.student import Student
from app.models.staff import Staff
from app.models.user import User
from app.schemas.library import BookCreate, BookOut, BookIssueCreate, BookReturnIn, BookIssueOut

router = APIRouter(prefix="/library", tags=["library"])

LIBRARY_MANAGER_ROLES = {"super_admin", "branch_admin"}


def _require_manager(current_user: User):
    if current_user.role.name not in LIBRARY_MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only branch/super admin can manage the library")


def _issue_to_out(issue: BookIssue) -> BookIssueOut:
    return BookIssueOut(
        id=issue.id,
        book_id=issue.book_id,
        book_title=issue.book.title if issue.book else None,
        student_id=issue.student_id,
        student_name=f"{issue.student.first_name} {issue.student.last_name or ''}".strip() if issue.student else None,
        staff_id=issue.staff_id,
        staff_name=f"{issue.staff.first_name} {issue.staff.last_name or ''}".strip() if issue.staff else None,
        issue_date=issue.issue_date,
        due_date=issue.due_date,
        return_date=issue.return_date,
        fine_amount=issue.fine_amount or 0,
        status=issue.status,
    )


@router.get("/books", response_model=list[BookOut])
def list_books(
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
    search: str | None = None,
):
    query = db.query(Book)
    if branch_id is not None:
        query = query.filter(Book.branch_id == branch_id)
    if search:
        s = f"%{search.strip()}%"
        query = query.filter((Book.title.ilike(s)) | (Book.author.ilike(s)) | (Book.isbn.ilike(s)))
    return query.order_by(Book.title.asc()).all()


@router.post("/books", response_model=BookOut)
def create_book(
    payload: BookCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    if branch_id is not None and payload.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Cannot add a book outside your branch")

    book = Book(**{**payload.model_dump(), "available_copies": payload.total_copies})
    db.add(book)
    db.commit()
    db.refresh(book)
    return book


@router.delete("/books/{book_id}")
def delete_book(
    book_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    book = db.query(Book).filter(Book.id == book_id).first()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    if branch_id is not None and book.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    active_issues = db.query(BookIssue).filter(BookIssue.book_id == book_id, BookIssue.status != BookIssueStatus.returned).first()
    if active_issues:
        raise HTTPException(status_code=400, detail="Cannot delete a book with copies currently issued")

    # Its old (returned) issue history points at the book, which blocked the delete with a server error.
    db.query(BookIssue).filter(BookIssue.book_id == book_id).delete(synchronize_session=False)
    db.delete(book)
    db.commit()
    return {"ok": True, "message": "Book removed from catalog"}


@router.get("/issues", response_model=list[BookIssueOut])
def list_issues(
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
    status: BookIssueStatus | None = None,
):
    query = db.query(BookIssue).join(Book)
    if branch_id is not None:
        query = query.filter(Book.branch_id == branch_id)
    if status is not None:
        query = query.filter(BookIssue.status == status)
    return [_issue_to_out(i) for i in query.order_by(BookIssue.id.desc()).all()]


@router.post("/issues", response_model=BookIssueOut)
def issue_book(
    payload: BookIssueCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    if not payload.student_id and not payload.staff_id:
        raise HTTPException(status_code=400, detail="Must specify either student_id or staff_id")

    book = db.query(Book).filter(Book.id == payload.book_id).first()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    if branch_id is not None and book.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")
    if book.available_copies < 1:
        raise HTTPException(status_code=400, detail="No copies available for this book")

    if payload.student_id:
        borrower = db.query(Student).filter(Student.id == payload.student_id).first()
        if not borrower or borrower.branch_id != book.branch_id:
            raise HTTPException(status_code=400, detail="Student not found in this branch")
    if payload.staff_id:
        borrower = db.query(Staff).filter(Staff.id == payload.staff_id).first()
        if not borrower or borrower.branch_id != book.branch_id:
            raise HTTPException(status_code=400, detail="Staff not found in this branch")

    issue = BookIssue(**payload.model_dump(), status=BookIssueStatus.issued)
    book.available_copies -= 1
    db.add(issue)
    db.commit()
    db.refresh(issue)
    return _issue_to_out(issue)


@router.post("/issues/{issue_id}/return", response_model=BookIssueOut)
def return_book(
    issue_id: int,
    payload: BookReturnIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    issue = db.query(BookIssue).filter(BookIssue.id == issue_id).first()
    if not issue:
        raise HTTPException(status_code=404, detail="Book issue record not found")
    if branch_id is not None and issue.book.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")
    if issue.status == BookIssueStatus.returned:
        raise HTTPException(status_code=400, detail="This book was already returned")

    issue.return_date = payload.return_date or date.today()
    issue.fine_amount = payload.fine_amount
    issue.status = BookIssueStatus.returned
    issue.book.available_copies += 1

    db.commit()
    db.refresh(issue)
    return _issue_to_out(issue)
