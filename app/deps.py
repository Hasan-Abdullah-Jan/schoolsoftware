"""Request context: who is calling, which campus and academic year they work in,
and what they are allowed to see. Every router goes through `Ctx`, so access rules
live in one place instead of being re-implemented per endpoint."""
from functools import cached_property

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session as DB

from app import models as m
from app.db import get_db
from app.security import read_token

STAFF_ROLES = {"principal", "accountant", "teacher"}


class Ctx:
    def __init__(self, db: DB, user: m.User, campus_header: str | None):
        self.db = db
        self.user = user
        self.role = user.role
        if user.campus_id is not None:
            self.campus_id = user.campus_id          # campus-bound users cannot switch
        else:
            self.campus_id = int(campus_header) if campus_header and campus_header.isdigit() else None

    # ---- role checks -------------------------------------------------
    def require(self, *roles: str):
        if self.role not in roles:
            raise HTTPException(403, "You don't have access to this.")
        return self

    @property
    def is_admin(self):
        return self.role == "principal"

    # ---- academic year -----------------------------------------------
    @cached_property
    def year(self) -> m.AcademicYear:
        y = self.db.scalar(select(m.AcademicYear).where(m.AcademicYear.is_current.is_(True)))
        if not y:
            y = self.db.scalar(select(m.AcademicYear).order_by(m.AcademicYear.start_date.desc()))
        if not y:
            raise HTTPException(409, "No academic year configured yet. Add one in Settings.")
        return y

    # ---- scoping -----------------------------------------------------
    @cached_property
    def staff_id(self):
        return self.user.staff_id

    @cached_property
    def teacher_section_ids(self) -> set[int]:
        """Sections a teacher is responsible for: class teacher of, or teaches a subject in."""
        if self.role != "teacher" or not self.staff_id:
            return set()
        a = self.db.scalars(select(m.Section.id).where(m.Section.class_teacher_id == self.staff_id)).all()
        b = self.db.scalars(select(m.TeachingAssignment.section_id)
                            .where(m.TeachingAssignment.staff_id == self.staff_id)).all()
        return set(a) | set(b)

    @cached_property
    def homeroom_section_ids(self) -> set[int]:
        if self.role != "teacher" or not self.staff_id:
            return set()
        return set(self.db.scalars(select(m.Section.id).where(m.Section.class_teacher_id == self.staff_id)).all())

    @cached_property
    def student_section_id(self):
        if self.role != "student":
            return None
        return self.db.scalar(select(m.Enrollment.section_id).where(
            m.Enrollment.student_id == self.user.student_id, m.Enrollment.year_id == self.year.id))

    def visible_section_ids(self) -> set[int] | None:
        """None means 'every section in the current campus filter'."""
        if self.role == "teacher":
            return self.teacher_section_ids
        if self.role == "student":
            return {self.student_section_id} if self.student_section_id else set()
        return None

    def section_query_filter(self, stmt, section_col):
        """Apply campus + role scoping to a statement that has a section id column."""
        ids = self.visible_section_ids()
        if ids is not None:
            stmt = stmt.where(section_col.in_(ids or {-1}))
        if self.campus_id:
            stmt = stmt.where(section_col.in_(
                select(m.Section.id).join(m.SchoolClass).where(m.SchoolClass.campus_id == self.campus_id)))
        return stmt

    def can_see_section(self, section_id: int) -> bool:
        ids = self.visible_section_ids()
        if ids is not None and section_id not in ids:
            return False
        if self.campus_id:
            sec = self.db.get(m.Section, section_id)
            return bool(sec and sec.school_class.campus_id == self.campus_id)
        return True

    def ensure_section(self, section_id: int):
        if not self.can_see_section(section_id):
            raise HTTPException(403, "That class is outside your access.")

    def can_see_student(self, student_id: int) -> bool:
        if self.role == "student":
            return student_id == self.user.student_id
        sec = self.db.scalar(select(m.Enrollment.section_id).where(
            m.Enrollment.student_id == student_id, m.Enrollment.year_id == self.year.id))
        if sec is None:
            # Former students (no enrollment this year) are visible to office roles only.
            return self.role in ("principal", "accountant")
        return self.can_see_section(sec)

    def ensure_student(self, student_id: int):
        if not self.can_see_student(student_id):
            raise HTTPException(403, "That student is outside your access.")

    def campus_filter(self, stmt, campus_col):
        if self.campus_id:
            stmt = stmt.where(or_(campus_col == self.campus_id, campus_col.is_(None)))
        return stmt

    # ---- audit -------------------------------------------------------
    def audit(self, action: str, entity: str, entity_id=None, summary: str = ""):
        self.db.add(m.AuditLog(user_id=self.user.id, action=action, entity=entity,
                               entity_id=entity_id, summary=summary[:400]))


