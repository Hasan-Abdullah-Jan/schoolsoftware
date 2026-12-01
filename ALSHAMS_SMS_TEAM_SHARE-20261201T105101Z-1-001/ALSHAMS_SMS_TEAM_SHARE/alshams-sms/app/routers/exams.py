from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_branch_scope, get_current_user
from app.core.grading import grade_for_percentage
from app.models.exam import Exam, ExamMark
from app.models.settings import SchoolProfile
from app.models.staff import Staff
from app.models.student import Student
from app.models.teacher_allocation import TeacherAllocation
from app.models.user import User
from app.schemas.exam import ExamCreate, ExamOut, ExamMarkIn, ExamMarkOut, ReportCardOut

router = APIRouter(prefix="/exams", tags=["exams"])

EXAM_MANAGER_ROLES = {"super_admin", "branch_admin"}


def _require_manager(current_user: User):
    if current_user.role.name not in EXAM_MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only branch/super admin can manage exams")


def _mark_to_out(mark: ExamMark) -> ExamMarkOut:
    percentage = float(mark.marks_obtained) / float(mark.max_marks) * 100 if mark.max_marks else 0.0
    return ExamMarkOut(
        id=mark.id,
        exam_id=mark.exam_id,
        student_id=mark.student_id,
        subject=mark.subject,
        marks_obtained=mark.marks_obtained,
        max_marks=mark.max_marks,
        percentage=round(percentage, 2),
        grade=grade_for_percentage(percentage),
    )


def _check_mark_permission(db: Session, current_user: User, student: Student, subject: str):
    if current_user.role.name in EXAM_MANAGER_ROLES:
        return
    if current_user.role.name == "teacher":
        staff = db.query(Staff).filter(Staff.user_id == current_user.id).first()
        if staff and student.section_id is not None:
            allocated = db.query(TeacherAllocation).filter(
                TeacherAllocation.teacher_id == staff.id,
                TeacherAllocation.section_id == student.section_id,
                TeacherAllocation.subject == subject,
            ).first()
            if allocated:
                return
        raise HTTPException(
            status_code=403,
            detail="You are not allocated to teach this subject for this student's section",
        )
    raise HTTPException(status_code=403, detail="Not authorized to enter marks")


