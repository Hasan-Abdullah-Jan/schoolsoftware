"""Supabase mode end to end: FastAPI ⇄ PostgreSQL (as the restricted app_backend role) with
ES256-signed access tokens, exactly like production — only the Auth server itself is simulated
(we mint tokens with our own key and serve its public half as the JWKS)."""
import json
import time
import uuid
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
URL = "https://example-ref.supabase.co"
KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())


class FakeJWKS:
    def get_signing_key_from_jwt(self, token):
        return type("K", (), {"key": KEY.public_key()})()


def token(uid, *, key=KEY, exp=600, aud="authenticated", iss=URL + "/auth/v1", role="authenticated", alg="ES256"):
    now = int(time.time())
    return jwt.encode({"sub": uid, "aud": aud, "iss": iss, "role": role, "iat": now, "exp": now + exp},
                      key, algorithm=alg, headers={"kid": "test"})


def H(uid, **kw):
    return {"Authorization": f"Bearer {token(uid, **kw)}"}


@pytest.fixture(scope="module")
def env(pg, monkeypatch_module):
    pg.fresh_db("supa_it")
    pg.psql(file=ROOT / "supabase" / "tests" / "supabase_stub.sql", db="supa_it")
    for m in sorted((ROOT / "supabase" / "migrations").glob("*.sql")):
        pg.psql(file=m, db="supa_it")
    pg.psql("alter role app_backend login", db="supa_it", single_tx=False)
    from app import supa
    for k, v in {"URL": URL, "ISSUER": URL + "/auth/v1", "PUBLISHABLE_KEY": "sb_publishable_test", "ENABLED": True,
                 "DATABASE_URL": f"postgresql://app_backend@127.0.0.1:{pg.port}/supa_it", "_jwks": FakeJWKS(),
                 "ACCOUNT_TTL": 0}.items():
        monkeypatch_module.setattr(supa, k, v)
    from app.main import app
    return TestClient(app), pg


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


def signup(pg, email, meta, confirmed=True):
    uid = str(uuid.uuid4())
    pg.psql(f"""insert into auth.users (id, email, raw_user_meta_data, email_confirmed_at)
                values ('{uid}', '{email}', '{json.dumps(meta)}'::jsonb, {"now()" if confirmed else "null"})""", db="supa_it")
    return uid


def test_config_and_local_login_switched_off(env):
    c, _ = env
    assert c.get("/api/config").json() == {"auth": "supabase", "supabase_url": URL, "supabase_key": "sb_publishable_test"}
    assert c.post("/api/auth/login", json={"username": "principal@alshams.edu.pk", "password": "principal123"}).status_code == 410
    assert c.get("/api/status").json()["demo_logins"] == []


def test_bad_tokens_are_rejected(env):
    c, pg = env
    uid = signup(pg, "tok@example.com", {"full_name": "Token Test"})
    assert c.get("/api/account", headers=H(uid)).status_code == 200
    for bad in (H(uid, key=OTHER_KEY), H(uid, exp=-120), H(uid, aud="anon"), H(uid, iss="https://evil.example/auth/v1"),
                H(uid, role="anon"), {"Authorization": "Bearer " + jwt.encode({"sub": uid}, "x", algorithm="HS256")},
                {"Authorization": "Bearer " + jwt.encode({"sub": uid, "aud": "authenticated"}, None, algorithm="none")},
                {"Authorization": "Bearer 1.0.9999999999.legacytoken"}):
        assert c.get("/api/me", headers=bad).status_code == 401
        assert c.get("/api/account", headers=bad).status_code == 401


def test_pending_user_is_blocked_from_school_data(env):
    c, pg = env
    uid = signup(pg, "pending@example.com", {"full_name": "Pending Person", "requested_role": "student", "admission_no": "2026-0001"})
    acc = c.get("/api/account", headers=H(uid)).json()
    assert acc["status"] == "pending" and acc["roles"] == [] and acc["request"]["admission_no"] == "2026-0001"
    for path in ("/api/me", "/api/dashboard", "/api/students", "/api/students/1", "/api/fees/student/1", "/api/admin/registrations"):
        r = c.get(path, headers=H(uid))
        assert r.status_code == 403, (path, r.status_code)
    assert c.get("/api/me", headers=H(uid)).json()["detail"]["code"] == "account_pending"


