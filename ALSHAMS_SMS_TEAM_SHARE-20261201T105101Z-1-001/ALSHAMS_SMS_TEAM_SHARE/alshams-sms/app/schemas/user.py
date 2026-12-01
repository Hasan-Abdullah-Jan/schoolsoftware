from pydantic import BaseModel


class UserOut(BaseModel):
    id: int
    email: str
    role: str
    branch_id: int | None
    branch_name: str | None

    class Config:
        from_attributes = True