@router.get("", response_model=list[ExamOut])
def list_exams(
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    query = db.query(Exam)
    if branch_id is not None:
        query = query.filter(Exam.branch_id == branch_id)
    return query.all()


@router.post("", response_model=ExamOut)
def create_exam(
    payload: ExamCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    _require_manager(current_user)
    if branch_id is not None and payload.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Cannot create an exam outside your branch")

    exam = Exam(**payload.model_dump())
    db.add(exam)
    db.commit()
    db.refresh(exam)
    return exam


@router.post("/{exam_id}/marks", response_model=ExamMarkOut)
def upsert_mark(
    exam_id: int,
    payload: ExamMarkIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    if branch_id is not None and exam.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    student = db.query(Student).filter(Student.id == payload.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if student.branch_id != exam.branch_id:
        raise HTTPException(status_code=400, detail="Student does not belong to this exam's branch")

    _check_mark_permission(db, current_user, student, payload.subject)

    if payload.max_marks <= 0:
        raise HTTPException(status_code=400, detail="max_marks must be greater than 0")
    if payload.marks_obtained < 0:
        raise HTTPException(status_code=400, detail="marks_obtained cannot be negative")
    if payload.marks_obtained > payload.max_marks:
        raise HTTPException(status_code=400, detail="marks_obtained cannot exceed max_marks")

    mark = db.query(ExamMark).filter(
        ExamMark.exam_id == exam_id,
        ExamMark.student_id == payload.student_id,
        ExamMark.subject == payload.subject,
    ).first()
    if mark:
        mark.marks_obtained = payload.marks_obtained
        mark.max_marks = payload.max_marks
        mark.entered_by = current_user.id
    else:
        mark = ExamMark(
            exam_id=exam_id,
            student_id=payload.student_id,
            subject=payload.subject,
            marks_obtained=payload.marks_obtained,
            max_marks=payload.max_marks,
            entered_by=current_user.id,
        )
        db.add(mark)
    db.commit()
    db.refresh(mark)
    return _mark_to_out(mark)


@router.get("/{exam_id}/marks", response_model=list[ExamMarkOut])
def list_marks(
    exam_id: int,
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
    section_id: int | None = None,
    student_id: int | None = None,
):
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    if branch_id is not None and exam.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    query = db.query(ExamMark).filter(ExamMark.exam_id == exam_id)
    if student_id is not None:
        query = query.filter(ExamMark.student_id == student_id)
    if section_id is not None:
        query = query.join(Student, Student.id == ExamMark.student_id).filter(Student.section_id == section_id)
    return [_mark_to_out(m) for m in query.all()]


def _build_single_report_card(db: Session, exam: Exam, student: Student, school: SchoolProfile | None = None) -> ReportCardOut:
    marks = db.query(ExamMark).filter(
        ExamMark.exam_id == exam.id, ExamMark.student_id == student.id
    ).all()
    subjects = [_mark_to_out(m) for m in marks]
    total_obtained = sum((m.marks_obtained for m in marks), Decimal("0"))
    total_max = sum((m.max_marks for m in marks), Decimal("0"))
    percentage = float(total_obtained) / float(total_max) * 100 if total_max else 0.0

    if school is None:
        school = db.query(SchoolProfile).first()
    cls_name = student.school_class.name if student.school_class else "N/A"
    sec_name = student.section.name if student.section else "A"
    full_cls = f"{cls_name} ({sec_name})"

    rank_str = "—"
    if student.class_id:
        from sqlalchemy import func
        all_class_marks = (
            db.query(ExamMark.student_id, func.sum(ExamMark.marks_obtained).label("total"))
            .join(Student, Student.id == ExamMark.student_id)
            .filter(ExamMark.exam_id == exam.id, Student.class_id == student.class_id)
            .group_by(ExamMark.student_id)
            .order_by(func.sum(ExamMark.marks_obtained).desc())
            .all()
        )
        for idx, (st_id, _) in enumerate(all_class_marks, 1):
            if st_id == student.id:
                suffixes = {1: "1st", 2: "2nd", 3: "3rd"}
                rank_str = suffixes.get(idx, f"{idx}th")
                break

    remarks = "Outstanding performance!" if percentage >= 80 else ("Very Good" if percentage >= 70 else ("Good effort, keep improving" if percentage >= 50 else "Needs improvement & extra attention"))

    return ReportCardOut(
        student_id=student.id,
        exam_id=exam.id,
        student_name=f"{student.first_name} {student.last_name or ''}".strip(),
        father_name=student.father_name or (student.guardian.name if student.guardian else "—"),
        admission_no=student.admission_no,
        roll_no=student.roll_no or "—",
        class_name=full_cls,
        exam_name=exam.name,
        session=student.academic_session or (school.current_session if school else "2025-2026"),
        school_name=school.school_name if school else "AlShams School System",
        school_logo=school.logo_url if school else "/icon.png",
        school_phone=school.contact_phone if school else "",
        school_address=school.address if school else "Karachi, Pakistan",
        rank=rank_str,
        remarks=remarks,
        subjects=subjects,
        total_obtained=total_obtained,
        total_max=total_max,
        percentage=round(percentage, 2),
        grade=grade_for_percentage(percentage),
    )


@router.get("/{exam_id}/report-card/{student_id}", response_model=ReportCardOut)
def report_card(
    exam_id: int,
    student_id: int,
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    if branch_id is not None and exam.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if branch_id is not None and student.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    return _build_single_report_card(db, exam, student)


@router.get("/{exam_id}/report-cards", response_model=list[ReportCardOut])
def list_report_cards(
    exam_id: int,
    class_id: int | None = None,
    section_id: int | None = None,
    db: Session = Depends(get_db),
    branch_id: int | None = Depends(require_branch_scope),
):
    exam = db.query(Exam).filter(Exam.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    if branch_id is not None and exam.branch_id != branch_id:
        raise HTTPException(status_code=403, detail="Not authorized for this branch")

    school = db.query(SchoolProfile).first()

    # Find students who have marks in this exam
    q = (
        db.query(Student)
        .join(ExamMark, ExamMark.student_id == Student.id)
        .filter(ExamMark.exam_id == exam_id)
        .distinct()
    )
    if branch_id is not None:
        q = q.filter(Student.branch_id == branch_id)
    if class_id is not None:
        q = q.filter(Student.class_id == class_id)
    if section_id is not None:
        q = q.filter(Student.section_id == section_id)

    students = q.order_by(Student.class_id, Student.roll_no).all()
    return [_build_single_report_card(db, exam, s, school) for s in students]

