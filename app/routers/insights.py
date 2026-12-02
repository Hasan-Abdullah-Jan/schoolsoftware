"""Role dashboards, early-intervention alerts, global search and the 'Ask' bar."""
import re
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, func, or_, select

from app import models as m
from app.deps import Ctx, get_ctx, staff_ctx
from app.services.insights import compute_alerts
from app.util import MONTHS, month_bounds, pct, school, sections_label_map

router = APIRouter(prefix="/api", tags=["insights"])


@router.get("/alerts")
def alerts(ctx: Ctx = Depends(staff_ctx)):
    return compute_alerts(ctx)


def _today_attendance(ctx: Ctx):
    db, today = ctx.db, date.today()
    secs = db.scalars(ctx.section_query_filter(select(m.Section.id), m.Section.id)).all()
    strength = dict(db.execute(select(m.Enrollment.section_id, func.count()).join(m.Student).where(
        m.Enrollment.year_id == ctx.year.id, m.Student.status == "active",
        m.Enrollment.section_id.in_(secs or [-1])).group_by(m.Enrollment.section_id)).all())
    rows = dict(db.execute(select(m.Attendance.status, func.count()).where(
        m.Attendance.on == today, m.Attendance.section_id.in_(secs or [-1])).group_by(m.Attendance.status)).all())
    marked_secs = set(db.scalars(select(m.Attendance.section_id).where(
        m.Attendance.on == today, m.Attendance.section_id.in_(secs or [-1])).distinct()).all())
    marked = sum(rows.values())
    present = rows.get("P", 0) + rows.get("L", 0) + rows.get("H", 0)
    need = [s for s in secs if strength.get(s)]
    return {"marked": marked, "present": present, "absent": rows.get("A", 0), "late": rows.get("L", 0),
            "percent": pct(present, marked), "sections_done": len(marked_secs & set(need)), "sections_total": len(need)}


def _upcoming(ctx: Ctx, days=30):
    today = date.today()
    return [{"title": e.title, "start": e.start.isoformat(), "end": e.end.isoformat(), "kind": e.kind}
            for e in ctx.db.scalars(select(m.Event).where(m.Event.end >= today, m.Event.start <= today + timedelta(days=days))
                                    .order_by(m.Event.start).limit(6))]


def _fee_month(ctx: Ctx):
    db, today = ctx.db, date.today()
    period = f"{today:%Y-%m}"
    start, end = month_bounds(today.year, today.month)

    def sc(stmt):
        return ctx.section_query_filter(stmt, m.Invoice.section_id)
    billed, paid = db.execute(sc(select(func.coalesce(func.sum(m.Invoice.total), 0), func.coalesce(func.sum(m.Invoice.paid), 0))
                                 .where(m.Invoice.period == period, m.Invoice.cancelled.is_(False)))).one()
    collected = db.scalar(sc(select(func.coalesce(func.sum(m.Payment.amount), 0)).join(m.Invoice, m.Invoice.id == m.Payment.invoice_id)
                             .where(m.Payment.voided.is_(False), m.Payment.received_on >= start, m.Payment.received_on <= end)))
    today_c = db.scalar(sc(select(func.coalesce(func.sum(m.Payment.amount), 0)).join(m.Invoice, m.Invoice.id == m.Payment.invoice_id)
                           .where(m.Payment.voided.is_(False), m.Payment.received_on == today)))
    overdue = db.scalar(sc(select(func.coalesce(func.sum(m.Invoice.total - m.Invoice.paid), 0)).where(
        m.Invoice.cancelled.is_(False), m.Invoice.paid < m.Invoice.total, m.Invoice.due_date < today)))
    defaulters = db.scalar(sc(select(func.count(func.distinct(m.Invoice.student_id))).where(
        m.Invoice.cancelled.is_(False), m.Invoice.paid < m.Invoice.total, m.Invoice.due_date < today)))
    trend = []
    for k in range(5, -1, -1):
        y, mo = today.year, today.month - k
        if mo <= 0:
            y, mo = y - 1, mo + 12
        s2, e2 = month_bounds(y, mo)
        c = db.scalar(sc(select(func.coalesce(func.sum(m.Payment.amount), 0)).join(m.Invoice, m.Invoice.id == m.Payment.invoice_id)
                         .where(m.Payment.voided.is_(False), m.Payment.received_on >= s2, m.Payment.received_on <= e2)))
        trend.append({"label": MONTHS[mo - 1][:3], "value": c})
    return {"period": period, "billed": billed, "billed_paid": paid, "recovery": pct(paid, billed, 0),
            "collected": collected, "today": today_c, "overdue": overdue, "defaulters": defaulters,
            "generated": billed > 0, "trend": trend}


