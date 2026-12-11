import hmac
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DB

from app import models as m
from app.config import ON_CLOUDFLARE, SESSION_DAYS, env
from app.db import get_db
from app.deps import Ctx, current_user, get_ctx, local_accounts_only
from app.security import hash_password, make_token, throttle, verify_password
from app.util import school

router = APIRouter(prefix="/api", tags=["auth"])


def _start_session(db: DB, user: m.User, request: Request, response: Response) -> str:
    token = make_token(user.id, user.token_version or 0, SESSION_DAYS)
    user.last_login_at = datetime.now()
    response.set_cookie("alshams_token", token, httponly=True, samesite="strict", max_age=SESSION_DAYS * 86400)
    return token


def _local_only():
    """Local accounts are switched off once Supabase Auth is configured."""
    from app import supa
    if supa.ENABLED:
        raise HTTPException(410, "Sign in with your school account (email or username) instead.")


@router.get("/status")
def status(db: DB = Depends(get_db)):
    s = db.get(m.School, 1)
    has_users = db.scalar(select(func.count()).select_from(m.User)) > 0
    from app.seed import demo_logins
    from app import supa
    if supa.ENABLED:   # accounts live in Supabase; no local setup wizard or demo logins
        return {"setup_needed": False, "demo": bool(s and s.demo), "demo_logins": [], "auth": "supabase",
                "school": {"name": s.name if s else "School", "tagline": s.tagline if s else "", "logo": s.logo if s else ""}}
    from app.routers.google import enabled as google_enabled
    return {"setup_needed": not has_users, "demo": bool(s and s.demo), "auth": "local",
            "google": google_enabled(), "setup_code": _setup_code_required(),
            "demo_logins": demo_logins() if s and s.demo else [],
            "school": {"name": s.name if s else "School", "tagline": s.tagline if s else "",
                       "logo": s.logo if s else ""}}


def _setup_code_required() -> bool:
    return ON_CLOUDFLARE or bool(env("SETUP_CODE"))


def _check_setup_code(given: str):
    """On a public deployment the first visitor must not be able to claim the school.
    The owner sets SETUP_CODE as a secret and types it once in the setup wizard."""
    if not _setup_code_required():
        return
    want = env("SETUP_CODE")
    if not want:
        raise HTTPException(403, "Add a SETUP_CODE secret to this deployment first (Cloudflare → your Worker → "
                                 "Settings → Variables and secrets), then try again.")
    if throttle.blocked("setup-code"):
        raise HTTPException(429, "Too many wrong codes. Please wait 10 minutes.")
    if not hmac.compare_digest((given or "").strip().encode(), want.encode()):
        throttle.fail("setup-code")
        raise HTTPException(403, "That setup code is not right.")


class SetupIn(BaseModel):
    school_name: str = Field(min_length=2, max_length=150)
    campus_name: str = Field("Main Campus", min_length=2, max_length=100)
    principal_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    year_start: date
    setup_code: str = Field("", max_length=200)


@router.post("/setup")
def first_run_setup(body: SetupIn, request: Request, response: Response, db: DB = Depends(get_db)):
    _local_only()
    if db.scalar(select(func.count()).select_from(m.User)):
        raise HTTPException(409, "This school is already set up.")
    _check_setup_code(body.setup_code)
    s = school(db)
    s.name = body.school_name.strip()
    campus = m.Campus(name=body.campus_name.strip(), code="MAIN")
    y0 = body.year_start
    year = m.AcademicYear(name=f"{y0.year}-{str(y0.year + 1)[2:]}", start_date=y0,
                          end_date=date(y0.year + 1, y0.month, 1) - timedelta(days=1), is_current=True)
    db.add_all([campus, year])
    for i, (st, en) in enumerate([("08:00", "08:40"), ("08:40", "09:20"), ("09:20", "10:00"),
                                  ("10:00", "10:30"), ("10:30", "11:10"), ("11:10", "11:50"),
                                  ("11:50", "12:30"), ("12:30", "13:10")], start=1):
        db.add(m.Period(number=i, start=st, end=en, is_break=(i == 4), label="Break" if i == 4 else f"Period {i - (i > 4)}"))
    user = m.User(name=body.principal_name.strip(), username=body.email.strip().lower(),
                  password_hash=hash_password(body.password), role="principal")
    db.add(user)
    db.flush()
    token = _start_session(db, user, request, response)
    db.add(m.AuditLog(user_id=user.id, action="setup", entity="school", summary=f"School set up: {s.name}"))
    db.commit()
    return {"token": token}


class DemoIn(BaseModel):
    setup_code: str = Field("", max_length=200)


@router.post("/setup/demo")
def setup_demo(body: DemoIn | None = None, db: DB = Depends(get_db)):
    """First run only: explore the product with a fully populated sample school."""
    _local_only()
    if db.scalar(select(func.count()).select_from(m.User)):
        raise HTTPException(409, "This school is already set up.")
    _check_setup_code(body.setup_code if body else "")
    db.close()
    from app.seed import seed_demo
    seed_demo()
    return {"ok": True}


