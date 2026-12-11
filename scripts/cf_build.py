"""Prepare the Cloudflare build (run automatically by `wrangler deploy` via wrangler.jsonc).

- public/                 the web app, served as static assets (index.html + /static/...)
- cloudflare/worker/app/  a copy of the Python package next to the Worker entry point
- python_modules/         the Python packages the Worker needs
Both are generated, so they are git-ignored."""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
PKG = ROOT / "cloudflare" / "worker" / "app"

for d in (PUBLIC, PKG):
    shutil.rmtree(d, ignore_errors=True)

static = ROOT / "app" / "static"
shutil.copytree(static, PUBLIC / "static")
shutil.copy2(static / "index.html", PUBLIC / "index.html")

shutil.copytree(ROOT / "app", PKG, ignore=shutil.ignore_patterns("static", "__pycache__", "*.pyc"))
print(f"public/ and {PKG.relative_to(ROOT)}/ are ready")

# Install the Python packages for the Worker into python_modules/. pywrangler refuses to run
# next to a requirements.txt (that file is for the local and Vercel versions), so it is set
# aside for the few seconds the install takes and always put back.
req, aside = ROOT / "requirements.txt", ROOT / "requirements.txt.cfbuild"
moved = req.exists()
if moved:
    req.rename(aside)
try:
    code = subprocess.call(["uv", "run", "--group", "dev", "pywrangler", "sync"], cwd=ROOT)
finally:
    if moved:
        aside.rename(req)
sys.exit(code)
