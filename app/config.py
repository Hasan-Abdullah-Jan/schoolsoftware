"""Runtime configuration. Everything lives in one local data folder so the whole
school (database, uploads, backups) can be copied or backed up as a single directory.
On Vercel the filesystem is read-only except /tmp, so a demo database is created there."""
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ON_VERCEL = bool(os.environ.get("VERCEL"))
DATA_DIR = Path(os.environ.get("ALSHAMS_DATA", "/tmp/alshams" if ON_VERCEL else ROOT / "data")).resolve()
DB_PATH = Path(os.environ.get("ALSHAMS_DB", DATA_DIR / "alshams.db")).resolve()
UPLOAD_DIR = DATA_DIR / "uploads"
BACKUP_DIR = DATA_DIR / "backups"
STATIC_DIR = ROOT / "app" / "static"

# Load demo data automatically when the database is empty (always on Vercel previews).
AUTO_DEMO = ON_VERCEL or os.environ.get("ALSHAMS_DEMO") == "1"

SESSION_DAYS = int(os.environ.get("ALSHAMS_SESSION_DAYS", "14"))
MAX_UPLOAD_MB = 10

for d in (DATA_DIR, UPLOAD_DIR, BACKUP_DIR):
    d.mkdir(parents=True, exist_ok=True)


def _load_secret() -> str:
    if os.environ.get("ALSHAMS_SECRET"):
        return os.environ["ALSHAMS_SECRET"]
    if ON_VERCEL:   # every serverless instance must agree; set ALSHAMS_SECRET for real use
        return "alshams-preview-" + os.environ.get("VERCEL_PROJECT_ID", "demo")
    f = DATA_DIR / "secret.key"
    if not f.exists():
        f.write_text(secrets.token_hex(32))
    return f.read_text().strip()


SECRET = _load_secret()