@router.get("/dashboard")
def dashboard(ctx: Ctx = Depends(get_ctx)):
    db, today = ctx.db, date.today()
    out = {"role": ctx.role, "date": today.isoformat(), "events": _upcoming(ctx)}
    if ctx.role in ("principal", "accountant"):
        stu = select(func.count()).select_from(m.Enrollment).join(m.Student).where(
            m.Enrollment.year_id == ctx.year.id, m.Student.status == "active")
        out["students"] = db.scalar(ctx.section_query_filter(stu, m.Enrollment.section_id))
        out["new_this_month"] = db.scalar(ctx.section_query_filter(
            stu.where(m.Student.admission_date >= today.replace(day=1)), m.Enrollment.section_id))
        out["fees"] = _fee_month(ctx)
        out["pending_leave"] = db.scalar(select(func.count()).select_from(m.LeaveRequest).where(m.LeaveRequest.status == "pending"))
        out["follow_ups"] = db.scalar(select(func.count()).select_from(m.Application).where(
            m.Application.follow_up <= today, m.Application.stage.notin_(["enrolled", "declined"])))
    if ctx.role == "principal":
        out["attendance"] = _today_attendance(ctx)
        staff_total = db.scalar(ctx.campus_filter(select(func.count()).select_from(m.Staff).where(m.Staff.status == "active"), m.Staff.campus_id))
        staff_rows = dict(db.execute(select(m.StaffAttendance.status, func.count()).where(m.StaffAttendance.on == today)
                                     .group_by(m.StaffAttendance.status)).all())
        out["staff"] = {"total": staff_total, "present": staff_rows.get("P", 0) + staff_rows.get("L", 0),
                        "absent": staff_rows.get("A", 0), "leave": staff_rows.get("E", 0), "marked": sum(staff_rows.values())}
        trend = db.execute(ctx.section_query_filter(
            select(m.Attendance.on, func.sum(func.iif(m.Attendance.status.in_(["P", "L"]), 1.0, func.iif(m.Attendance.status == "H", 0.5, 0))), func.count())
            .where(m.Attendance.on >= today - timedelta(days=30)).group_by(m.Attendance.on).order_by(m.Attendance.on),
            m.Attendance.section_id)).all()
        out["attendance_trend"] = [{"label": d.strftime("%d %b"), "value": pct(p, n)} for d, p, n in trend]
        al = compute_alerts(ctx)
        out["alerts"] = {"count": len(al), "high": sum(1 for a in al if a["severity"] == "high"), "top": al[:5]}
        exams = db.scalars(select(m.Exam).where(m.Exam.year_id == ctx.year.id, m.Exam.published.is_(False))).all()
        from app.routers.exams import _progress
        out["exams"] = [{"id": e.id, "name": e.name, "progress": _progress(db, e.id)} for e in exams]
    if ctx.role == "teacher":
        secs = ctx.teacher_section_ids
        att_done = set(db.scalars(select(m.Attendance.section_id).where(
            m.Attendance.on == today, m.Attendance.section_id.in_(ctx.homeroom_section_ids or {-1})).distinct()).all())
        labels = sections_label_map(db)
        out["homeroom"] = [{"id": s, "label": labels.get(s), "attendance_done": s in att_done} for s in sorted(ctx.homeroom_section_ids)]
        out["homework_to_check"] = [{"id": h.id, "title": h.title, "section": h.section.label, "subject": h.subject.name,
                                     "due_on": h.due_on.isoformat()}
                                    for h in db.scalars(select(m.Homework).where(
                                        m.Homework.staff_id == ctx.staff_id, m.Homework.due_on <= today,
                                        m.Homework.due_on >= today - timedelta(days=7),
                                        ~m.Homework.id.in_(select(m.HomeworkCheck.homework_id))).order_by(m.Homework.due_on))]
        out["students"] = db.scalar(select(func.count()).select_from(m.Enrollment).join(m.Student).where(
            m.Enrollment.year_id == ctx.year.id, m.Student.status == "active", m.Enrollment.section_id.in_(secs or {-1})))
        out["alerts"] = compute_alerts(ctx)[:6]
        out["pending_leave"] = db.scalar(select(func.count()).select_from(m.LeaveRequest).join(
            m.Enrollment, and_(m.Enrollment.student_id == m.LeaveRequest.student_id, m.Enrollment.year_id == ctx.year.id))
            .where(m.LeaveRequest.status == "pending", m.Enrollment.section_id.in_(ctx.homeroom_section_ids or {-1})))
    if ctx.role == "student":
        sid = ctx.user.student_id
        yr = ctx.year
        rows = dict(db.execute(select(m.Attendance.status, func.count()).where(
            m.Attendance.student_id == sid, m.Attendance.on >= yr.start_date).group_by(m.Attendance.status)).all())
        tot = sum(rows.values())
        out["attendance"] = {"percent": pct(rows.get("P", 0) + rows.get("L", 0) + rows.get("H", 0) * .5, tot),
                             "absent": rows.get("A", 0), "days": tot}
        invs = db.scalars(select(m.Invoice).where(m.Invoice.student_id == sid, m.Invoice.cancelled.is_(False),
                                                  m.Invoice.paid < m.Invoice.total).order_by(m.Invoice.due_date)).all()
        out["fees"] = {"due": sum(i.balance for i in invs), "next_due": invs[0].due_date.isoformat() if invs else None,
                       "overdue": any(i.due_date < today for i in invs)}
        hw = db.scalars(select(m.Homework).where(m.Homework.section_id == (ctx.student_section_id or -1),
                                                 m.Homework.due_on >= today).order_by(m.Homework.due_on).limit(8)).all()
        out["homework"] = [{"id": h.id, "title": h.title, "subject": h.subject.name, "due_on": h.due_on.isoformat(),
                            "details": h.details} for h in hw]
        from app.routers.students import exam_percentages
        ex = exam_percentages(db, [sid], published_only=True).get(sid, [])
        out["results"] = ex[-3:]
    return out