def _token_from(request: Request, authorization: str | None):
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return request.cookies.get("alshams_token")


# Supabase role → the portal it opens (highest wins).
PORTAL = [("super_admin", "principal"), ("principal", "principal"), ("accountant", "accountant"),
          ("teacher", "teacher"), ("student", "student")]
BLOCKED = {"pending": "Your account is waiting for approval by the school.",
           "rejected": "Your registration was not approved.",
           "suspended": "Your account is suspended. Please contact the school office."}


def supabase_user(request: Request, token: str, db: DB) -> m.User:
    """Verified Supabase session → the matching school user. Approval, role and record link come
    ONLY from the database (profiles / user_roles), never from the request."""
    from app import supa
    claims = supa.verify_token(token)
    acc = supa.account(claims["sub"])
    if not acc:
        raise HTTPException(403, {"code": "account_missing", "message": "No school profile exists for this login."})
    request.state.account = acc
    if acc["status"] != "active":
        raise HTTPException(403, {"code": "account_" + acc["status"], "message": BLOCKED.get(acc["status"], "Not allowed.")})
    roles = set(acc.get("roles") or [])
    portal = next((p for r, p in PORTAL if r in roles), None)
    if not portal:
        raise HTTPException(403, {"code": "account_no_role", "message": "Your account has no role yet. Contact the school office."})
    ref = (acc.get("person_ref") or "").strip()
    student = staff = None
    if portal == "student":
        student = db.scalar(select(m.Student).where(m.Student.admission_no == ref)) if ref else None
        if not student:
            raise HTTPException(403, {"code": "account_unlinked", "message":
                                      "Your account isn't linked to a student record yet. The school office will fix this."})
    elif ref:
        staff = db.scalar(select(m.Staff).where(m.Staff.employee_no == ref))
    u = db.scalar(select(m.User).where(m.User.auth_id == acc["id"]))
    if not u:
        u = m.User(auth_id=acc["id"], username=f"sb:{acc['id']}", password_hash="!supabase", name="")
        db.add(u)
    name = acc.get("full_name") or acc.get("username") or "User"
    changed = (u.role, u.name, u.student_id, u.staff_id, u.is_active) != (portal, name, student.id if student else None,
                                                                          staff.id if staff else None, True)
    if changed:
        u.role, u.name, u.is_active = portal, name, True
        u.student_id = student.id if student else None
        u.staff_id = staff.id if staff else None
        u.must_change_password = False
        db.commit()
    return u


def current_user(request: Request, authorization: str | None = Header(None), db: DB = Depends(get_db)) -> m.User:
    token = _token_from(request, authorization)
    if not token:
        raise HTTPException(401, "Please sign in.")
    from app import supa
    if supa.ENABLED:   # Supabase mode: only Supabase sessions are accepted
        if not supa.looks_like_jwt(token):
            raise HTTPException(401, "Your session has ended. Please sign in again.")
        return supabase_user(request, token, db)
    data = read_token(token)
    user = db.get(m.User, data[0]) if data else None
    if not user or not user.is_active or (user.token_version or 0) != data[1]:
        raise HTTPException(401, "Your session has ended. Please sign in again.")
    return user


def get_ctx(user: m.User = Depends(current_user), db: DB = Depends(get_db),
            x_campus: str | None = Header(None)) -> Ctx:
    return Ctx(db, user, x_campus)


def local_accounts_only():
    """Local passwords are disabled in Supabase mode — accounts go through registration + approval."""
    from app import supa
    if supa.ENABLED:
        raise HTTPException(410, "Accounts are managed in Settings → Users & access (Supabase).")


def staff_ctx(ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx.require(*STAFF_ROLES)


def office_ctx(ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx.require("principal", "accountant")


def admin_ctx(ctx: Ctx = Depends(get_ctx)) -> Ctx:
    return ctx.require("principal")
