"""Fee plan → monthly vouchers → collection & receipts → dues and defaulters.

Accuracy rules
* A student can never get two vouchers for the same month (DB constraint + skip).
* Payments are allocated to the oldest open voucher first; one receipt can span several vouchers.
* Payments are never deleted, only voided by the principal with a reason (reverses the voucher).
"""
from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, case, func, or_, select

from app import models as m
from app.deps import Ctx, admin_ctx, get_ctx, office_ctx
from app.util import get_or_404, month_bounds, next_number, parse_period, pct, period_label, school

router = APIRouter(prefix="/api", tags=["fees"])
METHODS = ["Cash", "Bank", "JazzCash", "Easypaisa", "Raast", "Cheque", "Card"]


def inv_row(i: m.Invoice, today=None, lines=False):
    today = today or date.today()
    out = {"id": i.id, "number": i.number, "student_id": i.student_id, "title": i.title, "period": i.period,
           "issue_date": i.issue_date.isoformat(), "due_date": i.due_date.isoformat(), "total": i.total,
           "paid": i.paid, "balance": i.balance, "status": i.status_on(today), "cancelled": i.cancelled}
    if lines:
        out["lines"] = [{"label": ln.label, "amount": ln.amount} for ln in i.lines]
    return out


# ───── fee heads ─────
@router.get("/fee-heads")
def fee_heads(ctx: Ctx = Depends(office_ctx)):
    stmt = ctx.campus_filter(select(m.FeeHead).order_by(m.FeeHead.frequency, m.FeeHead.name), m.FeeHead.campus_id)
    return [{"id": h.id, "name": h.name, "amount": h.amount, "frequency": h.frequency, "class_id": h.class_id,
             "class": h.school_class.name if h.school_class else "All classes", "campus_id": h.campus_id,
             "is_active": h.is_active} for h in ctx.db.scalars(stmt)]


class HeadIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    amount: int = Field(gt=0)
    frequency: str = "monthly"
    class_id: int | None = None
    campus_id: int | None = None
    is_active: bool = True


@router.post("/fee-heads")
def add_head(body: HeadIn, ctx: Ctx = Depends(admin_ctx)):
    if body.frequency not in ("monthly", "once"):
        raise HTTPException(422, "Frequency must be monthly or once.")
    h = m.FeeHead(**body.model_dump())
    ctx.db.add(h)
    ctx.db.flush()
    ctx.audit("create", "fee_head", h.id, f"{h.name} Rs {h.amount} ({h.frequency})")
    ctx.db.commit()
    return {"id": h.id}


@router.patch("/fee-heads/{hid}")
def edit_head(hid: int, body: HeadIn, ctx: Ctx = Depends(admin_ctx)):
    h = get_or_404(ctx.db, m.FeeHead, hid, "Fee type")
    for k, v in body.model_dump().items():
        setattr(h, k, v)
    ctx.audit("update", "fee_head", h.id, f"{h.name} Rs {h.amount}")
    ctx.db.commit()
    return {"ok": True}


# ───── monthly generation ─────
def _due_date(sch: m.School, y: int, mo: int) -> date:
    start, end = month_bounds(y, mo)
    return min(date(y, mo, max(1, sch.fee_due_day or 10)) if (sch.fee_due_day or 10) <= end.day else end, end)


def _build_lines(sch, cls: m.SchoolClass, st: m.Student, heads: list[m.FeeHead], sibling_rank: int):
    lines = []
    base_tuition = st.tuition_override if st.tuition_override is not None else (cls.tuition_fee or 0)
    if base_tuition:
        lines.append(("Tuition fee", base_tuition))
    chosen = {}
    for h in heads:   # class-specific head replaces an "all classes" head with the same name
        if h.class_id not in (None, cls.id) or (h.campus_id and h.campus_id != cls.campus_id):
            continue
        if h.name.lower() not in chosen or h.class_id:
            chosen[h.name.lower()] = h
    for h in sorted(chosen.values(), key=lambda h: h.name):
        lines.append((h.name, h.amount))
    if st.transport_fee:
        lines.append((f"Transport{(' · ' + st.transport_route) if st.transport_route else ''}"[:100], st.transport_fee))
    tuition = base_tuition
    if sch.sibling_discount and sibling_rank > 0 and tuition:
        lines.append((f"Sibling discount {sch.sibling_discount}%", -round(tuition * sch.sibling_discount / 100)))
        tuition -= round(tuition * sch.sibling_discount / 100)
    if st.concession:
        lines.append((f"Concession{(' · ' + st.concession_reason) if st.concession_reason else ''}"[:100],
                      -min(st.concession, tuition)))
    return lines