# ───── search ─────
@router.get("/search")
def search(q: str, ctx: Ctx = Depends(staff_ctx)):
    db = ctx.db
    q = q.strip()
    if len(q) < 2:
        return []
    t = f"%{q}%"
    out = []
    stmt = (select(m.Student, m.Enrollment.section_id).join(m.Enrollment)
            .outerjoin(m.Guardian, m.Guardian.id == m.Student.guardian_id)
            .where(m.Enrollment.year_id == ctx.year.id,
                   or_(m.Student.name.ilike(t), m.Student.admission_no.ilike(t), m.Student.father_name.ilike(t),
                       m.Guardian.phone.ilike(t))).limit(8))
    labels = sections_label_map(db)
    for st, sec in db.execute(ctx.section_query_filter(stmt, m.Enrollment.section_id)):
        out.append({"type": "student", "id": st.id, "title": st.name,
                    "subtitle": f"{labels.get(sec, '')} · {st.admission_no}" + ("" if st.status == "active" else f" · {st.status}"),
                    "href": f"#/students/{st.id}"})
    if ctx.role == "principal":
        for s in db.scalars(select(m.Staff).where(or_(m.Staff.name.ilike(t), m.Staff.employee_no.ilike(t))).limit(5)):
            out.append({"type": "staff", "id": s.id, "title": s.name, "subtitle": s.designation, "href": f"#/staff/{s.id}"})
    if ctx.role in ("principal", "accountant"):
        if re.match(r"(?i)^(inv|rct)-?\d+", q):
            p = db.scalar(select(m.Payment).where(m.Payment.receipt_no.ilike(t)))
            if p:
                out.append({"type": "receipt", "id": p.receipt_no, "title": p.receipt_no, "subtitle": p.student.name,
                            "href": f"#/print/receipt/{p.receipt_no}"})
            i = db.scalar(select(m.Invoice).where(m.Invoice.number.ilike(t)))
            if i:
                out.append({"type": "invoice", "id": i.id, "title": i.number, "subtitle": f"{i.student.name} · {i.title}",
                            "href": f"#/fees/collect/{i.student_id}"})
    return out


