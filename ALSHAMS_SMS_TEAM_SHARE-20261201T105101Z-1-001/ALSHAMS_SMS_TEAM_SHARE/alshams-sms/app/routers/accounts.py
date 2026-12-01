from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_branch_scope, get_current_user
from app.models.accounts import ExpenseCategory, Expense
from app.models.fee import FeeInvoice, FeePayment
from app.models.user import User
from app.schemas.accounts import (
    ExpenseCategoryCreate,
    ExpenseCategoryOut,
    ExpenseCreate,
    ExpenseOut,
    AccountsSummaryOut,
)

router = APIRouter(prefix="/accounts", tags=["accounts"])

ACCOUNTS_MANAGER_ROLES = {"super_admin", "branch_admin"}


def _require_manager(current_user: User):
    if current_user.role.name not in ACCOUNTS_MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only branch/super admin can manage accounts")


def _to_out(expense: Expense) -> ExpenseOut:
    return ExpenseOut(
        id=expense.id,
        branch_id=expense.branch_id,
        category_id=expense.category_id,
        category_name=expense.category.name if expense.category else None,
        title=expense.title,
        amount=expense.amount,
        date=expense.date,
        payment_method=expense.payment_method,
        receipt_no=expense.receipt_no,
        paid_to=expense.paid_to,
        notes=expense.notes,
        created_at=expense.created_at,
    )


@router.get("/categories", response_model=list[ExpenseCategoryOut])
def list_categories(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return db.query(ExpenseCategory).order_by(ExpenseCategory.name.asc()).all()


@router.post("/categories", response_model=ExpenseCategoryOut)
def create_category(
    payload: ExpenseCategoryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_manager(current_user)
    existing = db.query(ExpenseCategory).filter(ExpenseCategory.name == payload.name.strip()).first()
    if existing:
        raise HTTPException(status_code=400, detail="Category already exists")

    category = ExpenseCategory(name=payload.name.strip(), description=payload.description)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@router.get("/expenses", response_model=list[ExpenseOut])
def list_expenses(
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
    month: int | None = None,
    year: int | None = None,
    category_id: int | None = None,
):
    query = db.query(Expense)
    if branch_id is not None:
        query = query.filter(Expense.branch_id == branch_id)
    if category_id is not None:
        query = query.filter(Expense.category_id == category_id)

    expenses = query.order_by(Expense.date.desc(), Expense.id.desc()).all()
    if month is not None:
        expenses = [e for e in expenses if e.date.month == month]
    if year is not None:
        expenses = [e for e in expenses if e.date.year == year]
    return [_to_out(e) for e in expenses]


@router.post("/expenses", response_model=ExpenseOut)
def create_expense(
    payload: ExpenseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    if branch_id is not None and payload.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Cannot record an expense outside your branch")

    if payload.category_id is not None:
        category = db.query(ExpenseCategory).filter(ExpenseCategory.id == payload.category_id).first()
        if not category:
            raise HTTPException(status_code=404, detail="Expense category not found")
    elif payload.category_name:
        name = payload.category_name.strip()
        category = db.query(ExpenseCategory).filter(ExpenseCategory.name == name).first()
        if not category:
            category = ExpenseCategory(name=name)
            db.add(category)
            db.flush()
    else:
        raise HTTPException(status_code=400, detail="Provide either category_id or category_name")

    expense = Expense(
        branch_id=payload.branch_id,
        category_id=category.id,
        title=payload.title.strip(),
        amount=payload.amount,
        date=payload.date,
        payment_method=payload.payment_method,
        receipt_no=payload.receipt_no,
        paid_to=payload.paid_to,
        notes=payload.notes,
        created_by=current_user.id,
    )
    db.add(expense)
    db.commit()
    db.refresh(expense)
    return _to_out(expense)


@router.delete("/expenses/{expense_id}")
def delete_expense(
    expense_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    expense = db.query(Expense).filter(Expense.id == expense_id).first()
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")
    if branch_id is not None and expense.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    db.delete(expense)
    db.commit()
    return {"ok": True, "message": "Expense deleted successfully"}


@router.get("/summary", response_model=AccountsSummaryOut)
def get_accounts_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
    month: int | None = None,
    year: int | None = None,
):
    _require_manager(current_user)
    today = date.today()
    target_month = month or today.month
    target_year = year or today.year

    pay_q = db.query(FeePayment).join(FeeInvoice)
    if branch_id is not None:
        pay_q = pay_q.filter(FeeInvoice.branch_id == branch_id)
    payments = pay_q.all()
    total_collection = sum(
        (p.amount for p in payments if p.paid_at and p.paid_at.month == target_month and p.paid_at.year == target_year),
        Decimal("0.00"),
    )

    exp_q = db.query(Expense)
    if branch_id is not None:
        exp_q = exp_q.filter(Expense.branch_id == branch_id)
    expenses = [e for e in exp_q.all() if e.date.month == target_month and e.date.year == target_year]
    total_expenses = sum((e.amount for e in expenses), Decimal("0.00"))

    by_category: dict[str, Decimal] = {}
    for e in expenses:
        name = e.category.name if e.category else "Uncategorized"
        by_category[name] = by_category.get(name, Decimal("0.00")) + e.amount

    return AccountsSummaryOut(
        month=target_month,
        year=target_year,
        total_fee_collection=total_collection,
        total_expenses=total_expenses,
        net=total_collection - total_expenses,
        expenses_by_category=[{"category": k, "amount": float(v)} for k, v in by_category.items()],
    )
