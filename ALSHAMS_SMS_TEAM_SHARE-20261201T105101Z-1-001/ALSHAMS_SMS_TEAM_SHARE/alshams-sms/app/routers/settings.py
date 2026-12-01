from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import verify_password, hash_password
from app.models.settings import SchoolProfile
from app.models.user import User
from app.schemas.settings import SchoolSettingsUpdate, SchoolSettingsOut, AdminPasswordChange

router = APIRouter(prefix="/settings", tags=["settings"])

SETTINGS_MANAGER_ROLES = {"super_admin", "branch_admin"}


def _require_manager(current_user: User):
    if current_user.role.name not in SETTINGS_MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only branch/super admin can change school settings")


def _get_or_create_profile(db: Session) -> SchoolProfile:
    profile = db.query(SchoolProfile).first()
    if not profile:
        profile = SchoolProfile(
            school_name="AlShams School System",
            tagline="Excellence in Modern & Islamic Education",
            logo_url="/icon.png",
            contact_phone="+92 21 34567890",
            contact_email="info@alshams.edu.pk",
            address="Block-6, F.B Area, Karachi, Pakistan",
            currency_symbol="Rs.",
            current_session="2025-2026",
            bank_name="Meezan Bank Ltd.",
            bank_account_title="AlShams Education Foundation",
            bank_account_number="0101-0102030405",
            bank_iban="PK12MEZN0001010102030405",
            challan_instructions="1. Pay fee by 10th of every month.\n2. Late fee surcharge of Rs. 100/- applies after due date.\n3. Present stamped voucher for school records.",
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


@router.get("", response_model=SchoolSettingsOut)
def get_school_settings(db: Session = Depends(get_db)):
    return _get_or_create_profile(db)


@router.put("", response_model=SchoolSettingsOut)
def update_school_settings(
    payload: SchoolSettingsUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_manager(current_user)
    profile = _get_or_create_profile(db)
    data = payload.model_dump(exclude_unset=True)
    for field, val in data.items():
        setattr(profile, field, val)

    db.commit()
    db.refresh(profile)
    return profile


@router.post("/change-password")
def change_admin_password(
    payload: AdminPasswordChange,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    if len(payload.new_password) < 6:
        raise HTTPException(status_code=400, detail="New password must be at least 6 characters long")

    current_user.hashed_password = hash_password(payload.new_password)
    db.commit()
    return {"ok": True, "message": "Password changed successfully"}


from pathlib import Path
from datetime import datetime
from fastapi.responses import FileResponse


def _active_db_path() -> Path:
    """The SQLite file the app is really using (from DATABASE_URL), not a guessed name."""
    from app.core.database import engine
    name = engine.url.database
    if name:
        p = Path(name)
        return p if p.is_absolute() else p.resolve()
    return Path("alshams.db").resolve()


@router.get("/backup/download")
def download_database_backup(
    filename: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_manager(current_user)
    if filename:
        clean_name = Path(filename).name
        target = BACKUP_DIR / clean_name
        if target.exists() and target.is_file():
            return FileResponse(
                path=str(target),
                filename=clean_name,
                media_type="application/x-sqlite3",
            )

    # Locate active sqlite database file
    db_path = _active_db_path()
    if not db_path.exists():
        raise HTTPException(status_code=404, detail="Database file not found for backup download")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    snapshot = BACKUP_DIR / f"alshams_backup_{timestamp}.db"
    _safe_sqlite_copy(db_path, snapshot)
    return FileResponse(
        path=str(snapshot),
        filename=snapshot.name,
        media_type="application/x-sqlite3",
    )


import sqlite3
BACKUP_DIR = Path("backups").resolve()
BACKUP_DIR.mkdir(parents=True, exist_ok=True)


def _safe_sqlite_copy(src: Path, dest: Path) -> None:
    """Consistent copy of a live SQLite DB. The database runs in WAL mode, so a plain file
    copy could miss recent saves still sitting in alshams.db-wal; the backup API includes them."""
    src_conn = sqlite3.connect(str(src))
    dest_conn = sqlite3.connect(str(dest))
    try:
        src_conn.backup(dest_conn)
    finally:
        dest_conn.close()
        src_conn.close()


@router.post("/backup/create")
def create_local_backup(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_manager(current_user)
    db_path = _active_db_path()
    if not db_path.exists():
        raise HTTPException(status_code=404, detail="Database file not found")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest_name = f"alshams_snapshot_{timestamp}.db"
    dest_path = BACKUP_DIR / dest_name
    _safe_sqlite_copy(db_path, dest_path)

    size_kb = round(dest_path.stat().st_size / 1024, 1)
    return {
        "ok": True,
        "filename": dest_name,
        "size_kb": size_kb,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "message": f"Snapshot created successfully ({size_kb} KB)",
    }


@router.get("/backup/list")
def list_local_backups(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_manager(current_user)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backups = []
    for f in sorted(BACKUP_DIR.glob("*.db"), key=lambda x: x.stat().st_mtime, reverse=True):
        stat = f.stat()
        backups.append({
            "filename": f.name,
            "size_kb": round(stat.st_size / 1024, 1),
            "size_mb": round(stat.st_size / (1024 * 1024), 2),
            "created_at": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        })
    return backups


