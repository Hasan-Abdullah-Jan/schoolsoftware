"""Office tools: account heads, other income, cash book, certificates, yearly fee record,
date sheets and year-end promotion."""
from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, select
from sqlalchemy.exc import IntegrityError

from app import models as m
from app.deps import Ctx, admin_ctx, get_ctx, office_ctx, staff_ctx
from app.util import MONTHS, get_or_404, month_bounds, next_number, parse_period, period_label, school

router = APIRouter(prefix="/api", tags=["office"])

DEFAULT_HEADS = {
    "expense": ["Salaries", "Electricity bill", "Gas bill", "Water bill", "Internet & phone", "Rent", "Maintenance",
                "Stationery", "Printing", "Refreshments", "Transport & fuel", "Events", "Marketing", "Welfare",
                "Taxes & fees", "Equipment", "Other"],
    "income": ["Canteen", "Uniform sales", "Books & stationery sales", "Donations", "Admission forms",
               "Rent received", "Other"],
}


def ensure_heads(db):
    if not db.scalar(select(func.count()).select_from(m.AccountHead)):
        for kind, names in DEFAULT_HEADS.items():
            for n in names:
                db.add(m.AccountHead(name=n, kind=kind))
        db.flush()


def is_cash(method: str) -> bool:
    return (method or "Cash").lower() == "cash"


# ───── account heads ─────
@router.get("/account-heads")
def heads(ctx: Ctx = Depends(office_ctx), kind: str = "expense"):
    ensure_heads(ctx.db)
    ctx.db.commit()
    rows = ctx.db.scalars(select(m.AccountHead).where(m.AccountHead.kind == kind).order_by(m.AccountHead.name))
    return [{"id": h.id, "name": h.name, "kind": h.kind, "is_active": h.is_active} for h in rows]


class HeadIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    kind: str = "expense"
    is_active: bool = True


@router.post("/account-heads")
def add_head(body: HeadIn, ctx: Ctx = Depends(office_ctx)):
    if body.kind not in ("expense", "income"):
        raise HTTPException(422, "Kind must be expense or income.")
    h = m.AccountHead(name=body.name.strip(), kind=body.kind, is_active=body.is_active)
    ctx.db.add(h)
    try:
        ctx.db.flush()
    except IntegrityError:
        raise HTTPException(409, f"“{body.name}” already exists.")
    ctx.audit("create", "account_head", h.id, f"{h.kind} head: {h.name}")
    ctx.db.commit()
    return {"id": h.id}


@router.patch("/account-heads/{hid}")
def edit_head(hid: int, body: HeadIn, ctx: Ctx = Depends(office_ctx)):
    h = get_or_404(ctx.db, m.AccountHead, hid, "Head")
    if h.name == "Salaries" and body.name.strip() != "Salaries":
        raise HTTPException(409, "The Salaries head is used by payroll and can't be renamed.")
    old = h.name
    h.name, h.is_active = body.name.strip(), body.is_active
    try:
        ctx.db.flush()
    except IntegrityError:
        raise HTTPException(409, f"“{body.name}” already exists.")
    if old != h.name:   # keep past entries under the renamed head
        model, col = (m.Expense, m.Expense.category) if h.kind == "expense" else (m.OtherIncome, m.OtherIncome.head)
        for row in ctx.db.scalars(select(model).where(col == old)):
            setattr(row, "category" if h.kind == "expense" else "head", h.name)
    ctx.audit("update", "account_head", h.id, f"{old} → {h.name}")
    ctx.db.commit()
    return {"ok": True}


# ───── other income ─────
@router.get("/other-income")
def other_income(ctx: Ctx = Depends(office_ctx), month: str | None = None):
    y, mo = parse_period(month) if month else (date.today().year, date.today().month)
    s, e = month_bounds(y, mo)
    stmt = ctx.campus_filter(select(m.OtherIncome).where(m.OtherIncome.on >= s, m.OtherIncome.on <= e)
                             .order_by(m.OtherIncome.on.desc(), m.OtherIncome.id.desc()), m.OtherIncome.campus_id)
    rows = ctx.db.scalars(stmt).all()
    by = defaultdict(int)
    for r in rows:
        by[r.head] += r.amount
    return {"month": f"{y}-{mo:02d}", "total": sum(by.values()),
            "by_head": sorted([{"head": k, "amount": v} for k, v in by.items()], key=lambda r: -r["amount"]),
            "items": [{"id": r.id, "on": r.on.isoformat(), "head": r.head, "description": r.description,
                       "received_from": r.received_from, "amount": r.amount, "method": r.method} for r in rows]}