class LoginIn(BaseModel):
    username: str
    password: str


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, db: DB = Depends(get_db)):
    _local_only()
    key = body.username.strip().lower()
    wait = throttle.blocked(key)
    if wait:
        raise HTTPException(429, f"Too many attempts. Try again in {max(1, wait // 60)} min.")
    user = db.scalar(select(m.User).where(func.lower(m.User.username) == key))
    if not user or not verify_password(body.password, user.password_hash):
        throttle.fail(key)
        raise HTTPException(401, "That username and password don't match.")
    if not user.is_active:
        raise HTTPException(403, "This account is switched off. Contact the school office.")
    throttle.clear(key)
    token = _start_session(db, user, request, response)
    db.commit()
    return {"token": token}


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie("alshams_token")
    return {"ok": True}


def _public_account(acc):
    if not acc:
        return None
    roles = acc.get("roles") or []
    return {"id": acc["id"], "username": acc["username"], "email": acc.get("email"), "roles": roles,
            "is_super_admin": "super_admin" in roles, "can_manage_accounts": bool({"super_admin", "principal"} & set(roles))}


def _section_payload(sec: m.Section):
    return {"id": sec.id, "label": sec.label, "class_id": sec.class_id}


@router.get("/me")
def me(request: Request, ctx: Ctx = Depends(get_ctx)):
    db, u = ctx.db, ctx.user
    s = school(db)
    years = db.scalars(select(m.AcademicYear).order_by(m.AcademicYear.start_date)).all()
    campuses = db.scalars(select(m.Campus).order_by(m.Campus.id)).all()
    out = {
        "user": {"id": u.id, "name": u.name, "username": u.username, "role": u.role,
                 "campus_id": u.campus_id, "must_change_password": u.must_change_password,
                 "staff_id": u.staff_id, "student_id": u.student_id},
        "school": {"name": s.name, "tagline": s.tagline, "logo": s.logo, "currency": s.currency,
                   "pass_percent": s.pass_percent, "sibling_discount": s.sibling_discount, "late_fee": s.late_fee, "attendance_alert": s.attendance_alert,
                   "working_days": s.working_days, "grade_scale": s.grade_scale, "demo": s.demo,
                   "address": s.address, "phone": s.phone},
        "campuses": [{"id": c.id, "name": c.name, "code": c.code} for c in campuses],
        "years": [{"id": y.id, "name": y.name, "start": y.start_date.isoformat(),
                   "end": y.end_date.isoformat(), "current": y.is_current} for y in years],
        "year": None,
        "today": date.today().isoformat(),
        "auth": "supabase" if getattr(request.state, "account", None) else "local",
        "account": _public_account(getattr(request.state, "account", None)),
    }
    try:
        out["year"] = {"id": ctx.year.id, "name": ctx.year.name}
    except HTTPException:
        pass
    if u.role == "teacher":
        secs = db.scalars(select(m.Section).where(m.Section.id.in_(ctx.teacher_section_ids or {-1}))).all()
        out["sections"] = sorted([_section_payload(x) | {"homeroom": x.id in ctx.homeroom_section_ids} for x in secs],
                                 key=lambda r: (not r["homeroom"], r["label"]))
        assigns = db.scalars(select(m.TeachingAssignment).where(m.TeachingAssignment.staff_id == ctx.staff_id)).all()
        out["subjects"] = [{"section_id": a.section_id, "subject_id": a.subject_id, "subject": a.subject.name,
                            "section": a.section.label} for a in assigns]
    if u.role == "student" and u.student:
        sec = db.get(m.Section, ctx.student_section_id) if ctx.student_section_id else None
        out["student"] = {"id": u.student.id, "name": u.student.name, "admission_no": u.student.admission_no,
                          "section": _section_payload(sec) if sec else None, "photo": u.student.photo}
    return out


class PasswordIn(BaseModel):
    current: str
    new: str = Field(min_length=8, max_length=128)


@router.post("/me/password")
def change_password(body: PasswordIn, request: Request, response: Response,
                    u: m.User = Depends(current_user), db: DB = Depends(get_db)):
    local_accounts_only()
    if not verify_password(body.current, u.password_hash):
        raise HTTPException(400, "Your current password is not correct.")
    if body.new == body.current:
        raise HTTPException(400, "Choose a password different from the current one.")
    u.password_hash = hash_password(body.new)
    u.must_change_password = False
    u.token_version = (u.token_version or 0) + 1   # signs out every other device
    token = _start_session(db, u, request, response)
    db.add(m.AuditLog(user_id=u.id, action="password", entity="user", entity_id=u.id, summary="Changed own password"))
    db.commit()
    return {"token": token}


@router.post("/me/sign-out-everywhere")
def sign_out_everywhere(u: m.User = Depends(current_user), db: DB = Depends(get_db)):
    local_accounts_only()
    u.token_version = (u.token_version or 0) + 1
    db.commit()
    return {"ok": True}
