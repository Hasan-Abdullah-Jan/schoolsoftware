from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.core.database import Base, engine, upgrade_schema, ensure_default_data
from app.core.config import settings
import app.models  # Ensures all models are imported and registered on Base
from app.routers import (
    auth,
    students,
    attendance,
    branches,
    fees,
    academics,
    staff,
    timetable,
    exams,
    reports,
    settings as settings_router,
    importer,
    accounts,
    payroll,
    transport,
    library,
    communication,
    admissions,
    discipline,
)

# Create tables, upgrade schema for new columns, and ensure baseline roles/admin exist
Base.metadata.create_all(bind=engine)
upgrade_schema()
ensure_default_data()

app = FastAPI(title=settings.APP_NAME)

app.include_router(auth.router)
app.include_router(students.router)
app.include_router(attendance.router)
app.include_router(branches.router)
app.include_router(fees.router)
app.include_router(academics.router)
app.include_router(staff.router)
app.include_router(staff.teachers_router)
app.include_router(timetable.router)
app.include_router(exams.router)
app.include_router(reports.router)
app.include_router(settings_router.router)
app.include_router(importer.router)
app.include_router(accounts.router)
app.include_router(payroll.router)
app.include_router(transport.router)
app.include_router(library.router)
app.include_router(communication.router)
app.include_router(admissions.router)
app.include_router(discipline.router)



@app.get("/health")
def health():
    return {"app": settings.APP_NAME, "status": "running"}


# Mounted last so API routes above take precedence; serves the admin dashboard at "/".
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