class IncomeIn(BaseModel):
    on: date
    head: str = Field(min_length=2, max_length=80)
    description: str = ""
    received_from: str = ""
    amount: int = Field(gt=0)
    method: str = "Cash"


@router.post("/other-income")
def add_income(body: IncomeIn, ctx: Ctx = Depends(office_ctx)):
    if body.on > date.today():
        raise HTTPException(422, "Date can't be in the future.")
    r = m.OtherIncome(**body.model_dump(), recorded_by=ctx.user.id, campus_id=ctx.campus_id)
    ctx.db.add(r)
    ctx.db.flush()
    ctx.audit("create", "other_income", r.id, f"{r.head}: Rs {r.amount:,} {r.description}")
    ctx.db.commit()
    return {"id": r.id}


@router.delete("/other-income/{iid}")
def delete_income(iid: int, ctx: Ctx = Depends(admin_ctx)):
    r = get_or_404(ctx.db, m.OtherIncome, iid, "Entry")
    ctx.audit("delete", "other_income", iid, f"{r.head}: Rs {r.amount:,} {r.description}")
    ctx.db.delete(r)
    ctx.db.commit()
    return {"ok": True}


# ───── cash book: cash in hand & bank, day by day ─────
def _movements(ctx: Ctx, start: date | None, end: date):
    """Yields (day, kind, method, amount) for fees in, other income in, expenses out."""
    db = ctx.db
    fq = (select(m.Payment.received_on, m.Payment.method, func.sum(m.Payment.amount))
          .join(m.Invoice, m.Invoice.id == m.Payment.invoice_id)
          .where(m.Payment.voided.is_(False), m.Payment.received_on <= end)
          .group_by(m.Payment.received_on, m.Payment.method))
    if start:
        fq = fq.where(m.Payment.received_on >= start)
    for d, meth, amt in db.execute(ctx.section_query_filter(fq, m.Invoice.section_id)):
        yield d, "fees", meth, amt
    iq = select(m.OtherIncome.on, m.OtherIncome.method, func.sum(m.OtherIncome.amount)).where(
        m.OtherIncome.on <= end).group_by(m.OtherIncome.on, m.OtherIncome.method)
    if start:
        iq = iq.where(m.OtherIncome.on >= start)
    for d, meth, amt in db.execute(ctx.campus_filter(iq, m.OtherIncome.campus_id)):
        yield d, "income", meth, amt
    eq = select(m.Expense.on, m.Expense.method, func.sum(m.Expense.amount)).where(
        m.Expense.on <= end).group_by(m.Expense.on, m.Expense.method)
    if start:
        eq = eq.where(m.Expense.on >= start)
    for d, meth, amt in db.execute(ctx.campus_filter(eq, m.Expense.campus_id)):
        yield d, "expense", meth, amt
    tq = select(m.CashTransfer.on, m.CashTransfer.kind, func.sum(m.CashTransfer.amount)).where(
        m.CashTransfer.on <= end).group_by(m.CashTransfer.on, m.CashTransfer.kind)
    if start:
        tq = tq.where(m.CashTransfer.on >= start)
    for d, kind, amt in db.execute(ctx.campus_filter(tq, m.CashTransfer.campus_id)):
        yield d, "transfer", kind, amt