# ───── Ask: plain-language questions answered from school data ─────
def _amount(text):
    mt = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|lakh|lac)?\b", text)
    if not mt:
        return None
    n = float(mt.group(1).replace(",", ""))
    unit = mt.group(2) or ""
    return int(n * (1000 if unit in ("k", "thousand") else 100000 if unit in ("lakh", "lac") else 1))


def _when(text):
    today = date.today()
    if "yesterday" in text:
        d = today - timedelta(days=1)
        return d, d, "yesterday"
    if "last month" in text:
        y, mo = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
        s, e = month_bounds(y, mo)
        return s, e, MONTHS[mo - 1]
    if "this week" in text or "week" in text:
        return today - timedelta(days=today.weekday()), today, "this week"
    if "month" in text:
        return today.replace(day=1), today, "this month"
    return today, today, "today"


def _table(answer, columns, rows):
    return {"answer": answer, "columns": columns, "rows": rows}


@router.get("/ask")
def ask(q: str, ctx: Ctx = Depends(get_ctx)):
    db = ctx.db
    text = q.lower().strip()
    if not text:
        raise HTTPException(422, "Ask a question.")
    office = ctx.role in ("principal", "accountant")

    if ctx.role == "student":
        return _ask_student(ctx, text)

    # fees / defaulters
    if office and re.search(r"\b(fee|fees|due|dues|outstanding|defaulter|unpaid|balance)\b", text):
        from app.routers.fees import defaulters
        amt = _amount(text) or 1
        data = defaulters(ctx=ctx, min_due=amt, min_months=1, section_id=None)
        rows = [{"name": r["name"], "section": r["section"], "due": r["due"], "months": r["vouchers"],
                 "phone": r["phone"], "_href": f"#/fees/collect/{r['id']}"} for r in data["items"][:100]]
        return _table(f"{data['count']} students owe more than Rs {amt:,} in overdue fees — Rs {data['total_due']:,} in total.",
                      [["name", "Student"], ["section", "Class"], ["due", "Overdue (Rs)", "money"], ["months", "Vouchers"], ["phone", "Phone"]], rows)

    # collections
    if office and re.search(r"\b(collect|collection|collected|received|income)\b", text):
        s, e, label = _when(text)
        stmt = (select(m.Payment.method, func.sum(m.Payment.amount), func.count(func.distinct(m.Payment.receipt_no)))
                .join(m.Invoice, m.Invoice.id == m.Payment.invoice_id)
                .where(m.Payment.voided.is_(False), m.Payment.received_on >= s, m.Payment.received_on <= e).group_by(m.Payment.method))
        rows = [{"method": a, "amount": b, "receipts": c} for a, b, c in db.execute(ctx.section_query_filter(stmt, m.Invoice.section_id))]
        total = sum(r["amount"] for r in rows)
        return _table(f"Rs {total:,} collected {label} across {sum(r['receipts'] for r in rows)} receipts.",
                      [["method", "Method"], ["amount", "Amount (Rs)", "money"], ["receipts", "Receipts"]], rows)

    # expenses
    if office and re.search(r"\b(expense|expenses|spent|spending)\b", text):
        s, e, label = _when(text if "today" in text or "yesterday" in text or "week" in text else text + " month")
        rows = [{"category": c, "amount": a} for c, a in db.execute(ctx.campus_filter(
            select(m.Expense.category, func.sum(m.Expense.amount)).where(m.Expense.on >= s, m.Expense.on <= e)
            .group_by(m.Expense.category).order_by(func.sum(m.Expense.amount).desc()), m.Expense.campus_id))]
        return _table(f"Rs {sum(r['amount'] for r in rows):,} spent {label}.",
                      [["category", "Category"], ["amount", "Amount (Rs)", "money"]], rows)

    # absent today / yesterday
    if re.search(r"\babsent\b", text) and "staff" not in text:
        s, _, label = _when(text)
        stmt = (select(m.Student.id, m.Student.name, m.Attendance.section_id, m.Guardian.phone)
                .join(m.Attendance, m.Attendance.student_id == m.Student.id)
                .outerjoin(m.Guardian, m.Guardian.id == m.Student.guardian_id)
                .where(m.Attendance.on == s, m.Attendance.status == "A").order_by(m.Attendance.section_id, m.Student.name))
        labels = sections_label_map(db)
        rows = [{"name": n, "section": labels.get(sec), "phone": ph, "_href": f"#/students/{i}"}
                for i, n, sec, ph in db.execute(ctx.section_query_filter(stmt, m.Attendance.section_id))]
        return _table(f"{len(rows)} students absent {label}.", [["name", "Student"], ["section", "Class"], ["phone", "Parent phone"]], rows)

    # attendance ranking
    if re.search(r"\battendance\b", text):
        s, e, label = _when(text if re.search(r"today|yesterday|week", text) else text + " month")
        stmt = (select(m.Attendance.section_id, func.sum(func.iif(m.Attendance.status.in_(["P", "L"]), 1.0, func.iif(m.Attendance.status == "H", .5, 0))), func.count())
                .where(m.Attendance.on >= s, m.Attendance.on <= e).group_by(m.Attendance.section_id))
        labels = sections_label_map(db)
        rows = [{"section": labels.get(sec), "percent": pct(p, n), "records": n,
                 "_href": f"#/attendance?section={sec}"} for sec, p, n in db.execute(ctx.section_query_filter(stmt, m.Attendance.section_id))]
        rows.sort(key=lambda r: (r["percent"] or 0, r["section"]), reverse="highest" in text or "best" in text)
        top = rows[0] if rows else None
        word = "Highest" if ("highest" in text or "best" in text) else "Lowest"
        return _table(f"{word} attendance {label}: {top['section']} at {top['percent']}%." if top else f"No attendance recorded {label}.",
                      [["section", "Class"], ["percent", "Attendance %", "pct"], ["records", "Records"]], rows)

    # at-risk
    if re.search(r"risk|attention|struggl|weak|concern|intervention", text):
        al = compute_alerts(ctx)
        rows = [{"name": a["name"], "section": a["section"], "severity": a["severity"],
                 "why": "; ".join(s["title"] for s in a["signals"]), "_href": f"#/students/{a['student_id']}"} for a in al]
        return _table(f"{len(al)} students show patterns worth a conversation ({sum(1 for a in al if a['severity'] == 'high')} high priority).",
                      [["name", "Student"], ["section", "Class"], ["severity", "Priority", "badge"], ["why", "Signals"]], rows)

    # toppers
    if re.search(r"\b(top|topper|toppers|best|position|rank)\b", text):
        from app.routers.exams import compute_results
        exam = db.scalar(select(m.Exam).where(m.Exam.year_id == ctx.year.id).order_by(m.Exam.start_date.desc()))
        if not exam:
            return _table("No exams yet this year.", [], [])
        rows = []
        for sec in db.scalars(ctx.section_query_filter(select(m.Section.id), m.Section.id)).all():
            r = compute_results(db, exam, sec)
            for st in r["students"]:
                if st["rank"] == 1:
                    rows.append({"name": st["name"], "section": r["section"]["label"], "percent": st["percent"],
                                 "grade": st["grade"], "_href": f"#/students/{st['id']}"})
        rows.sort(key=lambda r: -r["percent"])
        return _table(f"Class toppers in {exam.name}.", [["name", "Student"], ["section", "Class"], ["percent", "%", "pct"], ["grade", "Grade"]], rows)

    # unmarked attendance
    if re.search(r"not marked|unmarked|pending attendance", text):
        from app.routers.attendance import overview
        ov = overview(on=date.today(), ctx=ctx)
        rows = [{"section": r["section"], "teacher": r["class_teacher"] or "—", "_href": f"#/attendance?section={r['section_id']}"} for r in ov["unmarked"]]
        return _table(f"{len(rows)} classes haven't marked attendance today.", [["section", "Class"], ["teacher", "Class teacher"]], rows)

    # birthdays
    if "birthday" in text:
        today = date.today()
        days = 7 if "week" in text else 0
        stmt = select(m.Student.id, m.Student.name, m.Student.dob, m.Enrollment.section_id).join(m.Enrollment).where(
            m.Enrollment.year_id == ctx.year.id, m.Student.status == "active", m.Student.dob.isnot(None))
        labels = sections_label_map(db)
        rows = []
        for i, n, dob, sec in db.execute(ctx.section_query_filter(stmt, m.Enrollment.section_id)):
            for k in range(days + 1):
                d = today + timedelta(days=k)
                if (dob.month, dob.day) == (d.month, d.day):
                    rows.append({"name": n, "section": labels.get(sec), "date": d.strftime("%a %d %b"), "_href": f"#/students/{i}"})
        return _table(f"{len(rows)} birthday{'s' if len(rows) != 1 else ''} {'this week' if days else 'today'} 🎂",
                      [["name", "Student"], ["section", "Class"], ["date", "Day"]], rows)

    # count of students
    if re.search(r"how many|count|strength|number of students", text):
        stmt = (select(m.Enrollment.section_id, func.count()).join(m.Student)
                .where(m.Enrollment.year_id == ctx.year.id, m.Student.status == "active").group_by(m.Enrollment.section_id))
        labels = sections_label_map(db)
        rows = [{"section": labels.get(s), "students": n} for s, n in db.execute(ctx.section_query_filter(stmt, m.Enrollment.section_id))]
        rows.sort(key=lambda r: r["section"] or "")
        return _table(f"{sum(r['students'] for r in rows)} active students in {len(rows)} classes.",
                      [["section", "Class"], ["students", "Students"]], rows)

    # fallback: search
    res = search(q=q, ctx=ctx)
    if res:
        return _table(f"Found {len(res)} matching records.", [["title", "Name"], ["subtitle", "Details"], ["type", "Type"]],
                      [r | {"_href": r["href"]} for r in res])
    return {"answer": "I couldn't match that. Try one of the suggestions below.", "columns": [], "rows": []}