class GenerateIn(BaseModel):
    period: str
    class_ids: list[int] = []
    due_date: date | None = None
    commit: bool = False


@router.post("/fees/generate")
def generate(body: GenerateIn, ctx: Ctx = Depends(office_ctx)):
    """Preview (commit=false) then create monthly vouchers. Safe to run again — only fills gaps."""
    db = ctx.db
    y, mo = parse_period(body.period)
    period = f"{y}-{mo:02d}"
    sch = school(db)
    due = body.due_date or _due_date(sch, y, mo)
    stmt = (select(m.Student, m.Enrollment).join(m.Enrollment)
            .where(m.Enrollment.year_id == ctx.year.id, m.Student.status == "active"))
    stmt = ctx.section_query_filter(stmt, m.Enrollment.section_id)
    if body.class_ids:
        stmt = stmt.where(m.Enrollment.section_id.in_(select(m.Section.id).where(m.Section.class_id.in_(body.class_ids))))
    rows = db.execute(stmt).all()
    already = set(db.scalars(select(m.Invoice.student_id).where(m.Invoice.period == period)).all())
    heads = db.scalars(select(m.FeeHead).where(m.FeeHead.is_active.is_(True), m.FeeHead.frequency == "monthly")).all()
    # sibling order: eldest-admitted active sibling pays full
    sib_rank = {}
    fam = defaultdict(list)
    for st, _ in rows:
        if st.guardian_id:
            fam[st.guardian_id].append(st)
    for kids in fam.values():
        for i, k in enumerate(sorted(kids, key=lambda s: (s.admission_date or date.min, s.id))):
            sib_rank[k.id] = i
    plan, skipped_free = [], 0
    for st, en in rows:
        if st.id in already:
            continue
        cls = en.section.school_class
        lines = _build_lines(sch, cls, st, heads, sib_rank.get(st.id, 0))
        total = sum(a for _, a in lines)
        if total <= 0:
            skipped_free += 1
            continue
        plan.append((st, en, lines, total))
    result = {"period": period, "label": period_label(period), "due_date": due.isoformat(),
              "to_create": len(plan), "already_billed": len(already & {st.id for st, _ in rows}),
              "skipped_free": skipped_free, "total_amount": sum(p[3] for p in plan),
              "sample": [{"name": st.name, "section": en.section.label, "lines": [{"label": l, "amount": a} for l, a in lines],
                          "total": total} for st, en, lines, total in plan[:3]]}
    if not body.commit:
        return result
    num = next_number(db, m.Invoice, m.Invoice.number, "INV-", 6)
    n = int(num[4:])
    for st, en, lines, total in plan:
        inv = m.Invoice(number=f"INV-{n:06d}", student_id=st.id, section_id=en.section_id, period=period,
                        title=f"Fee for {period_label(period)}", due_date=due, total=total,
                        issue_date=max(date(y, mo, 1), date.today()))
        inv.lines = [m.InvoiceLine(label=l, amount=a) for l, a in lines]
        db.add(inv)
        n += 1
    ctx.audit("generate", "invoice", None, f"{len(plan)} vouchers for {period_label(period)} · Rs {result['total_amount']:,}")
    db.commit()
    return result | {"created": len(plan)}


class ChargeIn(BaseModel):
    label: str = Field(min_length=2, max_length=100)
    amount: int = Field(gt=0)
    due_date: date
    class_ids: list[int] = []
    student_ids: list[int] = []
    commit: bool = False