@router.get("/finance/cashbook")
def cashbook(ctx: Ctx = Depends(office_ctx), month: str | None = None):
    sch = school(ctx.db)
    y, mo = parse_period(month) if month else (date.today().year, date.today().month)
    start, end = month_bounds(y, mo)
    since = sch.opening_date
    cash, bank = sch.opening_cash or 0, sch.opening_bank or 0
    days = defaultdict(lambda: {"fees_cash": 0, "fees_bank": 0, "income_cash": 0, "income_bank": 0,
                                "expense_cash": 0, "expense_bank": 0, "deposited": 0})
    for d, kind, meth, amt in _movements(ctx, since, end):
        if kind == "transfer":   # deposit: cash → bank; withdrawal: bank → cash
            net = amt if meth == "deposit" else -amt
            if d < start:
                cash, bank = cash - net, bank + net
            else:
                days[d]["deposited"] += net
            continue
        sign = -1 if kind == "expense" else 1
        if d < start:
            if is_cash(meth):
                cash += sign * amt
            else:
                bank += sign * amt
            continue
        days[d][f"{kind if kind != 'fees' else 'fees'}_{'cash' if is_cash(meth) else 'bank'}"] += amt
    opening = {"cash": cash, "bank": bank}
    rows = []
    for d in sorted(days):
        r = days[d]
        cash += r["fees_cash"] + r["income_cash"] - r["expense_cash"] - r["deposited"]
        bank += r["fees_bank"] + r["income_bank"] - r["expense_bank"] + r["deposited"]
        rows.append({"date": d.isoformat(), **r, "closing_cash": cash, "closing_bank": bank})
    tot = {k: sum(r[k] for r in rows) for k in ("fees_cash", "fees_bank", "income_cash", "income_bank",
                                                "expense_cash", "expense_bank", "deposited")}
    transfers = [{"id": t.id, "on": t.on.isoformat(), "kind": t.kind, "amount": t.amount, "note": t.note}
                 for t in ctx.db.scalars(ctx.campus_filter(select(m.CashTransfer).where(
                     m.CashTransfer.on >= start, m.CashTransfer.on <= end).order_by(m.CashTransfer.on), m.CashTransfer.campus_id))]
    return {"month": f"{y}-{mo:02d}", "label": period_label(f"{y}-{mo:02d}"), "opening": opening,
            "closing": {"cash": cash, "bank": bank}, "rows": rows, "totals": tot, "transfers": transfers,
            "opening_set": bool(sch.opening_date), "opening_raw": {"cash": sch.opening_cash or 0, "bank": sch.opening_bank or 0}, "opening_date": sch.opening_date.isoformat() if sch.opening_date else None}


class TransferIn(BaseModel):
    on: date
    kind: str = "deposit"
    amount: int = Field(gt=0)
    note: str = ""


@router.post("/finance/transfer")
def add_transfer(body: TransferIn, ctx: Ctx = Depends(office_ctx)):
    if body.kind not in ("deposit", "withdrawal"):
        raise HTTPException(422, "Choose deposit or withdrawal.")
    if body.on > date.today():
        raise HTTPException(422, "Date can't be in the future.")
    t = m.CashTransfer(**body.model_dump(), recorded_by=ctx.user.id, campus_id=ctx.campus_id)
    ctx.db.add(t)
    ctx.db.flush()
    ctx.audit("create", "cash_transfer", t.id, f"{body.kind}: Rs {body.amount:,} {body.note}")
    ctx.db.commit()
    return {"id": t.id}


@router.delete("/finance/transfer/{tid}")
def delete_transfer(tid: int, ctx: Ctx = Depends(admin_ctx)):
    t = get_or_404(ctx.db, m.CashTransfer, tid, "Entry")
    ctx.audit("delete", "cash_transfer", tid, f"{t.kind}: Rs {t.amount:,}")
    ctx.db.delete(t)
    ctx.db.commit()
    return {"ok": True}


class OpeningIn(BaseModel):
    opening_cash: int
    opening_bank: int
    opening_date: date


@router.put("/finance/opening")
def set_opening(body: OpeningIn, ctx: Ctx = Depends(admin_ctx)):
    sch = school(ctx.db)
    sch.opening_cash, sch.opening_bank, sch.opening_date = body.opening_cash, body.opening_bank, body.opening_date
    ctx.audit("update", "settings", 1, f"Opening balances: cash {body.opening_cash:,}, bank {body.opening_bank:,} on {body.opening_date}")
    ctx.db.commit()
    return {"ok": True}


# ───── yearly fee record (students × months) ─────
@router.get("/fees/yearly")
def yearly(section_id: int, ctx: Ctx = Depends(office_ctx)):
    db = ctx.db
    ctx.ensure_section(section_id)
    y = ctx.year
    months, d = [], date(y.start_date.year, y.start_date.month, 1)
    while d <= y.end_date:
        months.append(f"{d.year}-{d.month:02d}")
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    roster = db.execute(select(m.Student.id, m.Student.name, m.Student.admission_no, m.Enrollment.roll_no)
                        .join(m.Enrollment).where(m.Enrollment.section_id == section_id, m.Enrollment.year_id == y.id)
                        .order_by(m.Enrollment.roll_no, m.Student.name)).all()
    ids = [r.id for r in roster]
    today = date.today()
    grid = defaultdict(dict)
    other = defaultdict(lambda: {"total": 0, "paid": 0})
    for inv in db.scalars(select(m.Invoice).where(m.Invoice.student_id.in_(ids or [-1]), m.Invoice.cancelled.is_(False),
                                                  m.Invoice.issue_date >= y.start_date - timedelta(days=31),
                                                  m.Invoice.issue_date <= y.end_date)):
        if inv.period in months:
            grid[inv.student_id][inv.period] = {"total": inv.total, "paid": inv.paid, "status": inv.status_on(today)}
        else:
            other[inv.student_id]["total"] += inv.total
            other[inv.student_id]["paid"] += inv.paid
    out = []
    for r in roster:
        g = grid[r.id]
        billed = sum(v["total"] for v in g.values()) + other[r.id]["total"]
        paid = sum(v["paid"] for v in g.values()) + other[r.id]["paid"]
        out.append({"id": r.id, "name": r.name, "admission_no": r.admission_no, "roll_no": r.roll_no, "months": g,
                    "other": other[r.id], "billed": billed, "paid": paid, "due": billed - paid})
    sec = db.get(m.Section, section_id)
    return {"section": sec.label, "year": y.name, "months": [{"period": p, "label": MONTHS[int(p[5:]) - 1][:3]} for p in months],
            "students": out, "totals": {"billed": sum(s["billed"] for s in out), "paid": sum(s["paid"] for s in out),
                                        "due": sum(s["due"] for s in out)}}


