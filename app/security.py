"""Password hashing (PBKDF2-HMAC-SHA256, per-user salt) and HMAC-signed session tokens,
using only the standard library."""
import hashlib
import hmac
import secrets
import string
import time
from collections import defaultdict

ITERATIONS = 120_000


def _pbkdf2_sha256(password: bytes, salt: bytes, iterations: int) -> bytes:
    """PBKDF2-HMAC-SHA256 (RFC 8018), one 32-byte block. Used where hashlib lacks
    pbkdf2_hmac (Cloudflare's Python has no OpenSSL); gives identical results."""
    if hasattr(hashlib, "pbkdf2_hmac"):
        return hashlib.pbkdf2_hmac("sha256", password, salt, iterations)
    if len(password) > 64:
        password = hashlib.sha256(password).digest()
    key = password.ljust(64, b"\0")
    inner, outer = hashlib.sha256(bytes(b ^ 0x36 for b in key)), hashlib.sha256(bytes(b ^ 0x5C for b in key))

    def prf(msg: bytes) -> bytes:
        i, o = inner.copy(), outer.copy()
        i.update(msg)
        o.update(i.digest())
        return o.digest()

    u = prf(salt + b"\x00\x00\x00\x01")
    acc = int.from_bytes(u, "big")
    for _ in range(iterations - 1):
        u = prf(u)
        acc ^= int.from_bytes(u, "big")
    return acc.to_bytes(32, "big")


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = _pbkdf2_sha256(password.encode(), salt.encode(), ITERATIONS).hex()
    return f"pbkdf2${ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iters, salt, digest = stored.split("$")
        test = _pbkdf2_sha256(password.encode(), salt.encode(), int(iters)).hex()
        return hmac.compare_digest(test, digest)
    except (ValueError, AttributeError):
        return False


def _secret() -> bytes:
    from app.config import secret
    return secret().encode()


def make_token(user_id: int, version: int, days: int) -> str:
    """Stateless signed token: works across serverless instances, revocable via token_version."""
    exp = int(time.time()) + days * 86400
    body = f"{user_id}.{version}.{exp}"
    sig = hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()[:40]
    return f"{body}.{sig}"


def read_token(token: str):
    try:
        uid, ver, exp, sig = token.split(".")
        body = f"{uid}.{ver}.{exp}"
        good = hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()[:40]
        if not hmac.compare_digest(good, sig) or int(exp) < time.time():
            return None
        return int(uid), int(ver)
    except (ValueError, AttributeError):
        return None


def temp_password(length: int = 8) -> str:
    """Readable temporary password (no 0/O/1/l confusion) for printed login slips."""
    alphabet = "".join(c for c in string.ascii_lowercase + string.digits if c not in "0o1l")
    return "".join(secrets.choice(alphabet) for _ in range(length))


class LoginThrottle:
    """At most 6 failed attempts per username per 10 minutes."""
    WINDOW, LIMIT = 600, 6

    def __init__(self):
        self.fails = defaultdict(list)

    def blocked(self, key: str) -> int:
        now = time.time()
        self.fails[key] = [t for t in self.fails[key] if now - t < self.WINDOW]
        if len(self.fails[key]) >= self.LIMIT:
            return int(self.WINDOW - (now - self.fails[key][0])) + 1
        return 0

    def fail(self, key: str):
        self.fails[key].append(time.time())

    def clear(self, key: str):
        self.fails.pop(key, None)


throttle = LoginThrottle()
