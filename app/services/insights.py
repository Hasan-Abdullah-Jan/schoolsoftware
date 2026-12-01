"""Early-intervention engine.

Looks across attendance, punctuality, exams, homework and fees and flags students who may
need attention. Every flag carries the evidence behind it — numbers and dates — so a teacher can
verify it in seconds. It never labels a child; it only points at patterns worth a conversation.
"""
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import and_, func, select

from app import models as m
from app.util import school


def _scoped_students(ctx):
    stmt = (select(m.Student.id, m.Student.name, m.Student.admission_no, m.Enrollment.section_id)
            .join(m.Enrollment).where(m.Enrollment.year_id == ctx.year.id, m.Student.status == "active"))
    return ctx.db.execute(ctx.section_query_filter(stmt, m.Enrollment.section_id)).all()


def compute_alerts(ctx, include_fees: bool | None = None) -> list[dict]:
    db = ctx.db
    sch = school(db)
    threshold = sch.attendance_alert or 75
    today = date.today()
    include_fees = ctx.role in ("principal", "accountant") if include_fees is None else include_fees
    students = _scoped_students(ctx)
    if not students:
        return []
    ids = [s.id for s in students]
    info = {s.id: s for s in students}
    from app.util import sections_label_map
    labels = sections_label_map(db)
    signals = defaultdict(list)

    # ── attendance: last 60 days in one query
    since = today - timedelta(days=60)
    att = defaultdict(list)
    for sid, on, st in db.execute(select(m.Attendance.student_id, m.Attendance.on, m.Attendance.status)
                                  .where(m.Attendance.student_id.in_(ids), m.Attendance.on >= since)
                                  .order_by(m.Attendance.on)):
        att[sid].append((on, st))

    def rate(rows):
        if not rows:
            return None
        return sum(1 if s in "PL" else .5 if s == "H" else 0 for _, s in rows) * 100 / len(rows)

    for sid, rows in att.items():
        last30 = [r for r in rows if r[0] >= today - timedelta(days=30)]
        r30 = rate(last30)
        if r30 is not None and len(last30) >= 8 and r30 < threshold:
            present = sum(1 for _, s in last30 if s in "PLH")
            signals[sid].append({"type": "attendance", "weight": 3 if r30 < 60 else 2,
                                 "title": f"Attendance {r30:.0f}%",
                                 "evidence": f"Present {present} of {len(last30)} school days in the last 30 days "
                                             f"(school target {threshold}%)."})
        recent = [r for r in rows if r[0] >= today - timedelta(days=14)]
        before = [r for r in rows if r[0] < today - timedelta(days=14)]
        rr, rb = rate(recent), rate(before)
        if rr is not None and rb is not None and len(recent) >= 5 and len(before) >= 10 and rb - rr >= 20:
            signals[sid].append({"type": "attendance_drop", "weight": 2, "title": "Attendance falling",
                                 "evidence": f"{rr:.0f}% in the last two weeks vs {rb:.0f}% in the weeks before."})
        streak = 0
        for _, s in reversed(rows):
            if s == "A":
                streak += 1
            else:
                break
        if streak >= 3:
            since_day = rows[-streak][0]
            signals[sid].append({"type": "streak", "weight": 3, "title": f"Absent {streak} days in a row",
                                 "evidence": f"Unexplained absence since {since_day:%a %d %b}; no approved leave on file."})
        late = sum(1 for on, s in last30 if s == "L")
        if late >= 4:
            signals[sid].append({"type": "late", "weight": 1, "title": f"Late {late} times",
                                 "evidence": f"Arrived late {late} times in the last 30 days."})

    # ── exams: compare the two most recent exams that have marks
    q = (select(m.Mark.student_id, m.Exam.id, m.Exam.name, m.Exam.start_date, m.ExamSubject.subject_id,
                m.Mark.obtained, m.Mark.absent, m.ExamSubject.max_marks)
         .join(m.Exam, m.Exam.id == m.Mark.exam_id)
         .join(m.Enrollment, and_(m.Enrollment.student_id == m.Mark.student_id, m.Enrollment.year_id == m.Exam.year_id))
         .join(m.Section, m.Section.id == m.Enrollment.section_id)
         .join(m.ExamSubject, and_(m.ExamSubject.exam_id == m.Mark.exam_id, m.ExamSubject.subject_id == m.Mark.subject_id,
                                   m.ExamSubject.class_id == m.Section.class_id))
         .where(m.Mark.student_id.in_(ids), m.Exam.year_id == ctx.year.id,
                (m.Mark.obtained.isnot(None)) | (m.Mark.absent.is_(True))))
    per = defaultdict(lambda: defaultdict(lambda: {"o": 0, "mx": 0, "fails": [], "name": "", "date": None}))
    subj_names = dict(db.execute(select(m.Subject.id, m.Subject.name)).all())
    for sid, eid, ename, edate, subj, obt, absent, mx in db.execute(q):
        e = per[sid][eid]
        e["name"], e["date"] = ename, edate
        o = 0 if absent else obt
        e["o"] += o
        e["mx"] += mx
        if o * 100 / mx < sch.pass_percent:
            e["fails"].append(subj_names.get(subj, "?"))
    for sid, exams in per.items():
        ordered = sorted(exams.values(), key=lambda e: (e["date"] or date.min))
        if len(ordered) >= 2 and ordered[-1]["mx"] and ordered[-2]["mx"]:
            a, b = ordered[-2], ordered[-1]
            pa, pb = a["o"] * 100 / a["mx"], b["o"] * 100 / b["mx"]
            if pa - pb >= 10:
                signals[sid].append({"type": "scores", "weight": 2, "title": f"Scores down {pa - pb:.0f} points",
                                     "evidence": f"{b['name']} {pb:.0f}% vs {a['name']} {pa:.0f}%."})
        if ordered and len(ordered[-1]["fails"]) >= 2:
            f = ordered[-1]["fails"]
            signals[sid].append({"type": "failing", "weight": 3 if len(f) >= 3 else 2,
                                 "title": f"Below pass in {len(f)} subjects",
                                 "evidence": f"{ordered[-1]['name']}: {', '.join(sorted(f))} under {sch.pass_percent}%."})

    # ── homework
    for sid, n in db.execute(select(m.HomeworkCheck.student_id, func.count()).join(m.Homework).where(
            m.HomeworkCheck.student_id.in_(ids), m.HomeworkCheck.status == "missing",
            m.Homework.due_on >= today - timedelta(days=30)).group_by(m.HomeworkCheck.student_id)):
        if n >= 3:
            signals[sid].append({"type": "homework", "weight": 1, "title": f"{n} homework missing",
                                 "evidence": f"{n} assignments not submitted in the last 30 days."})

    # ── fees (office only)
    if include_fees:
        for sid, due, n, oldest in db.execute(select(m.Invoice.student_id, func.sum(m.Invoice.total - m.Invoice.paid),
                                                     func.count(), func.min(m.Invoice.due_date))
                                              .where(m.Invoice.student_id.in_(ids), m.Invoice.cancelled.is_(False),
                                                     m.Invoice.paid < m.Invoice.total, m.Invoice.due_date < today)
                                              .group_by(m.Invoice.student_id)):
            if n >= 2:
                signals[sid].append({"type": "fees", "weight": 1, "title": f"{n} vouchers overdue",
                                     "evidence": f"Rs {due:,} outstanding; oldest was due {oldest:%d %b %Y}."})

    out = []
    for sid, sigs in signals.items():
        s = info[sid]
        score = sum(x["weight"] for x in sigs) + (2 if len({x["type"] for x in sigs}) >= 3 else 0)
        out.append({"student_id": sid, "name": s.name, "admission_no": s.admission_no,
                    "section": labels.get(s.section_id), "section_id": s.section_id,
                    "severity": "high" if score >= 5 else "medium" if score >= 3 else "low",
                    "score": score, "signals": sorted(sigs, key=lambda x: -x["weight"])})
    out.sort(key=lambda r: (-r["score"], r["name"]))
    return out