# ───── certificates ─────
CERT = {"leaving": ("SLC-", "School Leaving Certificate"), "character": ("CC-", "Character Certificate"),
        "bonafide": ("BC-", "Bonafide (Studying) Certificate")}


def _cert_row(c: m.Certificate):
    return {"id": c.id, "number": c.number, "kind": c.kind, "title": CERT[c.kind][1], "issued_on": c.issued_on.isoformat(),
            "student_id": c.student_id, "student": c.student.name, "admission_no": c.student.admission_no,
            "issued_by": c.issuer.name if c.issuer else "", "details": c.details or {}}


@router.get("/certificates")
def certificates(ctx: Ctx = Depends(admin_ctx), q: str = "", student_id: int | None = None):
    stmt = select(m.Certificate).join(m.Student).order_by(m.Certificate.id.desc()).limit(300)
    if q:
        stmt = stmt.where(m.Student.name.ilike(f"%{q}%") | m.Certificate.number.ilike(f"%{q}%") | m.Student.admission_no.ilike(f"%{q}%"))
    if student_id:
        stmt = stmt.where(m.Certificate.student_id == student_id)
    return [_cert_row(c) for c in ctx.db.scalars(stmt)]


class CertIn(BaseModel):
    student_id: int
    kind: str
    issued_on: date | None = None
    conduct: str = "Good"
    reason: str = ""            # leaving: reason for leaving / bonafide: purpose
    date_left: date | None = None
    remarks: str = ""
    ignore_dues: bool = False


