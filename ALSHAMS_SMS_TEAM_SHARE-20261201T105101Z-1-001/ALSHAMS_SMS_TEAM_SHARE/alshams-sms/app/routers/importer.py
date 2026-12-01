from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_branch_scope, get_current_user
from app.models.user import User
from app.services import smart_import

router = APIRouter(prefix="/importer", tags=["importer"])

IMPORTER_MANAGER_ROLES = {"super_admin", "branch_admin"}


def _require_manager(current_user: User):
    if current_user.role.name not in IMPORTER_MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Only branch/super admin can bulk import data")


async def _read_rows(file: UploadFile) -> list[list]:
    content = await file.read()
    try:
        rows = smart_import.read_rows(content, file.filename)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if len(rows) < 2:
        raise HTTPException(status_code=400, detail="The file must contain a header row and at least one data row.")
    return rows


@router.post("/detect")
async def detect_file_type(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    """
    Reads a file's header row (and up to 3 sample data rows) and reports what
    kind of data it looks like, without writing anything to the database.
    Use this to preview a file before committing it with /importer/auto.
    """
    rows = await _read_rows(file)
    headers = rows[0]
    detected_type, scores = smart_import.detect_data_type(headers)

    return {
        "detected_type": detected_type,
        "detected_type_label": smart_import.FRIENDLY_TYPE_NAMES.get(detected_type) if detected_type else None,
        "confidence_scores": scores,
        "headers": [smart_import.normalize_header(h) for h in headers],
        "row_count": len(rows) - 1,
        "sample_rows": [list(r) for r in rows[1:4]],
        "ambiguous": detected_type is None,
    }


@router.post("/auto")
async def auto_import(
    file: UploadFile = File(...),
    data_type: str | None = Query(default=None, description="Override auto-detection: students, staff, expenses, library_books, or vehicles"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    """
    Detects what kind of data a file contains (students, staff, expenses,
    library books, or transport vehicles) and imports it into the matching
    module. Pass data_type to skip detection and force a specific importer.
    """
    _require_manager(current_user)
    target_branch_id = branch_id or 1
    rows = await _read_rows(file)
    headers = rows[0]

    if data_type:
        if data_type not in smart_import.IMPORTERS:
            raise HTTPException(status_code=400, detail=f"Unknown data_type '{data_type}'. Choose one of: {list(smart_import.IMPORTERS)}")
        resolved_type = data_type
    else:
        resolved_type, scores = smart_import.detect_data_type(headers)
        if not resolved_type:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Could not confidently tell what kind of data this file contains. "
                    "Call /importer/detect first to preview it, or pass ?data_type=... to force it. "
                    f"Scores: {scores}"
                ),
            )

    try:
        result = smart_import.IMPORTERS[resolved_type](db, rows, target_branch_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return {
        "success": True,
        "detected_type": resolved_type,
        "detected_type_label": smart_import.FRIENDLY_TYPE_NAMES.get(resolved_type, resolved_type),
        **result,
    }


@router.post("/students")
async def import_students_excel(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    branch_id: int | None = Depends(require_branch_scope),
):
    """
    Bulk imports students from an Excel (.xlsx/.xls) or CSV file. Kept as a
    dedicated endpoint (in addition to /importer/auto) since it's the
    dashboard's primary import flow.
    """
    _require_manager(current_user)
    target_branch_id = branch_id or 1
    rows = await _read_rows(file)

    try:
        result = smart_import.import_students(db, rows, target_branch_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return {"success": True, **result}
