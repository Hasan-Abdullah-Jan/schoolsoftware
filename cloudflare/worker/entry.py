"""Cloudflare Workers entry point for AlShams School OS.

Layout on Cloudflare
- The web app (HTML/CSS/JS) is served as static assets straight from Cloudflare's edge;
  no Python runs for those requests.
- Requests under /api/ reach `Default.fetch`, which only forwards them to one Durable
  Object, `School`. That keeps the stateless Worker far below the free plan's per-request
  CPU limit, while the Durable Object gets the full 30 seconds.
- `School` runs the same FastAPI app as the local version. Its SQLite database file lives in
  memory and is copied into the Durable Object's own durable storage after every request
  that changed something, split into chunks so only changed parts are rewritten. The reply
  is held back until that write is confirmed, so a "saved" message always means saved.
- Uploaded documents go to a separate table in the same durable storage.

The `app` package is copied next to this file by scripts/cf_build.py during the build.
"""
import asyncio
import base64
import hashlib
import os
import traceback
from urllib.parse import urlparse

from workers import DurableObject, Response, WorkerEntrypoint, asgi

from app import blobstore
from app.config import DB_PATH, RUNTIME_ENV
from app.db import CHANGES, engine
from app.main import app

CHUNK = 768 * 1024          # raw bytes per stored row (about 1 MB once base64-encoded)
ENV_KEYS = ("ALSHAMS_SECRET", "SETUP_CODE", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "PUBLIC_URL",
            "ALSHAMS_DEMO", "ALSHAMS_SESSION_DAYS")


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _field(row, key):
    try:
        return getattr(row, key)
    except AttributeError:
        return row[key]


class DurableFiles:
    """Blob store for uploaded documents, inside the Durable Object's SQLite storage."""

    def __init__(self, sql):
        self.sql = sql

    def put(self, name: str, data: bytes) -> None:
        self.sql.exec("DELETE FROM files WHERE name = ?", name)
        for n, start in enumerate(range(0, max(len(data), 1), CHUNK)):
            self.sql.exec("INSERT INTO files (name, i, data) VALUES (?, ?, ?)", name, n, _b64(data[start:start + CHUNK]))

    def get(self, name: str) -> bytes | None:
        rows = self.sql.exec("SELECT data FROM files WHERE name = ? ORDER BY i", name).toArray()
        parts = [base64.b64decode(str(_field(r, "data"))) for r in rows]
        return b"".join(parts) if parts else None

    def delete(self, name: str) -> None:
        self.sql.exec("DELETE FROM files WHERE name = ?", name)


