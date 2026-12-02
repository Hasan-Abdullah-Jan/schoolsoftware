"""Exams → marks entry → results & ranks → published report cards → learning analytics."""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, select

from app import models as m
from app.deps import Ctx, admin_ctx, get_ctx, staff_ctx
from app.routers.homework import _can_teach
from app.util import get_or_404, grade_for, pct, school

router = APIRouter(prefix="/api", tags=["exams"])


def _exam_row(e: m.Exam, progress=None):
    return {"id": e.id, "name": e.name, "kind": e.kind, "start_date": e.start_date.isoformat() if e.start_date else None,
            "weight": e.weight, "published": e.published, "year": e.year.name, "year_id": e.year_id,
            "published_at": e.published_at.isoformat(timespec="minutes") if e.published_at else None,
            "progress": progress}


def _progress(db, exam_id) -> dict:
    """How much of the marks entry is complete (expected = enrolled students x subjects)."""
    exam = db.get(m.Exam, exam_id)
    expected = db.scalar(
        select(func.count()).select_from(m.Enrollment)
        .join(m.Section, m.Section.id == m.Enrollment.section_id)
        .join(m.ExamSubject, and_(m.ExamSubject.class_id == m.Section.class_id, m.ExamSubject.exam_id == exam_id))
        .join(m.Student, m.Student.id == m.Enrollment.student_id)
        .where(m.Enrollment.year_id == exam.year_id, m.Student.status == "active"))
    done = db.scalar(select(func.count()).select_from(m.Mark).where(
        m.Mark.exam_id == exam_id, (m.Mark.obtained.isnot(None)) | (m.Mark.absent.is_(True))))
    return {"expected": expected, "entered": min(done, expected), "percent": pct(min(done, expected), expected, 0)}


@router.get("/exams")
def list_exams(ctx: Ctx = Depends(get_ctx), year_id: int | None = None):
    db = ctx.db
    stmt = select(m.Exam).where(m.Exam.year_id == (year_id or ctx.year.id)).order_by(m.Exam.start_date, m.Exam.id)
    if ctx.role == "student":
        stmt = stmt.where(m.Exam.published.is_(True))
    return [_exam_row(e, None if ctx.role == "student" else _progress(db, e.id)) for e in db.scalars(stmt)]


class ExamIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    kind: str = "term"
    start_date: date | None = None
    weight: int = Field(100, ge=0, le=100)
    default_max: int = Field(100, ge=5, le=1000)


@router.post("/exams")
def create_exam(body: ExamIn, ctx: Ctx = Depends(admin_ctx)):
    """Creates the exam and pre-fills every class's subjects with default total marks."""
    db = ctx.db
    e = m.Exam(year_id=ctx.year.id, name=body.name.strip(), kind=body.kind, start_date=body.start_date, weight=body.weight)
    db.add(e)
    db.flush()
    for cs in db.scalars(select(m.ClassSubject)):
        db.add(m.ExamSubject(exam_id=e.id, class_id=cs.class_id, subject_id=cs.subject_id, max_marks=body.default_max))
    if body.start_date:
        db.add(m.Event(title=body.name, start=body.start_date, end=body.start_date, kind="exam"))
    ctx.audit("create", "exam", e.id, e.name)
    db.commit()
    return {"id": e.id}


class ExamPatch(BaseModel):
    name: str | None = None
    kind: str | None = None
    start_date: date | None = None
    weight: int | None = Field(None, ge=0, le=100)


@router.patch("/exams/{eid}")
def edit_exam(eid: int, body: ExamPatch, ctx: Ctx = Depends(admin_ctx)):
    e = get_or_404(ctx.db, m.Exam, eid, "Exam")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(e, k, v)
    ctx.db.commit()
    return {"ok": True}


