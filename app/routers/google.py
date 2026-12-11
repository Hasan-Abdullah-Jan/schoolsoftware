"""Sign in with Google, plus the principal's approval queue for new Google accounts.

How it works
- The browser is sent to Google with a random state, nonce and PKCE verifier, all kept in a
  short-lived signed cookie, never in the URL we control.
- Google sends the browser back with a one-time code. The server swaps it for an ID token
  directly with Google over HTTPS, then checks issuer, audience, expiry, nonce and that
  Google has verified the email. No Google password ever reaches this app.
- Google alone grants nothing. A Google account works only once it is linked to a school
  account, which already carries the role, campus and profile:
    * a staff account whose login is that exact (Google-verified) email links itself;
    * anyone else lands in "Access requests" until the principal links or rejects them.
- The outcome travels back to the page in another signed, http-only cookie that the page
  redeems once via POST /api/auth/google/finish, so session tokens never appear in URLs.
"""
import base64
import hashlib
import hmac
import json
import secrets
import time
import urllib.parse
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DB

from app import models as m
from app.config import env, secret
from app.db import SessionLocal, get_db
from app.deps import Ctx, admin_ctx, local_accounts_only
from app.net import post_form
from app.util import get_or_404

router = APIRouter(prefix="/api", tags=["google"])

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = {"https://accounts.google.com", "accounts.google.com"}
STATE_COOKIE, RESULT_COOKIE = "alshams_g", "alshams_gr"
COOKIE_PATH = "/api/auth/google"
MAX_PENDING = 300


def client_id() -> str:
    return env("GOOGLE_CLIENT_ID")


def enabled() -> bool:
    from app import supa
    return bool(client_id() and env("GOOGLE_CLIENT_SECRET")) and not supa.ENABLED


# ───── signed cookies ─────
def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _sign(purpose: str, data: dict, ttl: int) -> str:
    body = _b64(json.dumps({**data, "exp": int(time.time()) + ttl}).encode())
    mac = hmac.new(secret().encode(), f"{purpose}.{body}".encode(), hashlib.sha256).hexdigest()
    return f"{body}.{mac}"


