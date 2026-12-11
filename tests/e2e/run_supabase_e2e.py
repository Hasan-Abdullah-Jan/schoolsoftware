"""Browser end-to-end test of Supabase mode, fully local (no real Supabase project touched).

    python tests/e2e/run_supabase_e2e.py [screenshots_dir]

Starts: a throwaway PostgreSQL with all migrations · a stand-in Supabase Auth server · the real
app in Supabase mode (as the restricted app_backend role) · then drives Chromium through
sign-up → pending → approval → portal → suspension."""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "db"))
sys.path.insert(0, str(ROOT))
import conftest  # noqa: E402  (PostgreSQL helpers)


def wait(url, tries=60):
    for _ in range(tries):
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError(f"{url} did not start")


def main():
    shots = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp())
    shots.mkdir(parents=True, exist_ok=True)
    gen = conftest.pg.__wrapped__()
    pg = next(gen)
    procs = []
    env = dict(os.environ, NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost", PYTHONPATH=str(ROOT))
    try:
        pg.fresh_db("e2e")
        pg.psql(file=ROOT / "supabase" / "tests" / "supabase_stub.sql", db="e2e")
        for m in sorted((ROOT / "supabase" / "migrations").glob("*.sql")):
            pg.psql(file=m, db="e2e")
        pg.psql("alter role app_backend login", db="e2e", single_tx=False)
        auth_port, app_port = conftest._free_port(), conftest._free_port()
        base = f"http://127.0.0.1:{auth_port}"
        procs.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "tests.e2e.fake_supabase_auth:app", "--port", str(auth_port)],
                                      cwd=ROOT, env=env | {"FAKE_AUTH_DB": f"postgresql://postgres@127.0.0.1:{pg.port}/e2e",
                                                           "FAKE_AUTH_BASE": base}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        wait(base + "/auth/v1/settings")
        # the first super admin: an auth user + the one-time bootstrap (as the database owner)
        req = urllib.request.Request(base + "/auth/v1/signup", method="POST", headers={"Content-Type": "application/json"},
                                     data=json.dumps({"email": "owner@school.pk", "password": "owner-pass-123",
                                                      "data": {"full_name": "School Owner"}}).encode())
        urllib.request.urlopen(req).read()
        print(pg.psql("select private.bootstrap_super_admin('owner@school.pk')", db="e2e").stdout.strip())
        data_dir = tempfile.mkdtemp()
        procs.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(app_port)], cwd=ROOT,
                                      env=env | {"NEXT_PUBLIC_SUPABASE_URL": base, "NEXT_PUBLIC_SUPABASE_ANON_KEY": "sb_publishable_test",
                                                 "SUPABASE_DB_URL": f"postgresql://app_backend@127.0.0.1:{pg.port}/e2e",
                                                 "ALSHAMS_DATA": data_dir, "ALSHAMS_DEMO": "1"},
                                      stdout=open(shots / "app.log", "w"), stderr=subprocess.STDOUT))
        wait(f"http://127.0.0.1:{app_port}/api/config")
        from app.seed import demo_logins
        r = subprocess.run(["node", str(ROOT / "tests" / "e2e" / "supabase_flow.js")], env=env | {
            "APP_URL": f"http://127.0.0.1:{app_port}", "SHOTS": str(shots), "ADMISSION_NO": demo_logins()[3]["username"]})
        return r.returncode
    finally:
        for p in procs:
            p.terminate()
        try:
            next(gen)
        except StopIteration:
            pass


if __name__ == "__main__":
    sys.exit(main())
