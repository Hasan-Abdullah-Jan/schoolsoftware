"""Supabase accounts: public config, username login, registration and admin user management.

Every decision (who is approved, which role, who may approve) is made inside the database
functions in supabase/migrations/…_auth_accounts.sql. This router only verifies the caller's
Supabase session and passes their user id along."""
import re
import time

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from app import supa

router = APIRouter(prefix="/api", tags=["accounts"])


def _need():
    if not supa.ENABLED:
        raise HTTPException(404, "Not found.")


def _caller(authorization: str | None) -> str:
    _need()
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Please sign in.")
    return supa.verify_token(authorization[7:].strip())["sub"]


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return (fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown"))[:60]


@router.get("/config")
def config():
    """Public settings for the browser. Only the project URL and publishable key — both public by design."""
    if not supa.ENABLED:
        return {"auth": "local"}
    return {"auth": "supabase", "supabase_url": supa.URL, "supabase_key": supa.PUBLISHABLE_KEY}


# ───── username login (no email is ever revealed) ─────
class UsernameLogin(BaseModel):
    username: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=200)


GENERIC = "That username and password don't match."


@router.post("/auth/username-login")
def username_login(body: UsernameLogin, request: Request):
    _need()
    uname = body.username.strip().lower()
    keys = [f"u:{uname}", f"ip:{_client_ip(request)}"]
    if supa.call(None, "select private.login_blocked(%s, 8, 15)", (keys,)):
        raise HTTPException(429, "Too many attempts. Please wait 15 minutes and try again.")
    email = supa.call(None, "select private.email_for_username(%s)", (uname,)) if re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,29}", uname) else None
    if not email:
        supa.call(None, "select private.login_failed(%s)", (keys,))
        time.sleep(0.4)   # keep timing similar to a real password check
        raise HTTPException(401, GENERIC)
    import httpx   # only needed in Supabase mode
    try:
        r = httpx.post(f"{supa.URL}/auth/v1/token?grant_type=password", timeout=15,
                       headers={"apikey": supa.PUBLISHABLE_KEY, "Content-Type": "application/json"},
                       json={"email": email, "password": body.password})
    except httpx.HTTPError:
        raise HTTPException(503, "The sign-in service is not reachable right now. Please try again.")
    if r.status_code == 200:
        supa.call(None, "select private.login_succeeded(%s)", (keys[0],))
        s = r.json()
        return {k: s.get(k) for k in ("access_token", "refresh_token", "expires_in", "expires_at", "token_type")}
    err = (r.json() if r.headers.get("content-type", "").startswith("application/json") else {}) or {}
    if err.get("error_code") == "email_not_confirmed":
        raise HTTPException(403, "Please confirm your email first — check your inbox for the link.")
    supa.call(None, "select private.login_failed(%s)", (keys,))
    raise HTTPException(401, GENERIC)


@router.get("/auth/username-available")
def username_available(u: str = ""):
    _need()
    u = u.strip().lower()[:40]
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,29}", u):
        return {"available": False, "reason": "Use 3–30 lowercase letters, numbers, dots, dashes or underscores."}
    return {"available": bool(supa.call(None, "select private.username_available(%s)", (u,)))}


# ───── the signed-in user's own account ─────
@router.get("/account")
def my_account(authorization: str | None = Header(None)):
    uid = _caller(authorization)
    acc = supa.account(uid, fresh=True)
    if not acc:
        raise HTTPException(404, "No school profile exists for this login.")
    return acc


class RegistrationIn(BaseModel):
    requested_role: str
    full_name: str = Field(min_length=2, max_length=120)
    admission_no: str = Field("", max_length=30)
    employee_no: str = Field("", max_length=30)
    message: str = Field("", max_length=500)
    username: str | None = Field(None, max_length=30)


@router.post("/account/registration")
def submit_registration(body: RegistrationIn, authorization: str | None = Header(None)):
    uid = _caller(authorization)
    out = supa.call(uid, "select private.submit_registration(%s, %s, %s, %s, %s, %s)",
                    (body.requested_role, body.full_name, body.admission_no, body.employee_no, body.message, body.username))
    supa.forget(uid)
    return out


# ───── administration (super admin / principal — enforced in the database) ─────
@router.get("/admin/registrations")
def list_registrations(status: str = "pending", authorization: str | None = Header(None)):
    if status not in ("pending", "approved", "rejected", "all"):
        raise HTTPException(422, "Unknown status.")
    return supa.call(_caller(authorization), "select private.admin_list_registrations(%s)", (status,))


@router.get("/admin/accounts")
def list_accounts(q: str = "", status: str = "all", authorization: str | None = Header(None)):
    if status not in ("pending", "active", "rejected", "suspended", "all"):
        raise HTTPException(422, "Unknown status.")
    return supa.call(_caller(authorization), "select private.admin_list_accounts(%s, %s)", (q.strip()[:60], status))


class ApproveIn(BaseModel):
    role: str
    person_ref: str = Field("", max_length=40)
    note: str = Field("", max_length=300)


@router.post("/admin/registrations/{rid}/approve")
def approve(rid: str, body: ApproveIn, authorization: str | None = Header(None)):
    out = supa.call(_caller(authorization), "select private.approve_registration(%s::uuid, %s::public.app_role, %s, null, %s)",
                    (rid, body.role, body.person_ref, body.note))
    return out


class RejectIn(BaseModel):
    note: str = Field(min_length=3, max_length=300)


@router.post("/admin/registrations/{rid}/reject")
def reject(rid: str, body: RejectIn, authorization: str | None = Header(None)):
    return supa.call(_caller(authorization), "select private.reject_registration(%s::uuid, %s)", (rid, body.note))


class StatusIn(BaseModel):
    status: str
    note: str = Field("", max_length=300)


@router.post("/admin/accounts/{uid}/status")
def set_status(uid: str, body: StatusIn, authorization: str | None = Header(None)):
    out = supa.call(_caller(authorization), "select private.set_account_status(%s::uuid, %s, %s)", (uid, body.status, body.note))
    supa.forget(uid)
    return out


class RolesIn(BaseModel):
    roles: list[str] = Field(min_length=1, max_length=5)
    person_ref: str | None = Field(None, max_length=40)


@router.put("/admin/accounts/{uid}/roles")
def set_roles(uid: str, body: RolesIn, authorization: str | None = Header(None)):
    out = supa.call(_caller(authorization), "select private.set_account_roles(%s::uuid, %s::public.app_role[], %s, null)",
                    (uid, body.roles, body.person_ref))
    supa.forget(uid)
    return out