def _unsign(purpose: str, value: str | None) -> dict | None:
    try:
        body, mac = (value or "").split(".")
        good = hmac.new(secret().encode(), f"{purpose}.{body}".encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(good, mac):
            return None
        data = json.loads(_unb64(body))
        return data if data.get("exp", 0) >= time.time() else None
    except (ValueError, TypeError):
        return None


def _base_url(request: Request) -> str:
    configured = env("PUBLIC_URL").rstrip("/")
    if configured:
        return configured
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    return f"{proto}://{request.url.netloc}"


def _cookie(resp: Response, request: Request, name: str, value: str, ttl: int):
    resp.set_cookie(name, value, max_age=ttl, path=COOKIE_PATH, httponly=True, samesite="lax",
                    secure=_base_url(request).startswith("https://"))


def _done(request: Request, outcome: dict) -> RedirectResponse:
    resp = RedirectResponse("/?google=1", status_code=303)
    resp.delete_cookie(STATE_COOKIE, path=COOKIE_PATH)
    _cookie(resp, request, RESULT_COOKIE, _sign("google-result", outcome, 300), 300)
    return resp


# ───── the sign-in flow ─────
@router.get("/auth/google/start")
def google_start(request: Request):
    if not enabled():
        return RedirectResponse("/?google=off", status_code=303)
    state, nonce, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    challenge = _b64(hashlib.sha256(verifier.encode()).digest())
    params = {"client_id": client_id(), "redirect_uri": f"{_base_url(request)}{COOKIE_PATH}/callback",
              "response_type": "code", "scope": "openid email profile", "state": state, "nonce": nonce,
              "code_challenge": challenge, "code_challenge_method": "S256", "prompt": "select_account"}
    resp = RedirectResponse(f"{AUTH_URL}?{urllib.parse.urlencode(params)}", status_code=303)
    _cookie(resp, request, STATE_COOKIE, _sign("google-state", {"s": state, "n": nonce, "v": verifier}, 600), 600)
    return resp


def _claims_from_id_token(id_token: str) -> dict:
    # The token came straight from Google's token endpoint over TLS, so per OpenID Connect
    # Core 3.1.3.7 its signature check may be skipped; every claim is still validated below.
    try:
        return json.loads(_unb64(id_token.split(".")[1]))
    except (IndexError, ValueError):
        return {}


@router.get("/auth/google/callback")
async def google_callback(request: Request):
    if not enabled():
        return RedirectResponse("/?google=off", status_code=303)
    q = request.query_params
    saved = _unsign("google-state", request.cookies.get(STATE_COOKIE))
    if q.get("error"):
        return _done(request, {"k": "error", "msg": "Google sign-in was cancelled."})
    if not saved or not q.get("code") or not hmac.compare_digest(saved["s"], q.get("state", "")):
        return _done(request, {"k": "error", "msg": "That sign-in link expired. Please try again."})
    status, tok = await post_form(TOKEN_URL, {
        "code": q["code"], "client_id": client_id(), "client_secret": env("GOOGLE_CLIENT_SECRET"),
        "redirect_uri": f"{_base_url(request)}{COOKIE_PATH}/callback", "grant_type": "authorization_code",
        "code_verifier": saved["v"]})
    if status != 200 or "id_token" not in tok:
        return _done(request, {"k": "error", "msg": "Google did not confirm the sign-in. Please try again."})
    c = _claims_from_id_token(tok["id_token"])
    ok = (c.get("iss") in ISSUERS and c.get("aud") == client_id() and int(c.get("exp", 0)) > time.time()
          and c.get("nonce") == saved["n"] and c.get("sub"))
    if not ok:
        return _done(request, {"k": "error", "msg": "Google's answer could not be verified. Please try again."})
    if c.get("email_verified") is not True or not c.get("email"):
        return _done(request, {"k": "error", "msg": "Your Google email is not verified with Google."})
    return _done(request, _resolve(str(c["sub"]), str(c["email"]).strip().lower(), str(c.get("name") or "")[:150]))


def _resolve(sub: str, email: str, name: str) -> dict:
    """Match the Google identity to a school account, or queue it for the principal."""
    db = SessionLocal()
    try:
        user = db.scalar(select(m.User).where(m.User.google_sub == sub))
        if not user:
            # A staff login that is exactly this Google-verified email links itself.
            cand = db.scalar(select(m.User).where(func.lower(m.User.username) == email, m.User.role != "student"))
            if cand and not cand.google_sub:
                cand.google_sub, cand.google_email = sub, email
                db.add(m.AuditLog(user_id=cand.id, action="link", entity="user", entity_id=cand.id,
                                  summary=f"Google account {email} linked (same email as login)"))
                user = cand
        if user:
            if not user.is_active:
                db.commit()
                return {"k": "error", "msg": "Your school account is switched off. Please contact the school office."}
            db.commit()
            return {"k": "ok", "uid": user.id, "ver": user.token_version or 0}
        req = db.scalar(select(m.AccessRequest).where(m.AccessRequest.google_sub == sub))
        if req and req.status == "rejected":
            return {"k": "rejected", "email": email}
        if not req:
            if db.scalar(select(func.count()).select_from(m.AccessRequest).where(m.AccessRequest.status == "pending")) >= MAX_PENDING:
                return {"k": "error", "msg": "The school is not accepting new requests right now."}
            req = m.AccessRequest(google_sub=sub, email=email, name=name)
            db.add(req)
        req.email, req.name, req.last_seen_at = email, name or req.name, datetime.now()
        if req.status == "approved":    # its account was unlinked later: ask again
            req.status, req.user_id = "pending", None
        db.commit()
        return {"k": "pending", "email": email}
    finally:
        db.close()


@router.post("/auth/google/finish")
def google_finish(request: Request, response: Response, db: DB = Depends(get_db)):
    """The page calls this once after returning from Google to learn the outcome."""
    from app.routers.auth import _start_session
    out = _unsign("google-result", request.cookies.get(RESULT_COOKIE))
    response.delete_cookie(RESULT_COOKIE, path=COOKIE_PATH)
    if not out:
        return {"status": "error", "message": "Google sign-in did not finish. Please try again."}
    if out["k"] == "ok":
        user = db.get(m.User, out["uid"])
        if not user or not user.is_active or (user.token_version or 0) != out["ver"]:
            return {"status": "error", "message": "Please sign in again."}
        token = _start_session(db, user, request, response)
        db.commit()
        return {"status": "ok", "token": token}
    if out["k"] in ("pending", "rejected"):
        return {"status": out["k"], "email": out["email"]}
    return {"status": "error", "message": out.get("msg", "Google sign-in failed.")}


# ───── principal: access requests ─────
@router.get("/access-requests")
def access_requests(ctx: Ctx = Depends(admin_ctx)):
    local_accounts_only()
    rows = ctx.db.scalars(select(m.AccessRequest).order_by(
        (m.AccessRequest.status != "pending"), m.AccessRequest.last_seen_at.desc()).limit(200))
    return [{"id": r.id, "email": r.email, "name": r.name, "status": r.status,
             "requested_at": r.created_at.isoformat(timespec="minutes"),
             "last_seen": r.last_seen_at.isoformat(timespec="minutes") if r.last_seen_at else None,
             "user": {"id": r.user.id, "name": r.user.name, "username": r.user.username, "role": r.user.role} if r.user else None}
            for r in rows]


class ApproveIn(BaseModel):
    user_id: int


@router.post("/access-requests/{rid}/approve")
def approve_request(rid: int, body: ApproveIn, ctx: Ctx = Depends(admin_ctx)):
    local_accounts_only()
    r = get_or_404(ctx.db, m.AccessRequest, rid, "Request")
    if r.status != "pending":
        raise HTTPException(409, "This request was already decided.")
    u = get_or_404(ctx.db, m.User, body.user_id, "Account")
    if not u.is_active:
        raise HTTPException(409, "That account is switched off. Switch it on first.")
    if u.google_sub and u.google_sub != r.google_sub:
        raise HTTPException(409, f"{u.name} is already linked to another Google account ({u.google_email}). Unlink it first.")
    other = ctx.db.scalar(select(m.User).where(m.User.google_sub == r.google_sub, m.User.id != u.id))
    if other:
        raise HTTPException(409, f"This Google account is already linked to {other.name}.")
    u.google_sub, u.google_email = r.google_sub, r.email
    r.status, r.user_id, r.decided_by, r.decided_at = "approved", u.id, ctx.user.id, datetime.now()
    ctx.audit("approve", "user", u.id, f"Google {r.email} linked to {u.name} ({u.role})")
    ctx.db.commit()
    return {"ok": True}


@router.post("/access-requests/{rid}/reject")
def reject_request(rid: int, ctx: Ctx = Depends(admin_ctx)):
    local_accounts_only()
    r = get_or_404(ctx.db, m.AccessRequest, rid, "Request")
    if r.status == "approved":
        raise HTTPException(409, "Approved requests can't be rejected — unlink the account instead.")
    r.status, r.decided_by, r.decided_at = "rejected", ctx.user.id, datetime.now()
    ctx.audit("reject", "access_request", r.id, f"Google {r.email} rejected")
    ctx.db.commit()
    return {"ok": True}


@router.post("/access-requests/{rid}/reopen")
def reopen_request(rid: int, ctx: Ctx = Depends(admin_ctx)):
    local_accounts_only()
    r = get_or_404(ctx.db, m.AccessRequest, rid, "Request")
    if r.status != "rejected":
        raise HTTPException(409, "Only rejected requests can be reopened.")
    r.status, r.decided_by, r.decided_at = "pending", None, None
    ctx.audit("reopen", "access_request", r.id, f"Google {r.email} back to pending")
    ctx.db.commit()
    return {"ok": True}


@router.post("/users/{uid}/unlink-google")
def unlink_google(uid: int, ctx: Ctx = Depends(admin_ctx)):
    local_accounts_only()
    u = get_or_404(ctx.db, m.User, uid, "User")
    if not u.google_sub:
        raise HTTPException(409, "No Google account is linked.")
    email = u.google_email
    u.google_sub, u.google_email = None, None
    u.token_version = (u.token_version or 0) + 1      # sign out sessions started with Google
    ctx.audit("unlink", "user", u.id, f"Google {email} unlinked from {u.name}")
    ctx.db.commit()
    return {"ok": True}