@router.post("/fees/charge")
def one_off_charge(body: ChargeIn, ctx: Ctx = Depends(office_ctx)):
    """Exam fee, annual charges, trips… billed to whole classes or chosen students."""
    db = ctx.db
    stmt = (select(m.Student, m.Enrollment).join(m.Enrollment)
            .where(m.Enrollment.year_id == ctx.year.id, m.Student.status == "active"))
    stmt = ctx.section_query_filter(stmt, m.Enrollment.section_id)
    if body.student_ids:
        stmt = stmt.where(m.Student.id.in_(body.student_ids))
    elif body.class_ids:
        stmt = stmt.where(m.Enrollment.section_id.in_(select(m.Section.id).where(m.Section.class_id.in_(body.class_ids))))
    else:
        raise HTTPException(422, "Choose classes or students to charge.")
    rows = db.execute(stmt).all()
    if not body.commit:
        return {"to_create": len(rows), "total_amount": len(rows) * body.amount}
    n = int(next_number(db, m.Invoice, m.Invoice.number, "INV-", 6)[4:])
    for st, en in rows:
        inv = m.Invoice(number=f"INV-{n:06d}", student_id=st.id, section_id=en.section_id, title=body.label,
                        due_date=body.due_date, total=body.amount)
        inv.lines = [m.InvoiceLine(label=body.label, amount=body.amount)]
        db.add(inv)
        n += 1
    ctx.audit("charge", "invoice", None, f"{body.label} Rs {body.amount} × {len(rows)}")
    db.commit()
    return {"created": len(rows), "total_amount": len(rows) * body.amount}


# ───── invoices ─────
@router.get("/invoices")
def list_invoices(ctx: Ctx = Depends(office_ctx), period: str = "", status: str = "", section_id: int | None = None,
                  q: str = "", limit: int = 100, offset: int = 0):
    db = ctx.db
    today = date.today()
    stmt = select(m.Invoice, m.Student).join(m.Student, m.Student.id == m.Invoice.student_id)
    stmt = ctx.section_query_filter(stmt, m.Invoice.section_id)
    if period:
        stmt = stmt.where(m.Invoice.period == period)
    if section_id:
        stmt = stmt.where(m.Invoice.section_id == section_id)
    if q.strip():
        t = f"%{q.strip()}%"
        stmt = stmt.where(or_(m.Student.name.ilike(t), m.Student.admission_no.ilike(t), m.Invoice.number.ilike(t)))
    if status == "paid":
        stmt = stmt.where(m.Invoice.paid >= m.Invoice.total, m.Invoice.cancelled.is_(False))
    elif status == "open":
        stmt = stmt.where(m.Invoice.paid < m.Invoice.total, m.Invoice.cancelled.is_(False))
    elif status == "overdue":
        stmt = stmt.where(m.Invoice.paid < m.Invoice.total, m.Invoice.cancelled.is_(False), m.Invoice.due_date < today)
    elif status == "cancelled":
        stmt = stmt.where(m.Invoice.cancelled.is_(True))
    agg = db.execute(stmt.where(m.Invoice.cancelled.is_(False)).with_only_columns(
        func.count(), func.coalesce(func.sum(m.Invoice.total), 0), func.coalesce(func.sum(m.Invoice.paid), 0))).one()
    labels = {}
    rows = db.execute(stmt.order_by(m.Invoice.due_date.desc(), m.Student.name).limit(min(limit, 500)).offset(offset)).all()
    for i, _ in rows:
        if i.section_id and i.section_id not in labels:
            labels[i.section_id] = i.section.label if i.section else ""
    return {"total": agg[0], "sum_total": agg[1], "sum_paid": agg[2],
            "items": [inv_row(i, today) | {"student": s.name, "admission_no": s.admission_no,
                                           "section": labels.get(i.section_id, "")} for i, s in rows]}


@router.get("/invoices/print")
def printable(ctx: Ctx = Depends(office_ctx), ids: str = "", period: str = "", section_id: int | None = None):
    """Data for bank challans (3 copies per voucher)."""
    db = ctx.db
    stmt = select(m.Invoice).where(m.Invoice.cancelled.is_(False))
    if ids:
        stmt = stmt.where(m.Invoice.id.in_([int(x) for x in ids.split(",") if x.strip().isdigit()]))
    elif period:
        stmt = stmt.where(m.Invoice.period == period)
        if section_id:
            stmt = stmt.where(m.Invoice.section_id == section_id)
    else:
        raise HTTPException(422, "Choose vouchers to print.")
    stmt = ctx.section_query_filter(stmt, m.Invoice.section_id)
    sch = school(db)
    rows = db.scalars(stmt.order_by(m.Invoice.section_id, m.Invoice.number).limit(1500)).all()
    prev = defaultdict(int)
    for sid, bal in db.execute(select(m.Invoice.student_id, func.sum(m.Invoice.total - m.Invoice.paid)).where(
            m.Invoice.cancelled.is_(False), m.Invoice.student_id.in_([r.student_id for r in rows] or [-1]),
            m.Invoice.paid < m.Invoice.total).group_by(m.Invoice.student_id)):
        prev[sid] = bal
    return {"school": {"name": sch.name, "address": sch.address, "phone": sch.phone, "logo": sch.logo,
                       "bank_name": sch.bank_name, "bank_title": sch.bank_title, "bank_account": sch.bank_account,
                       "bank_iban": sch.bank_iban, "note": sch.challan_note, "late_fee": sch.late_fee},
            "invoices": [inv_row(i, lines=True) | {
                "student": i.student.name, "father_name": i.student.father_name, "admission_no": i.student.admission_no,
                "section": i.section.label if i.section else "",
                "arrears": max(prev[i.student_id] - i.balance, 0)} for i in rows]}