def _ask_student(ctx: Ctx, text: str):
    db, sid, today = ctx.db, ctx.user.student_id, date.today()
    if re.search(r"exam|test|paper", text):
        ev = db.scalars(select(m.Event).where(m.Event.kind == "exam", m.Event.end >= today).order_by(m.Event.start).limit(5)).all()
        return _table(f"Next exam: {ev[0].title} on {ev[0].start:%A %d %B}." if ev else "No upcoming exams on the calendar.",
                      [["title", "Exam"], ["date", "Date"]], [{"title": e.title, "date": e.start.strftime("%a %d %b")} for e in ev])
    if re.search(r"homework|assignment", text):
        hw = db.scalars(select(m.Homework).where(m.Homework.section_id == (ctx.student_section_id or -1),
                                                 m.Homework.due_on >= today).order_by(m.Homework.due_on)).all()
        return _table(f"{len(hw)} homework due." if hw else "No pending homework. 🎉", [["subject", "Subject"], ["title", "Task"], ["due", "Due"]],
                      [{"subject": h.subject.name, "title": h.title, "due": h.due_on.strftime("%a %d %b")} for h in hw])
    if re.search(r"attendance|absent|present", text):
        rows = dict(db.execute(select(m.Attendance.status, func.count()).where(
            m.Attendance.student_id == sid, m.Attendance.on >= ctx.year.start_date).group_by(m.Attendance.status)).all())
        tot = sum(rows.values())
        p = pct(rows.get("P", 0) + rows.get("L", 0) + rows.get("H", 0) * .5, tot)
        return _table(f"Attendance this year is {p}% — {rows.get('A', 0)} absences in {tot} school days.", [], [])
    if re.search(r"fee|due|pay|voucher|challan", text):
        invs = db.scalars(select(m.Invoice).where(m.Invoice.student_id == sid, m.Invoice.cancelled.is_(False),
                                                  m.Invoice.paid < m.Invoice.total).order_by(m.Invoice.due_date)).all()
        due = sum(i.balance for i in invs)
        return _table(f"Rs {due:,} is due." if due else "All fees are paid. Thank you!", [["title", "Voucher"], ["balance", "Due (Rs)", "money"], ["due", "Due date"]],
                      [{"title": i.title, "balance": i.balance, "due": i.due_date.strftime("%d %b %Y")} for i in invs])
    if re.search(r"result|marks|grade|report", text):
        from app.routers.students import exam_percentages
        ex = exam_percentages(db, [sid], published_only=True).get(sid, [])
        return _table(f"Latest result: {ex[-1]['name']} — {ex[-1]['percent']}%." if ex else "No published results yet.",
                      [["name", "Exam"], ["percent", "%", "pct"]], ex)
    return {"answer": "Try asking about homework, exams, attendance, fees or results.", "columns": [], "rows": []}
