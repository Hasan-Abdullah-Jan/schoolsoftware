"""Expenses, payroll and the cash-basis financial picture (money actually in vs. out)."""
from collections import defaultdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app import models as m
from app.deps import Ctx, admin_ctx, office_ctx
from app.util import get_or_404, month_bounds, parse_period, period_label, school_days

router = APIRouter(prefix="/api", tags=["finance"])
CATEGORIES = ["Salaries", "Utilities", "Rent", "Maintenance", "Stationery", "Transport", "Events",
              "Marketing", "Taxes & fees", "Equipment", "Refreshments", "Other"]


@router.get("/expenses")
def list_expenses(ctx: Ctx = Depends(office_ctx), month: str | None = None, category: str = ""):
    db = ctx.db
    y, mo = parse_period(month) if month else (date.today().year, date.today().month)
    start, end = month_bounds(y, mo)
    stmt = select(m.Expense).where(m.Expense.on >= start, m.Expense.on <= end).order_by(m.Expense.on.desc(), m.Expense.id.desc())
    stmt = ctx.campus_filter(stmt, m.Expense.campus_id)
    if category:
        stmt = stmt.where(m.Expense.category == category)
    rows = db.scalars(stmt).all()
    by_cat = defaultdict(int)
    for e in rows:
        by_cat[e.category] += e.amount
    from app.routers.office import ensure_heads
    ensure_heads(db)
    cats = list(db.scalars(select(m.AccountHead.name).where(m.AccountHead.kind == "expense", m.AccountHead.is_active.is_(True))
                           .order_by(m.AccountHead.name)))
    return {"month": f"{y}-{mo:02d}", "categories": cats, "total": sum(by_cat.values()),
            "by_category": sorted([{"category": k, "amount": v} for k, v in by_cat.items()], key=lambda r: -r["amount"]),
            "items": [{"id": e.id, "on": e.on.isoformat(), "category": e.category, "description": e.description,
                       "vendor": e.vendor, "amount": e.amount, "method": e.method, "payslip_id": e.payslip_id}
                      for e in rows]}


class ExpenseIn(BaseModel):
    on: date
    category: str = Field(min_length=2, max_length=40)
    description: str = ""
    vendor: str = ""
    amount: int = Field(gt=0)
    method: str = "Cash"
    campus_id: int | None = None


@router.post("/expenses")
def add_expense(body: ExpenseIn, ctx: Ctx = Depends(office_ctx)):
    if body.on > date.today():
        raise HTTPException(422, "Expense date can't be in the future.")
    e = m.Expense(**body.model_dump(), recorded_by=ctx.user.id)
    e.campus_id = e.campus_id or ctx.campus_id
    ctx.db.add(e)
    ctx.db.flush()
    ctx.audit("create", "expense", e.id, f"{e.category}: Rs {e.amount:,} {e.description}")
    ctx.db.commit()
    return {"id": e.id}


@router.delete("/expenses/{eid}")
def delete_expense(eid: int, ctx: Ctx = Depends(admin_ctx)):
    e = get_or_404(ctx.db, m.Expense, eid, "Expense")
    if e.payslip_id:
        raise HTTPException(409, "This is a salary payment. Undo it from Payroll instead.")
    ctx.audit("delete", "expense", eid, f"{e.category}: Rs {e.amount:,} {e.description}")
    ctx.db.delete(e)
    ctx.db.commit()
    return {"ok": True}