@router.get("/invoices/{iid}")
def invoice(iid: int, ctx: Ctx = Depends(get_ctx)):
    db = ctx.db
    i = get_or_404(db, m.Invoice, iid, "Voucher")
    if ctx.role in ("teacher",):
        raise HTTPException(403, "You don't have access to this.")
    ctx.ensure_student(i.student_id)
    pays = db.scalars(select(m.Payment).where(m.Payment.invoice_id == iid).order_by(m.Payment.received_on)).all()
    return inv_row(i, lines=True) | {"student": i.student.name, "admission_no": i.student.admission_no,
                                     "payments": [{"receipt_no": p.receipt_no, "amount": p.amount, "method": p.method,
                                                   "on": p.received_on.isoformat(), "voided": p.voided} for p in pays]}


class AdjustIn(BaseModel):
    label: str = Field(min_length=2, max_length=100)
    amount: int   # negative = waiver/discount


@router.post("/invoices/{iid}/adjust")
def adjust(iid: int, body: AdjustIn, ctx: Ctx = Depends(admin_ctx)):
    i = get_or_404(ctx.db, m.Invoice, iid, "Voucher")
    if i.cancelled:
        raise HTTPException(409, "This voucher is cancelled.")
    if i.total + body.amount < i.paid:
        raise HTTPException(409, f"Rs {i.paid:,} is already paid; the voucher can't go below that.")
    i.lines.append(m.InvoiceLine(label=body.label, amount=body.amount))
    i.total += body.amount
    ctx.audit("adjust", "invoice", i.id, f"{i.number}: {body.label} {body.amount:+,}")
    ctx.db.commit()
    return inv_row(i)


class CancelIn(BaseModel):
    reason: str = Field(min_length=3, max_length=200)


@router.post("/invoices/{iid}/cancel")
def cancel(iid: int, body: CancelIn, ctx: Ctx = Depends(admin_ctx)):
    i = get_or_404(ctx.db, m.Invoice, iid, "Voucher")
    if i.paid:
        raise HTTPException(409, "This voucher has payments. Void the receipt first.")
    i.cancelled = True
    ctx.audit("cancel", "invoice", i.id, f"{i.number}: {body.reason}")
    ctx.db.commit()
    return {"ok": True}


# ───── student account & collection ─────
@router.get("/fees/student/{sid}")
def student_account(sid: int, ctx: Ctx = Depends(get_ctx)):
    db = ctx.db
    if ctx.role == "teacher":
        raise HTTPException(403, "You don't have access to this.")
    ctx.ensure_student(sid)
    st = get_or_404(db, m.Student, sid, "Student")
    today = date.today()
    invs = db.scalars(select(m.Invoice).where(m.Invoice.student_id == sid).order_by(m.Invoice.due_date.desc())).all()
    receipts = {}
    for p in db.scalars(select(m.Payment).where(m.Payment.student_id == sid).order_by(m.Payment.created_at.desc())):
        r = receipts.setdefault(p.receipt_no, {"receipt_no": p.receipt_no, "on": p.received_on.isoformat(), "amount": 0,
                                               "method": p.method, "reference": p.reference, "voided": p.voided,
                                               "items": []})
        r["amount"] += p.amount
        r["items"].append(p.invoice.title)
    en = db.scalar(select(m.Enrollment).where(m.Enrollment.student_id == sid, m.Enrollment.year_id == ctx.year.id))
    return {"student": {"id": st.id, "name": st.name, "admission_no": st.admission_no, "father_name": st.father_name,
                        "section": en.section.label if en else None, "status": st.status,
                        "concession": st.concession, "phone": st.guardian.phone if st.guardian else st.phone},
            "balance": sum(i.balance for i in invs),
            "overdue": sum(i.balance for i in invs if i.due_date < today),
            "invoices": [inv_row(i, today, lines=True) for i in invs],
            "receipts": list(receipts.values()), "methods": METHODS}


