"""Correcting mistakes: permanently deleting a student, staff member or admission enquiry
that was entered by mistake.

Rules
- Only the principal can delete students and staff, and must type the person's name.
- Anything with a money or official trail can't be deleted: a student with fee payments
  (even voided ones), issued certificates or entered marks; a staff member with payslips.
  Those are withdrawn / marked as left instead, which keeps the history.
- Everything else that belongs only to that person goes with them, and the deletion is
  written to the audit log (name and admission/employee number, no other personal data).
- Before deleting, the page asks GET …/delete-check to show exactly what will go.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select, update

from app import blobstore
from app import models as m
from app.db import Base
from app.deps import Ctx, admin_ctx, office_ctx
from app.util import get_or_404

router = APIRouter(prefix="/api", tags=["cleanup"])


class ConfirmIn(BaseModel):
    confirm_name: str = Field(min_length=1, max_length=150)


def _count(db, model, *where) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where)) or 0


def _same_name(typed: str, name: str) -> bool:
    norm = lambda s: " ".join(s.lower().split())
    return norm(typed) == norm(name)


def _references(db, table_name: str, ident: int) -> list[str]:
    """Tables that still point at this row (safety net before the final delete)."""
    left = []
    for table in Base.metadata.sorted_tables:
        for col in table.columns:
            for fk in col.foreign_keys:
                if fk.column.table.name == table_name and db.scalar(
                        select(func.count()).select_from(table).where(col == ident)):
                    left.append(table.name)
    return left


def _delete_users(db, user_ids: list[int]):
    """Remove login accounts, clearing any 'done by' references to them first."""
    if not user_ids:
        return
    for table in Base.metadata.sorted_tables:
        if table.name == "users":
            continue
        for col in table.columns:
            if any(fk.column.table.name == "users" for fk in col.foreign_keys):
                if col.nullable:
                    db.execute(update(table).where(col.in_(user_ids)).values({col.name: None}))
                else:
                    db.execute(delete(table).where(col.in_(user_ids)))
    db.execute(delete(m.User).where(m.User.id.in_(user_ids)))


# ───── students ─────
def _student_check(db, sid: int) -> dict:
    marks = _count(db, m.Mark, m.Mark.student_id == sid, or_(m.Mark.obtained.is_not(None), m.Mark.absent.is_(True)))
    blockers = []
    if n := _count(db, m.Payment, m.Payment.student_id == sid):
        blockers.append(f"{n} fee payment(s)")
    if n := _count(db, m.Certificate, m.Certificate.student_id == sid):
        blockers.append(f"{n} issued certificate(s)")
    if marks:
        blockers.append(f"{marks} exam mark(s)")
    removes = {
        "attendance days": _count(db, m.Attendance, m.Attendance.student_id == sid),
        "unpaid fee vouchers": _count(db, m.Invoice, m.Invoice.student_id == sid),
        "homework checks": _count(db, m.HomeworkCheck, m.HomeworkCheck.student_id == sid),
        "notes": _count(db, m.StudentNote, m.StudentNote.student_id == sid),
        "documents": _count(db, m.Document, m.Document.owner_type == "student", m.Document.owner_id == sid),
        "leave requests": _count(db, m.LeaveRequest, m.LeaveRequest.student_id == sid),
        "login": _count(db, m.User, m.User.student_id == sid),
    }
    return {"can_delete": not blockers, "blockers": blockers, "removes": {k: v for k, v in removes.items() if v}}


@router.get("/students/{sid}/delete-check")
def student_delete_check(sid: int, ctx: Ctx = Depends(admin_ctx)):
    st = get_or_404(ctx.db, m.Student, sid, "Student")
    return {"name": st.name, "admission_no": st.admission_no, **_student_check(ctx.db, sid)}


@router.post("/students/{sid}/delete")
def delete_student(sid: int, body: ConfirmIn, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    st = get_or_404(db, m.Student, sid, "Student")
    if not _same_name(body.confirm_name, st.name):
        raise HTTPException(422, f"Type the student's name exactly ({st.name}) to confirm.")
    check = _student_check(db, sid)
    if not check["can_delete"]:
        raise HTTPException(409, f"{st.name} has {', '.join(check['blockers'])}, so the record must be kept. "
                                 "Use Withdraw / graduate instead.")
    name, adm, guardian_id = st.name, st.admission_no, st.guardian_id
    inv_ids = db.scalars(select(m.Invoice.id).where(m.Invoice.student_id == sid)).all()
    if inv_ids:
        db.execute(delete(m.InvoiceLine).where(m.InvoiceLine.invoice_id.in_(inv_ids)))
        db.execute(delete(m.Invoice).where(m.Invoice.id.in_(inv_ids)))
    for model in (m.Attendance, m.HomeworkCheck, m.Mark, m.ExamRemark, m.StudentNote, m.Enrollment, m.LeaveRequest):
        db.execute(delete(model).where(model.student_id == sid))
    for d in db.scalars(select(m.Document).where(m.Document.owner_type == "student", m.Document.owner_id == sid)).all():
        blobstore.current().delete(d.stored_as)
        db.delete(d)
    db.execute(update(m.Application).where(m.Application.student_id == sid).values(student_id=None, stage="offered"))
    _delete_users(db, db.scalars(select(m.User.id).where(m.User.student_id == sid)).all())
    db.flush()
    left = _references(db, "students", sid)
    if left:
        db.rollback()
        raise HTTPException(409, f"Can't delete yet: still linked from {', '.join(sorted(set(left)))}.")
    db.delete(st)
    db.flush()
    if guardian_id and not _count(db, m.Student, m.Student.guardian_id == guardian_id):
        g = db.get(m.Guardian, guardian_id)
        if g:
            db.delete(g)
    ctx.audit("delete", "student", sid, f"Deleted student {name} ({adm}) — entered by mistake")
    db.commit()
    return {"ok": True}


# ───── staff ─────
def _staff_check(db, sid: int) -> dict:
    blockers = []
    if n := _count(db, m.Payslip, m.Payslip.staff_id == sid):
        blockers.append(f"{n} payslip(s)")
    removes = {
        "attendance days": _count(db, m.StaffAttendance, m.StaffAttendance.staff_id == sid),
        "subject assignments": _count(db, m.TeachingAssignment, m.TeachingAssignment.staff_id == sid),
        "timetable periods (left empty)": _count(db, m.TimetableSlot, m.TimetableSlot.staff_id == sid),
        "class-teacher roles (left empty)": _count(db, m.Section, m.Section.class_teacher_id == sid),
        "leave requests": _count(db, m.LeaveRequest, m.LeaveRequest.staff_id == sid),
        "documents": _count(db, m.Document, m.Document.owner_type == "staff", m.Document.owner_id == sid),
        "login": _count(db, m.User, m.User.staff_id == sid),
    }
    return {"can_delete": not blockers, "blockers": blockers, "removes": {k: v for k, v in removes.items() if v}}


@router.get("/staff/{sid}/delete-check")
def staff_delete_check(sid: int, ctx: Ctx = Depends(admin_ctx)):
    s = get_or_404(ctx.db, m.Staff, sid, "Staff member")
    check = _staff_check(ctx.db, sid)
    if ctx.user.staff_id == sid:
        check["can_delete"], check["blockers"] = False, check["blockers"] + ["your own login"]
    return {"name": s.name, "employee_no": s.employee_no, **check}


@router.post("/staff/{sid}/delete")
def delete_staff(sid: int, body: ConfirmIn, ctx: Ctx = Depends(admin_ctx)):
    db = ctx.db
    s = get_or_404(db, m.Staff, sid, "Staff member")
    if ctx.user.staff_id == sid:
        raise HTTPException(409, "You can't delete your own staff record.")
    if not _same_name(body.confirm_name, s.name):
        raise HTTPException(422, f"Type the staff member's name exactly ({s.name}) to confirm.")
    check = _staff_check(db, sid)
    if not check["can_delete"]:
        raise HTTPException(409, f"{s.name} has {', '.join(check['blockers'])}, so the record must be kept. "
                                 "Use 'Left the school' instead.")
    name, emp = s.name, s.employee_no
    for model in (m.StaffAttendance, m.TeachingAssignment, m.LeaveRequest):
        db.execute(delete(model).where(model.staff_id == sid))
    db.execute(update(m.TimetableSlot).where(m.TimetableSlot.staff_id == sid).values(staff_id=None))
    db.execute(update(m.Section).where(m.Section.class_teacher_id == sid).values(class_teacher_id=None))
    db.execute(update(m.Homework).where(m.Homework.staff_id == sid).values(staff_id=None))
    for d in db.scalars(select(m.Document).where(m.Document.owner_type == "staff", m.Document.owner_id == sid)).all():
        blobstore.current().delete(d.stored_as)
        db.delete(d)
    _delete_users(db, db.scalars(select(m.User.id).where(m.User.staff_id == sid)).all())
    db.flush()
    left = _references(db, "staff", sid)
    if left:
        db.rollback()
        raise HTTPException(409, f"Can't delete yet: still linked from {', '.join(sorted(set(left)))}.")
    db.delete(s)
    ctx.audit("delete", "staff", sid, f"Deleted staff {name} ({emp}) — entered by mistake")
    db.commit()
    return {"ok": True}


# ───── admission enquiries ─────
@router.delete("/admissions/{aid}")
def delete_application(aid: int, ctx: Ctx = Depends(office_ctx)):
    a = get_or_404(ctx.db, m.Application, aid, "Enquiry")
    if a.student_id:
        raise HTTPException(409, "This enquiry is already enrolled as a student. Delete or withdraw the student instead.")
    ctx.audit("delete", "application", aid, f"Deleted enquiry for {a.name}")
    ctx.db.delete(a)
    ctx.db.commit()
    return {"ok": True}
