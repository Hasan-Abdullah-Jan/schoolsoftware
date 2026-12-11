"""AlShams School OS — FastAPI application. Serves the JSON API under /api and the web app at /."""
import threading

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select

from app import models as m
from app.config import AUTO_DEMO, STATIC_DIR
from app.db import SessionLocal, init_db
from app.routers import (account, admin, admissions, attendance, auth, cleanup, comms, exams, fees, finance, google, homework,
                         insights, office, staff, structure, students, timetable)

app = FastAPI(title="AlShams School OS", version="2.0", docs_url="/api/docs", openapi_url="/api/openapi.json")

_ready = threading.Lock()
_initialised = False


def ensure_ready():
    """Create tables and (on preview deployments) load demo data — once per process."""
    global _initialised
    if _initialised:
        return
    with _ready:
        if _initialised:
            return
        init_db()
        if AUTO_DEMO:
            db = SessionLocal()
            try:
                empty = db.scalar(select(func.count()).select_from(m.User)) == 0
            finally:
                db.close()
            if empty:
                from app.seed import seed_demo
                seed_demo()
        _initialised = True


@app.middleware("http")
async def _boot(request: Request, call_next):
    ensure_ready()
    # treat "?section_id=" the same as leaving the filter out
    qs = request.scope.get("query_string", b"")
    if qs:
        from urllib.parse import parse_qsl, urlencode
        request.scope["query_string"] = urlencode([(k, v) for k, v in parse_qsl(qs.decode(), keep_blank_values=True) if v != ""]).encode()
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


LAST_ERROR: list[str] = []


@app.exception_handler(Exception)
async def _crash(request: Request, exc: Exception):
    """Unexpected errors: log the details, remember where it happened (no data), answer plainly."""
    import traceback
    traceback.print_exception(exc)
    tb = traceback.extract_tb(exc.__traceback__)
    where = next((f"{f.filename.rsplit('/', 1)[-1]}:{f.lineno} in {f.name}" for f in reversed(tb) if "/app/" in f.filename), "?")
    LAST_ERROR[:] = [f"{type(exc).__name__} at {where} ({request.method} {request.url.path})"]
    return JSONResponse(status_code=500, content={"detail": "The server hit a problem. Please try again."})


@app.exception_handler(RequestValidationError)
async def _validation(_: Request, exc: RequestValidationError):
    """Turn pydantic's error list into one plain sentence the UI can show."""
    first = exc.errors()[0] if exc.errors() else {}
    field = " → ".join(str(p) for p in first.get("loc", [])[1:]) or "input"
    msg = first.get("msg", "Invalid input").replace("Value error, ", "")
    return JSONResponse(status_code=422, content={"detail": f"{field.replace('_', ' ').capitalize()}: {msg}"})


for r in (account, auth, google, cleanup, structure, students, staff, admissions, attendance, timetable, homework, exams, fees, finance,
          comms, insights, admin, office):
    app.include_router(r.router)


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
def _api_404(path: str):
    raise HTTPException(404, "Not found.")


if STATIC_DIR.is_dir():   # on Cloudflare the web app is served as static assets instead
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = (STATIC_DIR / path).resolve()
        if path and f.is_file() and STATIC_DIR in f.parents:
            return FileResponse(f)
        return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})