class CollectIn(BaseModel):
    student_id: int
    amount: int = Field(gt=0)
    method: str = "Cash"
    reference: str = ""
    on: date | None = None
    invoice_ids: list[int] = []


def receipt_payload(db, receipt_no: str):
    pays = db.scalars(select(m.Payment).where(m.Payment.receipt_no == receipt_no)).all()
    if not pays:
        raise HTTPException(404, "Receipt not found.")
    st = pays[0].student
    sch = school(db)
    bal = db.scalar(select(func.coalesce(func.sum(m.Invoice.total - m.Invoice.paid), 0)).where(
        m.Invoice.student_id == st.id, m.Invoice.cancelled.is_(False), m.Invoice.paid < m.Invoice.total))
    en = db.scalar(select(m.Enrollment).where(m.Enrollment.student_id == st.id).order_by(m.Enrollment.year_id.desc()))
    return {"receipt_no": receipt_no, "on": pays[0].received_on.isoformat(), "method": pays[0].method,
            "reference": pays[0].reference, "voided": pays[0].voided, "void_reason": pays[0].void_reason,
            "received_by": pays[0].receiver.name if pays[0].receiver else "",
            "student": {"id": st.id, "name": st.name, "father_name": st.father_name, "admission_no": st.admission_no,
                        "section": en.section.label if en else ""},
            "items": [{"invoice": p.invoice.number, "title": p.invoice.title, "amount": p.amount} for p in pays],
            "total": sum(p.amount for p in pays), "balance_after": bal,
            "school": {"name": sch.name, "address": sch.address, "phone": sch.phone, "logo": sch.logo}}


@router.post("/fees/collect")
def collect(body: CollectIn, ctx: Ctx = Depends(office_ctx)):
    db = ctx.db
    st = get_or_404(db, m.Student, body.student_id, "Student")
    stmt = select(m.Invoice).where(m.Invoice.student_id == st.id, m.Invoice.cancelled.is_(False),
                                   m.Invoice.paid < m.Invoice.total)
    if body.invoice_ids:
        stmt = stmt.where(m.Invoice.id.in_(body.invoice_ids))
    open_ = db.scalars(stmt.order_by(m.Invoice.due_date, m.Invoice.id)).all()
    outstanding = sum(i.balance for i in open_)
    if not open_:
        raise HTTPException(409, f"{st.name} has nothing due. Generate the voucher first for advance payments.")
    if body.amount > outstanding:
        raise HTTPException(409, f"Rs {body.amount:,} is more than the Rs {outstanding:,} due.")
    on = body.on or date.today()
    if on > date.today():
        raise HTTPException(422, "Payment date can't be in the future.")
    receipt = next_number(db, m.Payment, m.Payment.receipt_no, "RCT-", 6)
    left = body.amount
    for inv in open_:
        if left <= 0:
            break
        take = min(left, inv.balance)
        inv.paid += take
        left -= take
        db.add(m.Payment(receipt_no=receipt, invoice_id=inv.id, student_id=st.id, amount=take,
                         method=body.method if body.method in METHODS else "Cash", reference=body.reference.strip()[:80],
                         received_on=on, received_by=ctx.user.id))
    ctx.audit("collect", "payment", st.id, f"{receipt}: Rs {body.amount:,} from {st.name} ({body.method})")
    db.commit()
    return receipt_payload(db, receipt)


@router.get("/receipts/{rno}")
def receipt(rno: str, ctx: Ctx = Depends(get_ctx)):
    data = receipt_payload(ctx.db, rno)
    if ctx.role == "teacher":
        raise HTTPException(403, "You don't have access to this.")
    ctx.ensure_student(data["student"]["id"])
    return data


class VoidIn(BaseModel):
    reason: str = Field(min_length=3, max_length=200)


