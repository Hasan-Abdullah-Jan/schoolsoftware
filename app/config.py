"""Runtime configuration. Everything lives in one local data folder so the whole
school (database, uploads, backups) can be copied or backed up as a single directory.
On Vercel the filesystem is read-only except /tmp, so a demo database is created there."""
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ON_VERCEL = bool(os.environ.get("VERCEL"))
# Cloudflare Workers run Python in WebAssembly (Pyodide). There the database file lives in
# memory and the Durable Object in cloudflare/worker/entry.py saves it to durable storage.
ON_CLOUDFLARE = sys.platform == "emscripten"
DATA_DIR = Path(os.environ.get("ALSHAMS_DATA", "/tmp/alshams" if (ON_VERCEL or ON_CLOUDFLARE) else ROOT / "data")).resolve()
DB_PATH = Path(os.environ.get("ALSHAMS_DB", DATA_DIR / "alshams.db")).resolve()
UPLOAD_DIR = DATA_DIR / "uploads"
BACKUP_DIR = DATA_DIR / "backups"
STATIC_DIR = ROOT / "app" / "static"

# Load demo data automatically when the database is empty (always on Vercel previews).
# Never on Cloudflare: that is the real school, set up through the first-run wizard.
AUTO_DEMO = (ON_VERCEL and not ON_CLOUDFLARE) or os.environ.get("ALSHAMS_DEMO") == "1"

SESSION_DAYS = int(os.environ.get("ALSHAMS_SESSION_DAYS", "14"))
MAX_UPLOAD_MB = 10

for d in (DATA_DIR, UPLOAD_DIR, BACKUP_DIR):
    d.mkdir(parents=True, exist_ok=True)


# Settings handed over by the hosting platform at request time (Cloudflare Worker secrets
# arrive as bindings, not as process environment variables). Checked before os.environ.
RUNTIME_ENV: dict[str, str] = {}


def env(name: str, default: str = "") -> str:
    return (RUNTIME_ENV.get(name) or os.environ.get(name) or default).strip()


def _load_secret() -> str:
    if env("ALSHAMS_SECRET"):
        return env("ALSHAMS_SECRET")
    if ON_VERCEL or ON_CLOUDFLARE:
        # Never fall back to a guessable value: anyone could forge a session with it.
        # A random per-instance secret is safe; logins just don't carry across instances
        # until ALSHAMS_SECRET is set in the Vercel project settings.
        import sys
        print("WARNING: ALSHAMS_SECRET is not set; using a random per-instance secret.", file=sys.stderr)
        return secrets.token_hex(32)
    f = DATA_DIR / "secret.key"
    if not f.exists():
        f.write_text(secrets.token_hex(32))
    return f.read_text().strip()


_secret_cache: list[str] = []


def secret() -> str:
    """Read lazily: on Cloudflare the Worker secrets are only known once a request arrives.
    A random fallback is never kept once the real ALSHAMS_SECRET shows up."""
    real = env("ALSHAMS_SECRET")
    if real:
        return real
    if not _secret_cache:
        _secret_cache.append(_load_secret())
    return _secret_cache[0]