@router.get("/finance/overview")
def overview(ctx: Ctx = Depends(office_ctx), months: int = 12):
    """Cash basis: fee money received vs. money spent, month by month."""
    db = ctx.db
    today = date.today()
    out = []
    for k in range(months - 1, -1, -1):
        y, mo = today.year, today.month - k
        while mo <= 0:
            y, mo = y - 1, mo + 12
        s, e = month_bounds(y, mo)
        inc_q = (select(func.coalesce(func.sum(m.Payment.amount), 0)).join(m.Invoice, m.Invoice.id == m.Payment.invoice_id)
                 .where(m.Payment.voided.is_(False), m.Payment.received_on >= s, m.Payment.received_on <= e))
        income = db.scalar(ctx.section_query_filter(inc_q, m.Invoice.section_id))
        other_income = db.scalar(ctx.campus_filter(select(func.coalesce(func.sum(m.OtherIncome.amount), 0)).where(
            m.OtherIncome.on >= s, m.OtherIncome.on <= e), m.OtherIncome.campus_id))
        exp_q = ctx.campus_filter(select(m.Expense.category, func.sum(m.Expense.amount))
                                  .where(m.Expense.on >= s, m.Expense.on <= e).group_by(m.Expense.category), m.Expense.campus_id)
        cats = dict(db.execute(exp_q).all())
        salaries = cats.pop("Salaries", 0)
        other = sum(cats.values())
        out.append({"period": f"{y}-{mo:02d}", "label": period_label(f"{y}-{mo:02d}")[:3] + f" {str(y)[2:]}",
                    "income": income, "other_income": other_income, "salaries": salaries, "expenses": other,
                    "net": income + other_income - salaries - other})
    ytd = [r for r in out if r["period"] >= f"{ctx.year.start_date:%Y-%m}"]
    return {"months": out,
            "year": {"income": sum(r["income"] for r in ytd), "other_income": sum(r["other_income"] for r in ytd), "salaries": sum(r["salaries"] for r in ytd),
                     "expenses": sum(r["expenses"] for r in ytd), "net": sum(r["net"] for r in ytd)}}


# ───── payroll ─────
def _slip(p: m.Payslip):
    return {"id": p.id, "staff_id": p.staff_id, "name": p.staff.name, "designation": p.staff.designation,
            "employee_no": p.staff.employee_no, "period": p.period, "basic": p.basic, "allowances": p.allowances,
            "absent_days": p.absent_days, "deductions": p.deductions, "deduction_note": p.deduction_note,
            "net": p.net, "paid_on": p.paid_on.isoformat() if p.paid_on else None, "method": p.method}