@router.post("/receipts/{rno}/void")
def void_receipt(rno: str, body: VoidIn, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    pays = db.scalars(select(m.Payment).where(m.Payment.receipt_no == rno)).all()
    if not pays:
        raise HTTPException(404, "Receipt not found.")
    if pays[0].voided:
        raise HTTPException(409, "This receipt is already void.")
    for p in pays:
        p.voided, p.void_reason = True, body.reason
        p.invoice.paid -= p.amount
    ctx.audit("void", "payment", pays[0].student_id, f"{rno} voided: {body.reason}")
    db.commit()
    return {"ok": True}


# ───── dues, summaries ─────
@router.get("/fees/defaulters")
def defaulters(ctx: Ctx = Depends(office_ctx), min_due: int = 1, min_months: int = 1, section_id: int | None = None):
    db = ctx.db
    today = date.today()
    stmt = (select(m.Invoice.student_id, func.sum(m.Invoice.total - m.Invoice.paid), func.count(), func.min(m.Invoice.due_date))
            .where(m.Invoice.cancelled.is_(False), m.Invoice.paid < m.Invoice.total, m.Invoice.due_date < today)
            .group_by(m.Invoice.student_id))
    stmt = ctx.section_query_filter(stmt, m.Invoice.section_id)
    if section_id:
        stmt = stmt.where(m.Invoice.section_id == section_id)
    rows = [r for r in db.execute(stmt) if r[1] >= min_due and r[2] >= min_months]
    students = {s.id: s for s in db.scalars(select(m.Student).where(m.Student.id.in_([r[0] for r in rows] or [-1])))}
    secs = dict(db.execute(select(m.Enrollment.student_id, m.Enrollment.section_id).where(
        m.Enrollment.year_id == ctx.year.id, m.Enrollment.student_id.in_(list(students) or [-1]))).all())
    from app.util import sections_label_map
    labels = sections_label_map(db)
    last_paid = dict(db.execute(select(m.Payment.student_id, func.max(m.Payment.received_on)).where(
        m.Payment.student_id.in_(list(students) or [-1]), m.Payment.voided.is_(False)).group_by(m.Payment.student_id)).all())
    out = []
    for sid, due, n, oldest in rows:
        s = students[sid]
        out.append({"id": sid, "name": s.name, "admission_no": s.admission_no, "father_name": s.father_name,
                    "phone": s.guardian.phone if s.guardian else s.phone, "section": labels.get(secs.get(sid), "—"),
                    "status": s.status, "due": due, "vouchers": n, "oldest_due": oldest.isoformat(),
                    "days_overdue": (today - oldest).days,
                    "last_paid": last_paid[sid].isoformat() if sid in last_paid else None})
    out.sort(key=lambda r: -r["due"])
    return {"items": out, "total_due": sum(r["due"] for r in out), "count": len(out)}


@router.post("/fees/late-fees")
def apply_late_fees(ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    sch = school(db)
    if not sch.late_fee:
        raise HTTPException(409, "Set a late fee amount in Settings first.")
    today = date.today()
    stmt = select(m.Invoice).where(m.Invoice.cancelled.is_(False), m.Invoice.paid < m.Invoice.total,
                                   m.Invoice.due_date < today, m.Invoice.period.isnot(None))
    stmt = ctx.section_query_filter(stmt, m.Invoice.section_id)
    n = 0
    for inv in db.scalars(stmt):
        if any(ln.label == "Late payment fine" for ln in inv.lines):
            continue
        inv.lines.append(m.InvoiceLine(label="Late payment fine", amount=sch.late_fee))
        inv.total += sch.late_fee
        n += 1
    ctx.audit("late_fee", "invoice", None, f"Late fine Rs {sch.late_fee} added to {n} vouchers")
    db.commit()
    return {"applied": n, "amount": n * sch.late_fee}


@router.get("/fees/summary")
def summary(ctx: Ctx = Depends(office_ctx), month: str | None = None):
    db = ctx.db
    y, mo = parse_period(month) if month else (date.today().year, date.today().month)
    period = f"{y}-{mo:02d}"
    start, end = month_bounds(y, mo)
    today = date.today()

    def scoped(stmt, col=m.Invoice.section_id):
        return ctx.section_query_filter(stmt, col)

    billed, billed_paid, n_inv = db.execute(scoped(select(
        func.coalesce(func.sum(m.Invoice.total), 0), func.coalesce(func.sum(m.Invoice.paid), 0), func.count())
        .where(m.Invoice.period == period, m.Invoice.cancelled.is_(False)))).one()
    pq = (select(m.Payment.received_on, m.Payment.method, func.sum(m.Payment.amount))
          .join(m.Invoice, m.Invoice.id == m.Payment.invoice_id)
          .where(m.Payment.voided.is_(False), m.Payment.received_on >= start, m.Payment.received_on <= end)
          .group_by(m.Payment.received_on, m.Payment.method))
    daily, by_method, collected = defaultdict(int), defaultdict(int), 0
    for d, meth, amt in db.execute(scoped(pq)):
        daily[d.isoformat()] += amt
        by_method[meth] += amt
        collected += amt
    outstanding, overdue = db.execute(scoped(select(
        func.coalesce(func.sum(m.Invoice.total - m.Invoice.paid), 0),
        func.coalesce(func.sum(case((m.Invoice.due_date < today, m.Invoice.total - m.Invoice.paid), else_=0)), 0))
        .where(m.Invoice.cancelled.is_(False), m.Invoice.paid < m.Invoice.total))).one()
    by_class = []
    for cname, tot, paid, n in db.execute(scoped(
            select(m.SchoolClass.name, func.sum(m.Invoice.total), func.sum(m.Invoice.paid), func.count())
            .join(m.Section, m.Section.id == m.Invoice.section_id).join(m.SchoolClass)
            .where(m.Invoice.period == period, m.Invoice.cancelled.is_(False))
            .group_by(m.SchoolClass.id).order_by(m.SchoolClass.level))):
        by_class.append({"class": cname, "billed": tot, "paid": paid, "vouchers": n, "rate": pct(paid, tot, 0)})
    trend = []
    for k in range(5, -1, -1):
        yy, mm = (y, mo - k) if mo - k > 0 else (y - 1, mo - k + 12)
        s2, e2 = month_bounds(yy, mm)
        c = db.scalar(scoped(select(func.coalesce(func.sum(m.Payment.amount), 0)).join(m.Invoice, m.Invoice.id == m.Payment.invoice_id)
                             .where(m.Payment.voided.is_(False), m.Payment.received_on >= s2, m.Payment.received_on <= e2)))
        b = db.scalar(scoped(select(func.coalesce(func.sum(m.Invoice.total), 0)).where(
            m.Invoice.period == f"{yy}-{mm:02d}", m.Invoice.cancelled.is_(False))))
        trend.append({"period": f"{yy}-{mm:02d}", "collected": c, "billed": b})
    return {"period": period, "label": period_label(period), "billed": billed, "billed_paid": billed_paid,
            "vouchers": n_inv, "recovery": pct(billed_paid, billed, 0), "collected": collected,
            "outstanding": outstanding, "overdue": overdue, "by_method": dict(by_method),
            "daily": [{"date": k, "amount": v} for k, v in sorted(daily.items())],
            "by_class": by_class, "trend": trend}


@router.get("/fees/daybook")
def daybook(on: date, ctx: Ctx = Depends(office_ctx)):
    """Cash closing for one day: every receipt, grouped totals by method and by person."""
    db = ctx.db
    stmt = (select(m.Payment).join(m.Invoice, m.Invoice.id == m.Payment.invoice_id)
            .where(m.Payment.received_on == on).order_by(m.Payment.created_at))
    stmt = ctx.section_query_filter(stmt, m.Invoice.section_id)
    receipts = {}
    for p in db.scalars(stmt):
        r = receipts.setdefault(p.receipt_no, {"receipt_no": p.receipt_no, "student": p.student.name,
                                               "admission_no": p.student.admission_no, "method": p.method,
                                               "reference": p.reference, "amount": 0, "voided": p.voided,
                                               "by": p.receiver.name if p.receiver else "",
                                               "time": p.created_at.strftime("%H:%M")})
        r["amount"] += p.amount
    rows = list(receipts.values())
    by_method, by_user = defaultdict(int), defaultdict(int)
    for r in rows:
        if not r["voided"]:
            by_method[r["method"]] += r["amount"]
            by_user[r["by"]] += r["amount"]
    return {"date": on.isoformat(), "receipts": rows, "total": sum(by_method.values()),
            "by_method": dict(by_method), "by_user": dict(by_user)}