class School(DurableObject):
    def __init__(self, ctx, env):
        super().__init__(ctx, env)
        self.lock = asyncio.Lock()
        self.loaded = False
        self.hashes: list[str] = []
        self.last_error = None

    @property
    def sql(self):
        raw = getattr(self.ctx, "_ctx", self.ctx)     # the plain JS object, without RPC wrapping
        return raw.storage.sql

    def _read_env(self):
        """Copy the Worker's variables and secrets for the app, on every request, so a
        secret added in the dashboard is picked up without relying on os.environ."""
        sources = [self.env, getattr(self.env, "_env", None)]
        try:
            from workers import env as global_env
            sources += [global_env, getattr(global_env, "_env", None)]
        except Exception:
            pass
        for key in ENV_KEYS:
            val = None
            for src in sources:
                if src is None:
                    continue
                for get in (lambda: getattr(src, key), lambda: src[key]):
                    try:
                        v = get()
                    except Exception:
                        continue
                    if v is not None and not callable(v) and str(v).strip() and str(v) != "undefined":
                        val = str(v).strip()
                        break
                if val:
                    break
            if val:
                RUNTIME_ENV[key] = val
                os.environ[key] = val
            else:
                RUNTIME_ENV.pop(key, None)

    def _health(self):
        import json
        return Response(json.dumps({
            "ok": self.loaded,
            "settings_present": {k: bool(RUNTIME_ENV.get(k)) for k in ENV_KEYS if k not in ("ALSHAMS_DEMO", "ALSHAMS_SESSION_DAYS")},
            "last_error": self.last_error,
            "last_app_error": (__import__("app.main", fromlist=["LAST_ERROR"]).LAST_ERROR or [None])[0]}), headers={"content-type": "application/json", "cache-control": "no-store"})

    def _load(self):
        sql = self.sql
        sql.exec("CREATE TABLE IF NOT EXISTS db_chunks (i INTEGER PRIMARY KEY, data TEXT NOT NULL, h TEXT NOT NULL)")
        sql.exec("CREATE TABLE IF NOT EXISTS files (name TEXT NOT NULL, i INTEGER NOT NULL, data TEXT NOT NULL, "
                 "PRIMARY KEY (name, i))")
        rows = sql.exec("SELECT i, data, h FROM db_chunks ORDER BY i").toArray()
        parts, hashes = [], []
        for expected, r in enumerate(rows):
            if int(_field(r, "i")) != expected:
                raise RuntimeError("Stored database is incomplete; refusing to start with partial data.")
            parts.append(base64.b64decode(str(_field(r, "data"))))
            hashes.append(str(_field(r, "h")))
        engine.dispose()                       # no connection may hold the old file open
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        for leftover in (DB_PATH, DB_PATH.with_name(DB_PATH.name + "-journal")):
            leftover.unlink(missing_ok=True)
        if parts:
            DB_PATH.write_bytes(b"".join(parts))
        CHANGES["dirty"] = False
        self.hashes = hashes
        blobstore.use(DurableFiles(sql))
        self.loaded = True

    def _persist(self):
        """Copy changed parts of the database file into durable storage (one atomic write)."""
        if not CHANGES["dirty"] or not DB_PATH.exists():
            return
        raw = DB_PATH.read_bytes()
        chunks = [raw[i:i + CHUNK] for i in range(0, len(raw), CHUNK)]
        sql = self.sql
        hashes = []
        for n, part in enumerate(chunks):
            h = hashlib.blake2b(part, digest_size=16).hexdigest()
            hashes.append(h)
            if n >= len(self.hashes) or self.hashes[n] != h:
                sql.exec("INSERT OR REPLACE INTO db_chunks (i, data, h) VALUES (?, ?, ?)", n, _b64(part), h)
        if len(self.hashes) > len(chunks):
            sql.exec("DELETE FROM db_chunks WHERE i >= ?", len(chunks))
        self.hashes = hashes
        CHANGES["dirty"] = False

    def _note(self, exc):
        """Remember where the last failure happened (type and code location only, no data)."""
        tb = traceback.extract_tb(exc.__traceback__)
        where = next((f"{f.filename.rsplit('/', 1)[-1]}:{f.lineno} in {f.name}" for f in reversed(tb)
                      if "/app/" in f.filename or "entry.py" in f.filename), tb[-1].name if tb else "?")
        self.last_error = f"{type(exc).__name__} at {where}"

    async def fetch(self, request):
        async with self.lock:          # one request at a time: the database has one writer
            self._read_env()
            if not self.loaded:
                try:
                    self._load()
                except Exception as exc:
                    traceback.print_exc()
                    self._note(exc)
                    return _error(503, "The school database could not be opened. Please try again in a minute.")
            if urlparse(request.url).path == "/api/health":
                return self._health()
            failed = None
            try:
                response = await asgi.fetch(app, request, self.env)
            except Exception as exc:     # committed work is still saved below
                failed = exc
                traceback.print_exc()
                self._note(exc)
            try:
                self._persist()
            except Exception as exc:
                traceback.print_exc()
                self._note(exc)
                self.loaded = False      # start again from the last saved copy
                return _error(503, "Your change could not be saved. Please try again.")
            if failed is not None:
                return _error(500, "The server hit a problem. Please try again.")
            return response


def _error(status: int, message: str):
    import json
    return Response(json.dumps({"detail": message}), status=status, headers={"content-type": "application/json"})


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        if not urlparse(request.url).path.startswith("/api/"):
            return _error(404, "Not found.")
        stub = self.env.SCHOOL.getByName("school")
        return await stub.fetch(request)
