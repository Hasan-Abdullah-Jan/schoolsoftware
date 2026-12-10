"""Supabase integration (server side).

* Config comes from environment variables only. The browser receives the project URL
  and the PUBLISHABLE key (public by design) through /api/config — never a secret.
* Access tokens are verified locally against the project's published signing keys
  (JWKS; this project signs with ES256). Expiry, audience and issuer are checked.
* Database calls run as the restricted `app_backend` role, which can do nothing except
  execute the checked functions in the `private` schema. The verified user id is placed
  in `request.jwt.claims` for the transaction, so the functions know who is asking.
"""
import json
import os
import time

import jwt
from fastapi import HTTPException

URL = os.environ.get("NEXT_PUBLIC_SUPABASE_URL", "").strip().rstrip("/")
PUBLISHABLE_KEY = os.environ.get("NEXT_PUBLIC_SUPABASE_ANON_KEY", "").strip()
DATABASE_URL = os.environ.get("SUPABASE_DB_URL", "").strip()
LEGACY_JWT_SECRET = os.environ.get("SUPABASE_JWT_SECRET", "").strip()   # only for projects still on shared-secret JWTs

ENABLED = bool(URL and PUBLISHABLE_KEY and DATABASE_URL)
ISSUER = f"{URL}/auth/v1"

_jwks = jwt.PyJWKClient(f"{ISSUER}/.well-known/jwks.json", cache_keys=True, lifespan=3600) if URL else None


def looks_like_jwt(token: str) -> bool:
    return token.count(".") == 2 and token.startswith("ey")


def verify_token(token: str) -> dict:
    """Returns the verified claims, or raises 401."""
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") == "HS256":
            if not LEGACY_JWT_SECRET:
                raise jwt.InvalidTokenError("HS256 tokens are not accepted")
            key, algs = LEGACY_JWT_SECRET, ["HS256"]
        else:
            key, algs = _jwks.get_signing_key_from_jwt(token).key, ["ES256", "RS256", "EdDSA"]
        claims = jwt.decode(token, key, algorithms=algs, audience="authenticated", issuer=ISSUER,
                            options={"require": ["exp", "sub", "iss", "aud"]}, leeway=30)
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "Your session has ended. Please sign in again.")
    if claims.get("role") != "authenticated":
        raise HTTPException(401, "Your session has ended. Please sign in again.")
    return claims


# SQLSTATE → HTTP status for the errors our functions raise on purpose.
_STATUS = {"42501": 403, "22023": 422, "22P02": 422, "P0002": 404, "23505": 409, "23514": 422, "28P01": 503, "08006": 503}


def call(user_id: str | None, sql: str, params: tuple = ()):
    """Run one statement as app_backend on behalf of `user_id`; returns the first column of the first row."""
    import psycopg
    if not ENABLED:
        raise HTTPException(503, "Supabase is not configured on this server.")
    try:
        with psycopg.connect(DATABASE_URL, prepare_threshold=None, connect_timeout=10) as conn:
            with conn.cursor() as cur:
                cur.execute("select set_config('request.jwt.claims', %s, true)",
                            (json.dumps({"sub": user_id, "role": "authenticated"} if user_id else {}),))
                cur.execute(sql, params)
                row = cur.fetchone()
            conn.commit()
        return row[0] if row else None
    except psycopg.errors.UniqueViolation as e:
        msg = "That username is already taken." if "username" in str(e) else "That already exists."
        raise HTTPException(409, msg)
    except psycopg.Error as e:
        code = getattr(e, "sqlstate", None) or ""
        if code in _STATUS:
            raise HTTPException(_STATUS[code], (e.diag.message_primary if e.diag else None) or "Not allowed.")
        raise HTTPException(503, "The school database is not reachable right now. Please try again.")


# Short cache of account lookups so a page load doesn't query the database for every API call.
# A suspension or role change takes effect within this many seconds.
ACCOUNT_TTL = 20
_cache: dict[str, tuple[float, dict | None]] = {}


def account(user_id: str, fresh: bool = False) -> dict | None:
    hit = _cache.get(user_id)
    if hit and not fresh and time.time() - hit[0] < ACCOUNT_TTL:
        return hit[1]
    acc = call(user_id, "select private.account_me()")
    _cache[user_id] = (time.time(), acc)
    if len(_cache) > 5000:
        _cache.clear()
    return acc


def forget(user_id: str):
    _cache.pop(user_id, None)