def test_full_approval_flow(env):
    c, pg = env
    from app.seed import demo_logins
    adm_no = demo_logins()[3]["username"]   # a real admission number in the demo school
    owner = signup(pg, "owner@school.pk", {"full_name": "School Owner"})
    pg.psql("select private.bootstrap_super_admin('owner@school.pk')", db="supa_it")
    me = c.get("/api/me", headers=H(owner)).json()
    assert me["user"]["role"] == "principal" and me["account"]["is_super_admin"] and me["auth"] == "supabase"

    stu = signup(pg, "stu@example.com", {"full_name": "Ali Hassan", "username": "ali.h", "requested_role": "student", "admission_no": adm_no})
    tea = signup(pg, "tea@example.com", {"full_name": "Ayesha Khan", "requested_role": "teacher", "employee_no": "EMP-003"})
    regs = c.get("/api/admin/registrations", headers=H(owner)).json()
    by_user = {r["user_id"]: r for r in regs}
    assert {stu, tea} <= set(by_user)

    # students can't approve anything; approval rules come from the database
    assert c.post(f"/api/admin/registrations/{by_user[tea]['id']}/approve", headers=H(stu), json={"role": "teacher"}).status_code == 403
    r = c.post(f"/api/admin/registrations/{by_user[stu]['id']}/approve", headers=H(owner), json={"role": "student", "person_ref": adm_no})
    assert r.status_code == 200, r.text
    r = c.post(f"/api/admin/registrations/{by_user[tea]['id']}/approve", headers=H(owner), json={"role": "teacher", "person_ref": "EMP-003"})
    assert r.status_code == 200, r.text

    s_me = c.get("/api/me", headers=H(stu)).json()
    assert s_me["user"]["role"] == "student" and s_me["student"]["admission_no"] == adm_no
    own = s_me["student"]["id"]
    assert c.get(f"/api/students/{own}", headers=H(stu)).status_code == 200
    assert c.get(f"/api/students/{own + 1}", headers=H(stu)).status_code == 403          # someone else's record
    assert c.get("/api/admin/accounts", headers=H(stu)).status_code == 403                 # not an admin
    t_me = c.get("/api/me", headers=H(tea)).json()
    assert t_me["user"]["role"] == "teacher" and t_me["sections"]                         # linked to staff EMP-003

    # suspend → immediately blocked; reactivate → back
    assert c.post(f"/api/admin/accounts/{stu}/status", headers=H(owner), json={"status": "suspended", "note": "test"}).status_code == 200
    r = c.get("/api/me", headers=H(stu))
    assert r.status_code == 403 and r.json()["detail"]["code"] == "account_suspended"
    assert c.post(f"/api/admin/accounts/{stu}/status", headers=H(owner), json={"status": "active"}).status_code == 200
    assert c.get("/api/me", headers=H(stu)).status_code == 200

    # nobody edits themselves, even the super admin
    assert c.put(f"/api/admin/accounts/{owner}/roles", headers=H(owner), json={"roles": ["student"]}).status_code == 403
    # malformed ids are a clean 422, not a server error
    assert c.post("/api/admin/registrations/not-a-uuid/approve", headers=H(owner), json={"role": "teacher"}).status_code == 422


def test_student_with_wrong_admission_number_stays_unlinked(env):
    c, pg = env
    owner = pg.psql("select id from auth.users where email = 'owner@school.pk'", db="supa_it").stdout.strip()
    uid = signup(pg, "nolink@example.com", {"full_name": "No Link", "requested_role": "student", "admission_no": "9999-9999"})
    rid = pg.psql(f"select id from public.registration_requests where user_id = '{uid}'", db="supa_it").stdout.strip()
    assert c.post(f"/api/admin/registrations/{rid}/approve", headers=H(owner), json={"role": "student", "person_ref": "9999-9999"}).status_code == 200
    r = c.get("/api/me", headers=H(uid))
    assert r.status_code == 403 and r.json()["detail"]["code"] == "account_unlinked"


def test_google_user_completes_registration(env):
    c, pg = env
    uid = signup(pg, "g.user@gmail.com", {"name": "Google User"})
    assert c.get("/api/account", headers=H(uid)).json()["request"] is None
    r = c.post("/api/account/registration", headers=H(uid), json={"requested_role": "teacher", "full_name": "Google User", "employee_no": "EMP-004"})
    assert r.status_code == 200 and r.json()["request"]["status"] == "pending"
    assert c.post("/api/account/registration", headers=H(uid), json={"requested_role": "principal", "full_name": "x y"}).status_code in (409, 422)


def test_username_login_is_throttled_and_never_reveals_email(env, monkeypatch):
    c, pg = env
    signup(pg, "login.user@example.com", {"full_name": "Login User", "username": "login.user"})
    import app.routers.account as acct

    class Resp:
        def __init__(self, code, body):
            self.status_code, self._b, self.headers = code, body, {"content-type": "application/json"}

        def json(self):
            return self._b

    def fake_post(url, headers, json, timeout):
        assert headers["apikey"] == "sb_publishable_test"
        if json == {"email": "login.user@example.com", "password": "right-password"}:
            return Resp(200, {"access_token": "AT", "refresh_token": "RT", "expires_in": 3600, "token_type": "bearer", "user": {"email": "x"}})
        return Resp(400, {"error_code": "invalid_credentials"})
    monkeypatch.setattr(acct.httpx, "post", fake_post)
    monkeypatch.setattr(acct.time, "sleep", lambda s: None)
    ok = c.post("/api/auth/username-login", json={"username": "Login.User", "password": "right-password"})
    assert ok.status_code == 200 and ok.json()["access_token"] == "AT" and "email" not in ok.text
    unknown = c.post("/api/auth/username-login", json={"username": "nobody.here", "password": "x"})
    wrong = c.post("/api/auth/username-login", json={"username": "login.user", "password": "wrong"})
    assert unknown.status_code == wrong.status_code == 401 and unknown.json() == wrong.json()   # same answer either way
    codes = [c.post("/api/auth/username-login", json={"username": "login.user", "password": "wrong"}).status_code for _ in range(8)]
    assert codes[-1] == 429
    avail = c.get("/api/auth/username-available?u=login.user").json()
    assert avail == {"available": False} and "@" not in json.dumps(avail)