@router.get("/payroll")
def payroll(period: str, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    y, mo = parse_period(period)
    period = f"{y}-{mo:02d}"
    slips = {p.staff_id: p for p in db.scalars(select(m.Payslip).where(m.Payslip.period == period))}
    staff = db.scalars(ctx.campus_filter(select(m.Staff).where(m.Staff.status == "active").order_by(m.Staff.name),
                                         m.Staff.campus_id)).all()
    rows = [_slip(slips[s.id]) for s in staff if s.id in slips]
    missing = [{"staff_id": s.id, "name": s.name, "designation": s.designation, "salary": s.salary + s.allowances}
               for s in staff if s.id not in slips]
    return {"period": period, "label": period_label(period), "slips": rows, "not_generated": missing,
            "total_net": sum(r["net"] for r in rows), "paid": sum(r["net"] for r in rows if r["paid_on"]),
            "unpaid": sum(r["net"] for r in rows if not r["paid_on"])}


class PayrollGenIn(BaseModel):
    period: str


@router.post("/payroll/generate")
def generate_payroll(body: PayrollGenIn, ctx: Ctx = Depends(admin_ctx)):
    """One payslip per active staff member. Unapproved absences are deducted at (salary ÷ 30) per day."""
    db = ctx.db
    y, mo = parse_period(body.period)
    period = f"{y}-{mo:02d}"
    start, end = month_bounds(y, mo)
    have = set(db.scalars(select(m.Payslip.staff_id).where(m.Payslip.period == period)).all())
    n = 0
    staff = db.scalars(ctx.campus_filter(select(m.Staff).where(m.Staff.status == "active"), m.Staff.campus_id)).all()
    for s in staff:
        if s.id in have or (s.join_date and s.join_date > end):
            continue
        att = dict(db.execute(select(m.StaffAttendance.status, func.count()).where(
            m.StaffAttendance.staff_id == s.id, m.StaffAttendance.on >= start, m.StaffAttendance.on <= end)
            .group_by(m.StaffAttendance.status)).all())
        absent = att.get("A", 0) + att.get("H", 0) * 0.5
        gross = s.salary + s.allowances
        # joined mid-month → pro-rata
        prorate = 1.0
        if s.join_date and s.join_date > start:
            prorate = (end - s.join_date).days / ((end - start).days + 1)
        ded = round(gross / 30 * absent)
        base = round(gross * prorate)
        note = f"{absent:g} unpaid day(s)" if absent else ""
        if prorate < 1:
            note = (note + "; " if note else "") + f"joined {s.join_date:%d %b}"
        db.add(m.Payslip(staff_id=s.id, period=period, basic=round(s.salary * prorate),
                         allowances=round(s.allowances * prorate), absent_days=int(absent),
                         deductions=ded, deduction_note=note, net=max(base - ded, 0)))
        n += 1
    ctx.audit("generate", "payroll", None, f"{n} payslips for {period_label(period)}")
    db.commit()
    return {"created": n}


class SlipPatch(BaseModel):
    deductions: int = Field(ge=0)
    deduction_note: str = ""
    allowances: int | None = Field(None, ge=0)


@router.patch("/payslips/{pid}")
def edit_slip(pid: int, body: SlipPatch, ctx: Ctx = Depends(admin_ctx)):
    p = get_or_404(ctx.db, m.Payslip, pid, "Payslip")
    if p.paid_on:
        raise HTTPException(409, "This salary is already paid. Undo the payment first.")
    if body.allowances is not None:
        p.allowances = body.allowances
    p.deductions, p.deduction_note = body.deductions, body.deduction_note
    p.net = max(p.basic + p.allowances - p.deductions, 0)
    ctx.audit("update", "payslip", p.id, f"{p.staff.name} {p.period}: net Rs {p.net:,}")
    ctx.db.commit()
    return _slip(p)


class PayIn(BaseModel):
    ids: list[int]
    on: date
    method: str = "Bank"


@router.post("/payslips/pay")
def pay(body: PayIn, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    n, total = 0, 0
    for pid in body.ids:
        p = db.get(m.Payslip, pid)
        if not p or p.paid_on:
            continue
        p.paid_on, p.method = body.on, body.method
        db.flush()
        db.add(m.Expense(on=body.on, category="Salaries", description=f"Salary {period_label(p.period)} · {p.staff.name}",
                         vendor=p.staff.name, amount=p.net, method=body.method, campus_id=p.staff.campus_id,
                         recorded_by=ctx.user.id, payslip_id=p.id))
        n += 1
        total += p.net
    ctx.audit("pay", "payroll", None, f"Paid {n} salaries · Rs {total:,}")
    db.commit()
    return {"paid": n, "total": total}


@router.post("/payslips/{pid}/unpay")
def unpay(pid: int, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    p = get_or_404(db, m.Payslip, pid, "Payslip")
    for e in db.scalars(select(m.Expense).where(m.Expense.payslip_id == pid)):
        db.delete(e)
    p.paid_on, p.method = None, ""
    ctx.audit("unpay", "payslip", p.id, f"{p.staff.name} {p.period} payment undone")
    db.commit()
    return {"ok": True}


@router.get("/payslips/{pid}")
def payslip(pid: int, ctx: Ctx = Depends(office_ctx)):
    from app.util import school
    p = get_or_404(ctx.db, m.Payslip, pid, "Payslip")
    if ctx.role != "principal" and ctx.staff_id != p.staff_id:
        raise HTTPException(403, "You don't have access to this.")
    sch = school(ctx.db)
    return _slip(p) | {"label": period_label(p.period), "cnic": p.staff.cnic,
                       "school": {"name": sch.name, "address": sch.address, "logo": sch.logo}}