@router.delete("/exams/{eid}")
def delete_exam(eid: int, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    e = get_or_404(db, m.Exam, eid, "Exam")
    n = db.scalar(select(func.count()).select_from(m.Mark).where(m.Mark.exam_id == eid, m.Mark.obtained.isnot(None)))
    if n:
        raise HTTPException(409, f"{e.name} already has {n} marks entered. Clear them first or keep the exam.")
    db.delete(e)
    ctx.audit("delete", "exam", eid, e.name)
    db.commit()
    return {"ok": True}


@router.get("/exams/{eid}")
def exam_detail(eid: int, ctx: Ctx = Depends(staff_ctx)):
    db = ctx.db
    e = get_or_404(db, m.Exam, eid, "Exam")
    subs = db.scalars(select(m.ExamSubject).where(m.ExamSubject.exam_id == eid)).all()
    by_class = {}
    for s in subs:
        by_class.setdefault(s.class_id, []).append({"subject_id": s.subject_id, "subject": s.subject.name,
                                                    "max_marks": s.max_marks, "on": s.on.isoformat() if s.on else None})
    # entry status per section x subject
    entered = {}
    for sec_id, subj, n in db.execute(
            select(m.Enrollment.section_id, m.Mark.subject_id, func.count())
            .join(m.Enrollment, and_(m.Enrollment.student_id == m.Mark.student_id, m.Enrollment.year_id == e.year_id))
            .where(m.Mark.exam_id == eid, (m.Mark.obtained.isnot(None)) | (m.Mark.absent.is_(True)))
            .group_by(m.Enrollment.section_id, m.Mark.subject_id)):
        entered[f"{sec_id}:{subj}"] = n
    return _exam_row(e, _progress(db, eid)) | {"subjects": {str(k): sorted(v, key=lambda x: x["subject"])
                                                           for k, v in by_class.items()},
                                              "entered": entered}


class ExamSubjectsIn(BaseModel):
    class_id: int
    subjects: list[dict]   # [{subject_id, max_marks, on}]


@router.put("/exams/{eid}/subjects")
def set_exam_subjects(eid: int, body: ExamSubjectsIn, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    e = get_or_404(db, m.Exam, eid, "Exam")
    if e.published:
        raise HTTPException(409, "Unpublish the results before changing subjects.")
    existing = {x.subject_id: x for x in db.scalars(select(m.ExamSubject).where(
        m.ExamSubject.exam_id == eid, m.ExamSubject.class_id == body.class_id))}
    keep = set()
    for s in body.subjects:
        sid, mx = int(s["subject_id"]), int(s.get("max_marks") or 100)
        top = db.scalar(select(func.max(m.Mark.obtained)).join(m.Enrollment, and_(
            m.Enrollment.student_id == m.Mark.student_id, m.Enrollment.year_id == e.year_id)).join(m.Section).where(
            m.Mark.exam_id == eid, m.Mark.subject_id == sid, m.Section.class_id == body.class_id))
        if top is not None and mx < top:
            raise HTTPException(409, f"Someone already scored {top}; total marks can't be lower than that.")
        row = existing.get(sid) or m.ExamSubject(exam_id=eid, class_id=body.class_id, subject_id=sid)
        row.max_marks, row.on = mx, date.fromisoformat(s["on"]) if s.get("on") else None
        db.add(row)
        keep.add(sid)
    for sid, row in existing.items():
        if sid not in keep:
            db.delete(row)
    db.commit()
    return {"ok": True}


def _roster(db, section_id, year_id):
    return db.execute(select(m.Student.id, m.Student.name, m.Student.admission_no, m.Enrollment.roll_no)
                      .join(m.Enrollment).where(m.Enrollment.section_id == section_id, m.Enrollment.year_id == year_id,
                                                m.Student.status == "active")
                      .order_by(m.Enrollment.roll_no, m.Student.name)).all()


@router.get("/exams/{eid}/marksheet")
def marksheet(eid: int, section_id: int, subject_id: int, ctx: Ctx = Depends(staff_ctx)):
    db = ctx.db
    e = get_or_404(db, m.Exam, eid, "Exam")
    ctx.ensure_section(section_id)
    sec = get_or_404(db, m.Section, section_id, "Section")
    es = db.scalar(select(m.ExamSubject).where(m.ExamSubject.exam_id == eid, m.ExamSubject.class_id == sec.class_id,
                                               m.ExamSubject.subject_id == subject_id))
    if not es:
        raise HTTPException(404, "This subject isn't part of the exam for this class.")
    roster = _roster(db, section_id, e.year_id)
    marks = {x.student_id: x for x in db.scalars(select(m.Mark).where(
        m.Mark.exam_id == eid, m.Mark.subject_id == subject_id, m.Mark.student_id.in_([r.id for r in roster] or [-1])))}
    can_edit = not e.published
    if can_edit and ctx.role == "teacher":
        try:
            _can_teach(ctx, section_id, subject_id)
        except HTTPException:
            can_edit = False
    return {"exam": e.name, "section": sec.label, "subject": es.subject.name, "max_marks": es.max_marks,
            "published": e.published, "can_edit": can_edit,
            "students": [{"id": r.id, "name": r.name, "roll_no": r.roll_no, "admission_no": r.admission_no,
                          "obtained": marks[r.id].obtained if r.id in marks else None,
                          "absent": marks[r.id].absent if r.id in marks else False} for r in roster]}


class MarksIn(BaseModel):
    section_id: int
    subject_id: int
    marks: list[dict]   # [{student_id, obtained: int|None, absent: bool}]


@router.post("/exams/{eid}/marksheet")
def save_marks(eid: int, body: MarksIn, ctx: Ctx = Depends(staff_ctx)):
    db = ctx.db
    e = get_or_404(db, m.Exam, eid, "Exam")
    if e.published:
        raise HTTPException(409, "Results are published. The principal must unpublish them to make changes.")
    _can_teach(ctx, body.section_id, body.subject_id)
    sec = get_or_404(db, m.Section, body.section_id, "Section")
    es = db.scalar(select(m.ExamSubject).where(m.ExamSubject.exam_id == eid, m.ExamSubject.class_id == sec.class_id,
                                               m.ExamSubject.subject_id == body.subject_id))
    if not es:
        raise HTTPException(404, "This subject isn't part of the exam for this class.")
    roster = {r.id: r.name for r in _roster(db, body.section_id, e.year_id)}
    errors = []
    for r in body.marks:
        o = r.get("obtained")
        if o is not None and (not isinstance(o, (int, float)) or o < 0 or o > es.max_marks):
            errors.append({"student_id": r["student_id"], "error": f"{roster.get(r['student_id'], '?')}: must be 0–{es.max_marks}"})
    if errors:   # all-or-nothing so a sheet is never half saved
        raise HTTPException(422, {"message": "Some marks are out of range.", "errors": errors})
    existing = {x.student_id: x for x in db.scalars(select(m.Mark).where(
        m.Mark.exam_id == eid, m.Mark.subject_id == body.subject_id, m.Mark.student_id.in_(list(roster) or [-1])))}
    for r in body.marks:
        sid = int(r["student_id"])
        if sid not in roster:
            continue
        row = existing.get(sid) or m.Mark(exam_id=eid, student_id=sid, subject_id=body.subject_id)
        absent = bool(r.get("absent"))
        row.absent = absent
        row.obtained = None if absent or r.get("obtained") is None else int(round(r["obtained"]))
        row.entered_by = ctx.user.id
        db.add(row)
    ctx.audit("marks", "exam", eid, f"{e.name} · {sec.label} · {es.subject.name}: {len(body.marks)} rows")
    db.commit()
    return {"saved": len(body.marks)}


def compute_results(db, exam: m.Exam, section_id: int) -> dict:
    sch = school(db)
    scale, pass_pct = sch.grade_scale, sch.pass_percent
    sec = db.get(m.Section, section_id)
    subjects = db.scalars(select(m.ExamSubject).where(m.ExamSubject.exam_id == exam.id,
                                                      m.ExamSubject.class_id == sec.class_id)).all()
    subjects.sort(key=lambda s: s.subject.name)
    roster = _roster(db, section_id, exam.year_id)
    marks = {}
    for x in db.scalars(select(m.Mark).where(m.Mark.exam_id == exam.id,
                                             m.Mark.student_id.in_([r.id for r in roster] or [-1]))):
        marks[(x.student_id, x.subject_id)] = x
    students = []
    for r in roster:
        rows, tot, mx, complete, failed = [], 0, 0, True, []
        for s in subjects:
            mk = marks.get((r.id, s.subject_id))
            if not mk or (mk.obtained is None and not mk.absent):
                complete = False
                rows.append({"subject_id": s.subject_id, "subject": s.subject.name, "max": s.max_marks,
                             "obtained": None, "absent": False, "percent": None, "grade": "—"})
                continue
            o = 0 if mk.absent else mk.obtained
            p = pct(o, s.max_marks)
            tot += o
            mx += s.max_marks
            if p < pass_pct:
                failed.append(s.subject.name)
            rows.append({"subject_id": s.subject_id, "subject": s.subject.name, "max": s.max_marks, "obtained": mk.obtained,
                         "absent": mk.absent, "percent": p, "grade": grade_for(p, scale)["grade"]})
        p = pct(tot, mx)
        g = grade_for(p, scale) if mx else {"grade": "—", "remark": ""}
        students.append({"id": r.id, "name": r.name, "roll_no": r.roll_no, "admission_no": r.admission_no,
                         "subjects": rows, "total": tot, "max": mx, "percent": p, "grade": g["grade"],
                         "remark": g.get("remark", ""), "complete": complete and bool(subjects),
                         "passed": (not failed) if mx else None, "failed": failed, "rank": None})
    ranked = sorted([s for s in students if s["complete"]], key=lambda s: -s["percent"])
    for i, s in enumerate(ranked):
        s["rank"] = i + 1 if i == 0 or s["percent"] != ranked[i - 1]["percent"] else ranked[i - 1]["rank"]
    stats = []
    for s in subjects:
        vals = [x["percent"] for st in students for x in st["subjects"] if x["subject_id"] == s.subject_id and x["percent"] is not None]
        stats.append({"subject_id": s.subject_id, "subject": s.subject.name, "max": s.max_marks, "entered": len(vals),
                      "average": round(sum(vals) / len(vals), 1) if vals else None,
                      "highest": max(vals) if vals else None, "lowest": min(vals) if vals else None,
                      "pass_rate": pct(sum(1 for v in vals if v >= pass_pct), len(vals), 0)})
    done = [s for s in students if s["complete"]]
    return {"exam": _exam_row(exam), "section": {"id": sec.id, "label": sec.label}, "students": students,
            "subjects": stats, "pass_percent": pass_pct,
            "summary": {"students": len(students), "complete": len(done),
                        "passed": sum(1 for s in done if s["passed"]),
                        "average": round(sum(s["percent"] for s in done) / len(done), 1) if done else None,
                        "top": [{"name": s["name"], "percent": s["percent"]} for s in ranked[:3]]}}


@router.get("/exams/{eid}/results")
def results(eid: int, section_id: int, ctx: Ctx = Depends(staff_ctx)):
    e = get_or_404(ctx.db, m.Exam, eid, "Exam")
    ctx.ensure_section(section_id)
    return compute_results(ctx.db, e, section_id)


@router.get("/exams/{eid}/overview")
def exam_overview(eid: int, ctx: Ctx = Depends(staff_ctx)):
    """Section-by-section comparison for the principal."""
    db = ctx.db
    e = get_or_404(db, m.Exam, eid, "Exam")
    secq = ctx.section_query_filter(select(m.Section).join(m.SchoolClass)
                                    .order_by(m.SchoolClass.level, m.Section.name), m.Section.id)
    out = []
    for sec in db.scalars(secq):
        r = compute_results(db, e, sec.id)
        if not r["students"]:
            continue
        weakest = min((s for s in r["subjects"] if s["average"] is not None), key=lambda s: s["average"], default=None)
        out.append({"section_id": sec.id, "section": sec.label, **r["summary"],
                    "pass_rate": pct(r["summary"]["passed"], r["summary"]["complete"], 0),
                    "weakest": {"subject": weakest["subject"], "average": weakest["average"]} if weakest else None})
    return out


class PublishIn(BaseModel):
    published: bool


@router.post("/exams/{eid}/publish")
def publish(eid: int, body: PublishIn, ctx: Ctx = Depends(admin_ctx)):
    e = get_or_404(ctx.db, m.Exam, eid, "Exam")
    e.published = body.published
    e.published_at = datetime.now() if body.published else None
    if body.published:
        ctx.db.add(m.Announcement(title=f"{e.name} results are out",
                                  body="Report cards are now available in the Results section.",
                                  audience="students", author_id=ctx.user.id))
    ctx.audit("publish" if body.published else "unpublish", "exam", e.id, e.name)
    ctx.db.commit()
    return {"ok": True}


class RemarkIn(BaseModel):
    student_id: int
    remark: str = Field(max_length=300)


@router.post("/exams/{eid}/remarks")
def set_remark(eid: int, body: RemarkIn, ctx: Ctx = Depends(staff_ctx)):
    ctx.ensure_student(body.student_id)
    r = ctx.db.scalar(select(m.ExamRemark).where(m.ExamRemark.exam_id == eid, m.ExamRemark.student_id == body.student_id))
    if not r:
        r = m.ExamRemark(exam_id=eid, student_id=body.student_id)
        ctx.db.add(r)
    r.remark = body.remark.strip()
    ctx.db.commit()
    return {"ok": True}


@router.get("/report-card/{eid}/{sid}")
def report_card(eid: int, sid: int, ctx: Ctx = Depends(get_ctx)):
    db = ctx.db
    e = get_or_404(db, m.Exam, eid, "Exam")
    ctx.ensure_student(sid)
    if ctx.role == "student" and not e.published:
        raise HTTPException(403, "These results haven't been published yet.")
    en = db.scalar(select(m.Enrollment).where(m.Enrollment.student_id == sid, m.Enrollment.year_id == e.year_id))
    if not en:
        raise HTTPException(404, "Student wasn't enrolled in that year.")
    res = compute_results(db, e, en.section_id)
    me = next((s for s in res["students"] if s["id"] == sid), None)
    if not me:
        raise HTTPException(404, "No result for this student.")
    st = db.get(m.Student, sid)
    y = e.year
    upto = e.start_date or date.today()
    att = dict(db.execute(select(m.Attendance.status, func.count()).where(
        m.Attendance.student_id == sid, m.Attendance.on >= y.start_date, m.Attendance.on <= upto)
        .group_by(m.Attendance.status)).all())
    days = sum(att.values())
    prev = db.scalar(select(m.Exam).where(m.Exam.year_id == e.year_id, m.Exam.start_date < (e.start_date or date.max),
                                          m.Exam.id != e.id).order_by(m.Exam.start_date.desc()))
    prev_pct = None
    if prev:
        pr = next((s for s in compute_results(db, prev, en.section_id)["students"] if s["id"] == sid), None)
        prev_pct = pr["percent"] if pr and pr["complete"] else None
    remark = db.scalar(select(m.ExamRemark.remark).where(m.ExamRemark.exam_id == eid, m.ExamRemark.student_id == sid))
    sch = school(db)
    return {"school": {"name": sch.name, "tagline": sch.tagline, "address": sch.address, "phone": sch.phone, "logo": sch.logo},
            "exam": res["exam"], "section": res["section"]["label"], "class_size": len(res["students"]),
            "student": {"id": st.id, "name": st.name, "father_name": st.father_name, "admission_no": st.admission_no,
                        "roll_no": en.roll_no, "dob": st.dob.isoformat() if st.dob else None, "photo": st.photo},
            "result": me, "class_subjects": res["subjects"], "pass_percent": res["pass_percent"],
            "attendance": {"days": days, "present": att.get("P", 0) + att.get("L", 0) + att.get("H", 0),
                           "percent": pct(att.get("P", 0) + att.get("L", 0) + att.get("H", 0) * .5, days)},
            "previous": {"name": prev.name, "percent": prev_pct} if prev and prev_pct is not None else None,
            "remark": remark or "", "grade_scale": sch.grade_scale}


@router.get("/students/{sid}/progress")
def progress(sid: int, ctx: Ctx = Depends(get_ctx)):
    """Learning analytics: subject-wise trend across exams, compared with the class average,
    plus plain-language observations a parent or teacher can act on."""
    db = ctx.db
    ctx.ensure_student(sid)
    stmt = select(m.Exam).order_by(m.Exam.start_date, m.Exam.id)
    if ctx.role == "student":
        stmt = stmt.where(m.Exam.published.is_(True))
    series, exams = {}, []
    for e in db.scalars(stmt):
        en = db.scalar(select(m.Enrollment).where(m.Enrollment.student_id == sid, m.Enrollment.year_id == e.year_id))
        if not en:
            continue
        r = compute_results(db, e, en.section_id)
        me = next((s for s in r["students"] if s["id"] == sid), None)
        if not me or not any(x["percent"] is not None for x in me["subjects"]):
            continue
        exams.append({"id": e.id, "name": e.name, "percent": me["percent"], "rank": me["rank"],
                      "class_average": r["summary"]["average"], "of": len(r["students"])})
        avg = {s["subject"]: s["average"] for s in r["subjects"]}
        for x in me["subjects"]:
            series.setdefault(x["subject"], {"subject": x["subject"], "points": [], "class": []})
            series[x["subject"]]["points"].append({"exam": e.name, "percent": x["percent"]})
            series[x["subject"]]["class"].append({"exam": e.name, "percent": avg.get(x["subject"])})
    insights = []
    for s in series.values():
        pts = [p["percent"] for p in s["points"] if p["percent"] is not None]
        cls = [p["percent"] for p in s["class"] if p["percent"] is not None]
        if len(pts) >= 2 and abs(pts[-1] - pts[-2]) >= 8:
            d = pts[-1] - pts[-2]
            insights.append({"tone": "good" if d > 0 else "warn",
                             "text": f"{s['subject']} {'improved' if d > 0 else 'dropped'} by {abs(d):.0f} points since the previous exam."})
        if pts and cls and pts[-1] - cls[-1] <= -12:
            insights.append({"tone": "warn", "text": f"{s['subject']} is {cls[-1] - pts[-1]:.0f} points below the class average."})
        elif pts and cls and pts[-1] - cls[-1] >= 15:
            insights.append({"tone": "good", "text": f"{s['subject']} is a strength — {pts[-1] - cls[-1]:.0f} points above the class average."})
    if len(exams) >= 2 and exams[-1]["percent"] is not None and exams[-2]["percent"] is not None:
        d = exams[-1]["percent"] - exams[-2]["percent"]
        if abs(d) >= 5:
            insights.insert(0, {"tone": "good" if d > 0 else "warn",
                                "text": f"Overall {'up' if d > 0 else 'down'} {abs(d):.1f} points from {exams[-2]['name']}."})
    return {"exams": exams, "subjects": list(series.values()), "insights": insights}
