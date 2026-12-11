"""School settings, user access, audit trail and backups (principal only)."""
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app import models as m
from app.config import DB_PATH
from app.deps import Ctx, admin_ctx, local_accounts_only
from app.security import hash_password, temp_password
from app.util import get_or_404, school

router = APIRouter(prefix="/api", tags=["admin"])
EDITABLE = ["name", "tagline", "address", "phone", "email", "logo", "currency", "bank_name", "bank_title",
            "bank_account", "bank_iban", "fee_due_day", "late_fee", "sibling_discount", "pass_percent",
            "attendance_alert", "working_days", "grade_scale", "challan_note"]


@router.get("/settings")
def get_settings(ctx: Ctx = Depends(admin_ctx)):
    s = school(ctx.db)
    return {k: getattr(s, k) for k in EDITABLE}


class SettingsIn(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=150)
    tagline: str | None = None
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    logo: str | None = None
    currency: str | None = None
    bank_name: str | None = None
    bank_title: str | None = None
    bank_account: str | None = None
    bank_iban: str | None = None
    fee_due_day: int | None = Field(None, ge=1, le=28)
    late_fee: int | None = Field(None, ge=0)
    sibling_discount: int | None = Field(None, ge=0, le=100)
    pass_percent: int | None = Field(None, ge=1, le=100)
    attendance_alert: int | None = Field(None, ge=1, le=100)
    working_days: list[int] | None = None
    grade_scale: list[dict] | None = None
    challan_note: str | None = None


@router.patch("/settings")
def save_settings(body: SettingsIn, ctx: Ctx = Depends(admin_ctx)):
    s = school(ctx.db)
    data = body.model_dump(exclude_unset=True)
    if data.get("logo") and len(data["logo"]) > 400_000:
        raise HTTPException(413, "Logo is too large. Use an image under 300 KB.")
    if "grade_scale" in data:
        scale = sorted(data["grade_scale"], key=lambda b: -int(b["min"]))
        if not scale or int(scale[-1]["min"]) != 0:
            raise HTTPException(422, "The lowest grade must start at 0%.")
        data["grade_scale"] = [{"min": int(b["min"]), "grade": str(b["grade"])[:4], "remark": str(b.get("remark", ""))[:40]} for b in scale]
    for k, v in data.items():
        setattr(s, k, v)
    ctx.audit("update", "settings", 1, ", ".join(k for k in data if k != "logo") or "logo")
    ctx.db.commit()
    return {"ok": True}


@router.get("/users")
def users(ctx: Ctx = Depends(admin_ctx), role: str = ""):
    local_accounts_only()
    stmt = select(m.User).order_by(m.User.role, m.User.name)
    if role:
        stmt = stmt.where(m.User.role == role)
    else:
        stmt = stmt.where(m.User.role != "student")
    return [{"id": u.id, "name": u.name, "username": u.username, "role": u.role, "active": u.is_active,
             "campus": u.campus.name if u.campus else "All campuses", "google": u.google_email,
             "last_login": u.last_login_at.isoformat(timespec="minutes") if u.last_login_at else None}
            for u in ctx.db.scalars(stmt.limit(500))]


class UserPatch(BaseModel):
    active: bool | None = None
    role: str | None = None
    campus_id: int | None = None


@router.patch("/users/{uid}")
def edit_user(uid: int, body: UserPatch, ctx: Ctx = Depends(admin_ctx)):
    local_accounts_only()
    u = get_or_404(ctx.db, m.User, uid, "User")
    if u.id == ctx.user.id and (body.active is False or (body.role and body.role != "principal")):
        raise HTTPException(409, "You can't switch off or demote your own account.")
    if body.role and body.role not in ("principal", "accountant", "teacher"):
        raise HTTPException(422, "Unknown role.")
    if body.role and u.role == "student":
        raise HTTPException(409, "Student accounts can't change role.")
    data = body.model_dump(exclude_unset=True)
    if "active" in data:
        u.is_active = data["active"]
        u.token_version = (u.token_version or 0) + 1
    if "role" in data:
        u.role = data["role"]
    if "campus_id" in data:
        u.campus_id = data["campus_id"]
    ctx.audit("update", "user", u.id, f"{u.name}: {data}")
    ctx.db.commit()
    return {"ok": True}


@router.post("/users/{uid}/reset-password")
def reset_password(uid: int, ctx: Ctx = Depends(admin_ctx)):
    local_accounts_only()
    u = get_or_404(ctx.db, m.User, uid, "User")
    pw = temp_password()
    u.password_hash, u.must_change_password = hash_password(pw), True
    u.token_version = (u.token_version or 0) + 1
    ctx.audit("reset", "user", u.id, f"Password reset for {u.name}")
    ctx.db.commit()
    return {"username": u.username, "password": pw}


@router.get("/audit")
def audit(ctx: Ctx = Depends(admin_ctx), entity: str = "", q: str = "", limit: int = 100, offset: int = 0):
    stmt = select(m.AuditLog).order_by(m.AuditLog.at.desc())
    if entity:
        stmt = stmt.where(m.AuditLog.entity == entity)
    if q:
        stmt = stmt.where(m.AuditLog.summary.ilike(f"%{q}%"))
    total = ctx.db.scalar(select(func.count()).select_from(stmt.subquery()))
    return {"total": total, "items": [{"id": a.id, "at": a.at.isoformat(timespec="minutes"), "user": a.user.name if a.user else "System",
                                       "action": a.action, "entity": a.entity, "entity_id": a.entity_id, "summary": a.summary}
                                      for a in ctx.db.scalars(stmt.limit(min(limit, 500)).offset(offset))]}


@router.get("/backup")
def backup(ctx: Ctx = Depends(admin_ctx)):
    """A consistent copy of the live database, safe to take while the school is working."""
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    try:
        src, dst = sqlite3.connect(DB_PATH), sqlite3.connect(tmp.name)
        with dst:
            src.backup(dst)
        src.close()
        dst.close()
        data = Path(tmp.name).read_bytes()
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    ctx.audit("backup", "database", None, "Downloaded a backup")
    ctx.db.commit()
    return Response(data, media_type="application/octet-stream", headers={
        "Content-Disposition": f'attachment; filename="alshams-backup-{datetime.now():%Y%m%d-%H%M}.db"'})
