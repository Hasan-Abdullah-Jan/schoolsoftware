from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.branch import Branch
from app.models.user import User
from app.schemas.branch import BranchOut

router = APIRouter(prefix="/branches", tags=["branches"])


@router.get("", response_model=list[BranchOut])
def list_branches(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Every authenticated user can see the branch list (needed for e.g. the
    # transfer-target dropdown); actual data access still goes through
    # require_branch_scope on the branch-scoped resources themselves.
    return db.query(Branch).all()