@router.post("/certificates")
def issue(body: CertIn, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    if body.kind not in CERT:
        raise HTTPException(422, "Unknown certificate type.")
    st = get_or_404(db, m.Student, body.student_id, "Student")
    issued = body.issued_on or date.today()
    last = st.enrollments[-1] if st.enrollments else None
    details = {"conduct": body.conduct.strip() or "Good", "reason": body.reason.strip(), "remarks": body.remarks.strip(),
               "class": last.section.school_class.name if last else "", "section": last.section.label if last else "",
               "year": last.year.name if last else ""}
    if body.kind == "leaving":
        due = db.scalar(select(func.coalesce(func.sum(m.Invoice.total - m.Invoice.paid), 0)).where(
            m.Invoice.student_id == st.id, m.Invoice.cancelled.is_(False), m.Invoice.paid < m.Invoice.total,
            m.Invoice.issue_date <= (body.date_left or issued)))
        if due and not body.ignore_dues:
            raise HTTPException(409, {"message": f"{st.name} still owes Rs {due:,}.", "due": due})
        if not body.reason.strip():
            raise HTTPException(422, "Write the reason for leaving.")
        left = body.date_left or issued
        details |= {"date_left": left.isoformat(), "dues_at_issue": due}
        if st.status == "active":   # issuing a leaving certificate withdraws the student
            st.status, st.left_on, st.left_reason = "withdrawn", left, body.reason.strip()
            if last and last.year_id == ctx.year.id:
                last.outcome = "left"
            for inv in db.scalars(select(m.Invoice).where(m.Invoice.student_id == st.id, m.Invoice.paid == 0,
                                                          m.Invoice.cancelled.is_(False), m.Invoice.issue_date > left)):
                inv.cancelled = True
            u = db.scalar(select(m.User).where(m.User.student_id == st.id))
            if u:
                u.is_active = False
    elif st.status != "active" and body.kind == "bonafide":
        raise HTTPException(409, "A bonafide certificate is only for students currently studying here.")
    prefix = CERT[body.kind][0]
    c = m.Certificate(number=next_number(db, m.Certificate, m.Certificate.number, prefix, 4), student_id=st.id,
                      kind=body.kind, issued_on=issued, details=details, issued_by=ctx.user.id)
    db.add(c)
    db.flush()
    ctx.audit("issue", "certificate", st.id, f"{c.number} {CERT[body.kind][1]} for {st.name}")
    db.commit()
    return {"id": c.id, "number": c.number}


@router.get("/certificates/{cid}")
def certificate(cid: int, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    c = get_or_404(db, m.Certificate, cid, "Certificate")
    st = c.student
    first = st.enrollments[0] if st.enrollments else None
    sch = school(db)
    return _cert_row(c) | {
        "school": {"name": sch.name, "tagline": sch.tagline, "address": sch.address, "phone": sch.phone, "logo": sch.logo},
        "s": {"name": st.name, "father_name": st.father_name, "gender": st.gender, "admission_no": st.admission_no,
              "dob": st.dob.isoformat() if st.dob else None, "b_form": st.b_form, "religion": st.religion,
              "nationality": st.nationality, "admission_date": st.admission_date.isoformat() if st.admission_date else None,
              "admission_class": st.admission_class or (first.section.school_class.name if first else ""),
              "photo": st.photo}}


# ───── date sheets ─────
@router.get("/datesheet")
def datesheet(ctx: Ctx = Depends(get_ctx), exam_id: int | None = None, class_id: int | None = None):
    """Exam timetable. Students see their own class for every upcoming exam of the year."""
    db = ctx.db
    if ctx.role == "student":
        sec = db.get(m.Section, ctx.student_section_id) if ctx.student_section_id else None
        if not sec:
            return []
        class_id = sec.class_id
    stmt = select(m.Exam).where(m.Exam.year_id == ctx.year.id).order_by(m.Exam.start_date, m.Exam.id)
    if exam_id:
        stmt = stmt.where(m.Exam.id == exam_id)
    out = []
    names = {c.id: c.name for c in db.scalars(select(m.SchoolClass))}
    for e in db.scalars(stmt):
        q = select(m.ExamSubject).where(m.ExamSubject.exam_id == e.id)
        if class_id:
            q = q.where(m.ExamSubject.class_id == class_id)
        rows = db.scalars(q).all()
        by = defaultdict(list)
        for r in rows:
            by[r.class_id].append({"subject": r.subject.name, "subject_id": r.subject_id, "on": r.on.isoformat() if r.on else None,
                                   "max_marks": r.max_marks})
        classes = [{"class_id": cid, "class": names.get(cid, ""), "papers": sorted(v, key=lambda p: (p["on"] or "9999", p["subject"]))}
                   for cid, v in by.items()]
        if ctx.role == "student" and not any(p["on"] for c in classes for p in c["papers"]):
            continue
        out.append({"exam_id": e.id, "exam": e.name, "start_date": e.start_date.isoformat() if e.start_date else None,
                    "published": e.published, "classes": sorted(classes, key=lambda c: c["class"])})
    return out


class DateSheetIn(BaseModel):
    class_ids: list[int]
    papers: list[dict]   # [{subject_id, on}]


@router.put("/exams/{eid}/datesheet")
def set_datesheet(eid: int, body: DateSheetIn, ctx: Ctx = Depends(admin_ctx)):
    """Set paper dates for one or many classes at once (same date per subject)."""
    db = ctx.db
    e = get_or_404(db, m.Exam, eid, "Exam")
    when = {int(p["subject_id"]): (date.fromisoformat(p["on"]) if p.get("on") else None) for p in body.papers}
    n = 0
    for r in db.scalars(select(m.ExamSubject).where(m.ExamSubject.exam_id == eid, m.ExamSubject.class_id.in_(body.class_ids or [-1]))):
        if r.subject_id in when:
            r.on = when[r.subject_id]
            n += 1
    dated = [d for d in when.values() if d]
    if dated and (not e.start_date or min(dated) < e.start_date):
        e.start_date = min(dated)
    ctx.audit("update", "exam", eid, f"Date sheet for {e.name}: {n} papers")
    db.commit()
    return {"updated": n}


# ───── year-end promotion ─────
def _target_section(db, sec: m.Section):
    cls = sec.school_class
    nxt = db.scalar(select(m.SchoolClass).where(m.SchoolClass.campus_id == cls.campus_id, m.SchoolClass.level > cls.level)
                    .order_by(m.SchoolClass.level))
    if not nxt:
        return None
    same = next((s for s in nxt.sections if s.name == sec.name), None)
    return (same or (nxt.sections[0] if nxt.sections else None))


@router.get("/promotion/preview")
def promotion_preview(to_year_id: int, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    cur = ctx.year
    to = get_or_404(db, m.AcademicYear, to_year_id, "Academic year")
    if to.id == cur.id or to.start_date <= cur.start_date:
        raise HTTPException(422, "Choose a year that comes after the current one.")
    done = set(db.scalars(select(m.Enrollment.student_id).where(m.Enrollment.year_id == to.id)).all())
    out = []
    secs = db.scalars(ctx.section_query_filter(select(m.Section).join(m.SchoolClass)
                                               .order_by(m.SchoolClass.level, m.Section.name), m.Section.id)).all()
    for sec in secs:
        rows = db.execute(select(m.Student.id, m.Student.name, m.Enrollment.roll_no).join(m.Enrollment).where(
            m.Enrollment.section_id == sec.id, m.Enrollment.year_id == cur.id, m.Student.status == "active")
            .order_by(m.Enrollment.roll_no)).all()
        if not rows:
            continue
        tgt = _target_section(db, sec)
        out.append({"section_id": sec.id, "section": sec.label, "target_section_id": tgt.id if tgt else None,
                    "target": tgt.label if tgt else "Graduate",
                    "students": [{"id": r.id, "name": r.name, "roll_no": r.roll_no, "done": r.id in done} for r in rows]})
    return {"from": cur.name, "to": to.name, "sections": out}


class PromoteIn(BaseModel):
    to_year_id: int
    make_current: bool = True
    sections: list[dict]   # [{section_id, target_section_id|null, repeat_ids:[], leave_ids:[]}]


@router.post("/promotion/run")
def promotion_run(body: PromoteIn, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    cur = ctx.year
    to = get_or_404(db, m.AcademicYear, body.to_year_id, "Academic year")
    if to.id == cur.id or to.start_date <= cur.start_date:
        raise HTTPException(422, "Choose a year that comes after the current one.")
    done = set(db.scalars(select(m.Enrollment.student_id).where(m.Enrollment.year_id == to.id)).all())
    plan = defaultdict(list)   # target section -> [(name, student_id)]
    counts = defaultdict(int)
    for s in body.sections:
        sec = get_or_404(db, m.Section, int(s["section_id"]), "Section")
        target = int(s["target_section_id"]) if s.get("target_section_id") else None
        repeat, leave = set(map(int, s.get("repeat_ids", []))), set(map(int, s.get("leave_ids", [])))
        rows = db.execute(select(m.Student, m.Enrollment).join(m.Enrollment).where(
            m.Enrollment.section_id == sec.id, m.Enrollment.year_id == cur.id, m.Student.status == "active")).all()
        for st, en in rows:
            if st.id in done:
                continue
            if st.id in leave:
                st.status, st.left_on, st.left_reason, en.outcome = "withdrawn", cur.end_date, "Left at year end", "left"
                counts["left"] += 1
            elif st.id in repeat:
                plan[sec.id].append((st.name, st.id))
                en.outcome = "repeated"
                counts["repeated"] += 1
            elif target is None:
                st.status, st.left_on, st.left_reason, en.outcome = "graduated", cur.end_date, "Completed final class", "graduated"
                counts["graduated"] += 1
            else:
                plan[target].append((st.name, st.id))
                en.outcome = "promoted"
                counts["promoted"] += 1
    for sec_id, kids in plan.items():
        roll = db.scalar(select(func.max(m.Enrollment.roll_no)).where(m.Enrollment.section_id == sec_id,
                                                                      m.Enrollment.year_id == to.id)) or 0
        for name, sid in sorted(kids):
            roll += 1
            db.add(m.Enrollment(student_id=sid, year_id=to.id, section_id=sec_id, roll_no=roll))
    if body.make_current:
        for y in db.scalars(select(m.AcademicYear)):
            y.is_current = y.id == to.id
    for u in db.scalars(select(m.User).join(m.Student, m.Student.id == m.User.student_id).where(m.Student.status != "active")):
        u.is_active = False
    ctx.audit("promote", "year", to.id, f"{cur.name} → {to.name}: " + ", ".join(f"{v} {k}" for k, v in counts.items()))
    db.commit()
    return dict(counts) | {"to": to.name}
