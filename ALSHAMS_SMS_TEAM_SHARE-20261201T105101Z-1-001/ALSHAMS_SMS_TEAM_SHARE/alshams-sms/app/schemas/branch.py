from pydantic import BaseModel


class BranchOut(BaseModel):
    id: int
    name: str
    code: str

    class Config:
        from_attributes = True
