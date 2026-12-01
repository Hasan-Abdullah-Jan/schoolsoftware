from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from jose import JWTError

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.user import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        user_id: int = payload.get("user_id")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not user.is_active:
        raise credentials_exception
    return user


def require_branch_scope(current_user: User = Depends(get_current_user)) -> int | None:
    """
    Returns the branch_id a query should be filtered to.
    - super_admin -> None (no filter, sees everything across branches)
    - everyone else -> their own branch_id (hard-enforced, cannot be overridden by query params)

    Use this in every branch-scoped router, e.g.:
        branch_id: int | None = Depends(require_branch_scope)
        query = db.query(Student)
        if branch_id is not None:
            query = query.filter(Student.branch_id == branch_id)
    """
    if current_user.role.name == "super_admin":
        return None
    return current_user.branch_id
