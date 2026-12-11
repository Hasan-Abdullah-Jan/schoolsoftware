"""A tiny stand-in for Supabase Auth (GoTrue) — TEST USE ONLY.

Implements just the endpoints supabase-js and our backend use (signup, password/refresh token,
user, logout, settings, JWKS), signs ES256 tokens like a real Supabase project, and writes users
into a local PostgreSQL `auth.users` table so the real sign-up trigger runs.

    FAKE_AUTH_DB=postgresql://postgres@127.0.0.1:5432/e2e uvicorn tests.e2e.fake_supabase_auth:app --port 9999
"""
import json
import os
import secrets
import time
import uuid

import jwt
import psycopg
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

DB = os.environ["FAKE_AUTH_DB"]
BASE = os.environ.get("FAKE_AUTH_BASE", "http://127.0.0.1:9999")
KEY = ec.generate_private_key(ec.SECP256R1())
KID = "fake-key-1"
USERS: dict[str, dict] = {}        # email -> {id, password, meta}
REFRESH: dict[str, str] = {}       # refresh token -> email

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def user_json(u):
    return {"id": u["id"], "aud": "authenticated", "role": "authenticated", "email": u["email"],
            "email_confirmed_at": "2026-01-01T00:00:00Z", "user_metadata": u["meta"], "app_metadata": {"provider": "email"},
            "identities": [{"id": u["id"], "provider": "email"}], "created_at": "2026-01-01T00:00:00Z"}


def session(u):
    now = int(time.time())
    at = jwt.encode({"sub": u["id"], "aud": "authenticated", "role": "authenticated", "email": u["email"],
                     "iss": f"{BASE}/auth/v1", "iat": now, "exp": now + 3600, "session_id": str(uuid.uuid4())},
                    KEY, algorithm="ES256", headers={"kid": KID})
    rt = secrets.token_urlsafe(24)
    REFRESH[rt] = u["email"]
    return {"access_token": at, "token_type": "bearer", "expires_in": 3600, "expires_at": now + 3600,
            "refresh_token": rt, "user": user_json(u)}


@app.get("/auth/v1/.well-known/jwks.json")
def jwks():
    jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(KEY.public_key()))
    return {"keys": [jwk | {"kid": KID, "alg": "ES256", "use": "sig"}]}


@app.get("/auth/v1/settings")
def settings():
    return {"external": {"email": True, "google": True}, "mailer_autoconfirm": False, "disable_signup": False}


@app.post("/auth/v1/signup")
async def signup(request: Request):
    b = await request.json()
    email = b["email"].lower()
    if email in USERS:   # like Supabase with confirmations on: don't reveal that the email exists
        return user_json(USERS[email]) | {"identities": []}
    uid = str(uuid.uuid4())
    with psycopg.connect(DB) as c:
        c.execute("insert into auth.users (id, email, raw_user_meta_data, email_confirmed_at) values (%s, %s, %s, now())",
                  (uid, email, json.dumps(b.get("data") or {})))
    USERS[email] = {"id": uid, "email": email, "password": b["password"], "meta": b.get("data") or {}}
    return user_json(USERS[email])      # no session: the user must confirm (we auto-confirm) and sign in


@app.post("/auth/v1/token")
async def token(request: Request, grant_type: str):
    b = await request.json()
    if grant_type == "password":
        u = USERS.get((b.get("email") or "").lower())
        if not u or u["password"] != b.get("password"):
            return JSONResponse({"code": 400, "error_code": "invalid_credentials", "msg": "Invalid login credentials"}, 400)
        return session(u)
    if grant_type == "refresh_token":
        email = REFRESH.pop(b.get("refresh_token"), None)
        if not email:
            return JSONResponse({"code": 400, "error_code": "refresh_token_not_found", "msg": "Invalid Refresh Token"}, 400)
        return session(USERS[email])
    raise HTTPException(400, "unsupported grant")


@app.get("/auth/v1/user")
def get_user(authorization: str = Header("")):
    try:
        claims = jwt.decode(authorization[7:], KEY.public_key(), algorithms=["ES256"], audience="authenticated")
    except jwt.PyJWTError:
        return JSONResponse({"code": 401, "msg": "invalid JWT"}, 401)
    u = next(x for x in USERS.values() if x["id"] == claims["sub"])
    return user_json(u)


@app.put("/auth/v1/user")
async def update_user(request: Request, authorization: str = Header("")):
    claims = jwt.decode(authorization[7:], KEY.public_key(), algorithms=["ES256"], audience="authenticated")
    b = await request.json()
    u = next(x for x in USERS.values() if x["id"] == claims["sub"])
    if b.get("password"):
        u["password"] = b["password"]
    return user_json(u)


@app.post("/auth/v1/logout")
def logout():
    return Response(status_code=204)
