"""A throwaway local PostgreSQL cluster with a Supabase-like setup, for migration tests.

Skips automatically when PostgreSQL binaries aren't installed."""
import glob
import os
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = sorted((ROOT / "supabase" / "migrations").glob("*.sql"))
STUB = ROOT / "supabase" / "tests" / "supabase_stub.sql"


def _pg_bin():
    for d in sorted(glob.glob("/usr/lib/postgresql/*/bin"), reverse=True):
        if os.path.exists(os.path.join(d, "initdb")):
            return d
    return None


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class PG:
    def __init__(self, bindir, datadir, port, as_user):
        self.bindir, self.datadir, self.port, self.as_user = bindir, datadir, port, as_user

    def _run(self, args, **kw):
        cmd = ([ "runuser", "-u", self.as_user, "--"] if self.as_user else []) + args
        return subprocess.run(cmd, capture_output=True, text=True, **kw)

    def psql(self, sql=None, file=None, db="school", single_tx=True, check=True):
        args = [f"{self.bindir}/psql", "-h", "127.0.0.1", "-p", str(self.port), "-U", "postgres", "-d", db,
                "-v", "ON_ERROR_STOP=1", "-X", "-q", "-At", "-F", "|"]
        if single_tx:
            args.append("-1")
        if file:
            args += ["-f", str(file)]
        else:
            args += ["-c", sql]
        r = self._run(args)
        if check and r.returncode != 0:
            raise AssertionError(f"psql failed:\n{r.stderr}")
        return r

    def q(self, sql):
        return self.psql(sql).stdout.strip()

    def fails(self, sql):
        """Run sql expecting an error; returns the error text."""
        r = self.psql(sql, check=False)
        assert r.returncode != 0, f"expected failure but succeeded: {sql}"
        return r.stderr

    def fresh_db(self, name):
        self.psql(f"drop database if exists {name}", db="postgres", single_tx=False)
        self.psql(f"create database {name}", db="postgres", single_tx=False)


@pytest.fixture(scope="session")
def pg():
    bindir = _pg_bin()
    if not bindir or not shutil.which("runuser" if os.geteuid() == 0 else "true"):
        pytest.skip("PostgreSQL is not installed")
    as_user = "postgres" if os.geteuid() == 0 else None
    tmp = tempfile.mkdtemp(prefix="alshams-pg-")
    if as_user:
        shutil.chown(tmp, as_user)
    datadir, port = os.path.join(tmp, "data"), _free_port()
    pg = PG(bindir, datadir, port, as_user)
    r = pg._run([f"{bindir}/initdb", "-D", datadir, "-U", "postgres", "--auth=trust", "-E", "UTF8"])
    assert r.returncode == 0, r.stderr
    r = pg._run([f"{bindir}/pg_ctl", "-D", datadir, "-o", f"-p {port} -k {tmp} -c listen_addresses=127.0.0.1",
                 "-l", os.path.join(tmp, "log"), "-w", "start"])
    assert r.returncode == 0, r.stderr
    yield pg
    pg._run([f"{bindir}/pg_ctl", "-D", datadir, "-m", "immediate", "stop"])
    shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope="session")
def db(pg):
    """Database with the Supabase stub and every migration applied, each in its own transaction
    (the same way `supabase db push` applies them)."""
    pg.fresh_db("school")
    pg.psql(file=STUB)
    for m in MIGRATIONS:
        pg.psql(file=m)
    return pg
