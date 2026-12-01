"""Password hashing (PBKDF2-HMAC-SHA256, per-user salt) and HMAC-signed session tokens,
using only the standard library."""
import hashlib
import hmac
import secrets
import string
import time
from collections import defaultdict

ITERATIONS = 120_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), ITERATIONS).hex()
    return f"pbkdf2${ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iters, salt, digest = stored.split("$")
        test = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iters)).hex()
        return hmac.compare_digest(test, digest)
    except (ValueError, AttributeError):
        return False


def _secret() -> bytes:
    from app.config import SECRET
    return SECRET.encode()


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
