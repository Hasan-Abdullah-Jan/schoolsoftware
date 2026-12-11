"""Google sign-in, the principal's approval queue, setup-code protection and the
pure-Python PBKDF2 used on Cloudflare."""
import base64
import hashlib
import json
import time
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import google
from app.seed import demo_logins

client = TestClient(app)
L = {d["role"]: d for d in demo_logins()}
CID = "test-client.apps.googleusercontent.com"


def H(role):
    r = client.post("/api/auth/login", json={"username": L[role]["username"], "password": L[role]["password"]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _jwt(claims):
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return f"{enc({'alg': 'RS256'})}.{enc(claims)}.sig"


@pytest.fixture
def g(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", CID)
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "s3cret")
    calls = {}

    def sign_in(sub, email, verified=True, tamper=None):
        client.cookies.clear()
        r = client.get("/api/auth/google/start", follow_redirects=False)
        assert r.status_code == 303
        q = parse_qs(urlparse(r.headers["location"]).query)
        assert q["client_id"] == [CID] and q["code_challenge_method"] == ["S256"]
        claims = {"iss": "https://accounts.google.com", "aud": CID, "exp": int(time.time()) + 300,
                  "nonce": q["nonce"][0], "sub": sub, "email": email, "email_verified": verified, "name": "Someone"}
        if tamper:
            claims.update(tamper)

        async def fake_post(url, data, timeout=15):
            calls["data"] = data
            return 200, {"id_token": _jwt(claims)}

        monkeypatch.setattr(google, "post_form", fake_post)
        cb = client.get(f"/api/auth/google/callback?code=abc&state={q['state'][0]}", follow_redirects=False)
        assert cb.status_code == 303 and cb.headers["location"] == "/?google=1"
        out = client.post("/api/auth/google/finish").json()
        client.cookies.clear()
        return out

    sign_in.calls = calls
    return sign_in


def test_status_advertises_google_only_when_configured(g):
    assert client.get("/api/status").json()["google"] is True


def test_staff_email_links_itself_and_pkce_is_sent(g):
    out = g("sub-principal", L["principal"]["username"])
    assert out["status"] == "ok"
    assert len(g.calls["data"]["code_verifier"]) > 40
    me = client.get("/api/me", headers={"Authorization": f"Bearer {out['token']}"}).json()
    assert me["user"]["role"] == "principal"
    assert g("sub-principal", L["principal"]["username"])["status"] == "ok"   # second time by sub


def test_unknown_google_account_gets_nothing_until_principal_links_it(g):
    out = g("sub-stranger", "stranger@gmail.com")
    assert out == {"status": "pending", "email": "stranger@gmail.com"}
    assert "token" not in out
    hp = H("principal")
    # teachers and students can't see or decide requests
    assert client.get("/api/access-requests", headers=H("teacher")).status_code == 403
    req = next(r for r in client.get("/api/access-requests", headers=hp).json() if r["email"] == "stranger@gmail.com")
    teacher = next(u for u in client.get("/api/users", headers=hp).json() if u["role"] == "teacher" and not u["google"])
    assert client.post(f"/api/access-requests/{req['id']}/approve", json={"user_id": teacher["id"]},
                       headers=H("teacher")).status_code == 403
    assert client.post(f"/api/access-requests/{req['id']}/approve", json={"user_id": teacher["id"]}, headers=hp).status_code == 200
    out = g("sub-stranger", "stranger@gmail.com")
    assert out["status"] == "ok"
    me = client.get("/api/me", headers={"Authorization": f"Bearer {out['token']}"}).json()
    assert me["user"]["role"] == "teacher" and me["user"]["id"] == teacher["id"]
    # unlinking ends the Google session and sends them back to the queue
    assert client.post(f"/api/users/{teacher['id']}/unlink-google", headers=hp).status_code == 200
    assert client.get("/api/me", headers={"Authorization": f"Bearer {out['token']}"}).status_code == 401
    assert g("sub-stranger", "stranger@gmail.com")["status"] == "pending"


def test_rejected_and_bad_tokens(g):
    assert g("sub-rej", "rej@gmail.com")["status"] == "pending"
    hp = H("principal")
    req = next(r for r in client.get("/api/access-requests", headers=hp).json() if r["email"] == "rej@gmail.com")
    client.post(f"/api/access-requests/{req['id']}/reject", headers=hp)
    assert g("sub-rej", "rej@gmail.com")["status"] == "rejected"
    assert g("sub-x", "x@gmail.com", verified=False)["status"] == "error"
    assert g("sub-y", "y@gmail.com", tamper={"aud": "someone-else"})["status"] == "error"
    assert g("sub-z", "z@gmail.com", tamper={"nonce": "replayed"})["status"] == "error"
    assert g("sub-w", "w@gmail.com", tamper={"exp": int(time.time()) - 10})["status"] == "error"


def test_callback_rejects_wrong_state_and_missing_cookie(g, monkeypatch):
    client.cookies.clear()
    client.get("/api/auth/google/start", follow_redirects=False)
    client.get("/api/auth/google/callback?code=abc&state=forged", follow_redirects=False)
    assert client.post("/api/auth/google/finish").json()["status"] == "error"
    client.cookies.clear()
    assert client.post("/api/auth/google/finish").json()["status"] == "error"


def test_google_off_without_secrets(monkeypatch):
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    r = client.get("/api/auth/google/start", follow_redirects=False)
    assert r.headers["location"] == "/?google=off"
    assert client.get("/api/status").json()["google"] is False


def test_setup_code_required_when_configured(monkeypatch):
    from app.routers import auth
    monkeypatch.setenv("SETUP_CODE", "right-code")
    with pytest.raises(Exception) as ex:
        auth._check_setup_code("wrong")
    assert ex.value.status_code == 403
    auth._check_setup_code("right-code")
    monkeypatch.setattr(auth, "ON_CLOUDFLARE", True)
    monkeypatch.delenv("SETUP_CODE")
    with pytest.raises(Exception) as ex:
        auth._check_setup_code("anything")
    assert ex.value.status_code == 403 and "SETUP_CODE" in ex.value.detail


def test_pure_python_pbkdf2_matches_openssl(monkeypatch):
    from app import security
    want = hashlib.pbkdf2_hmac("sha256", b"pass word", b"salt", 2000)
    stored = security.hash_password("pass word")
    monkeypatch.delattr(hashlib, "pbkdf2_hmac")
    assert security._pbkdf2_sha256(b"pass word", b"salt", 2000) == want
    assert security.verify_password("pass word", stored)
    assert not security.verify_password("wrong", stored)
