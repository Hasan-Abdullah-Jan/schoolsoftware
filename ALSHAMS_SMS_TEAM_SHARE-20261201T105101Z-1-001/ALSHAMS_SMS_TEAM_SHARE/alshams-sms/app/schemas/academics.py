from pydantic import BaseModel


class SectionCreate(BaseModel):
    name: str


class SectionOut(BaseModel):
    id: int
    class_id: int
    name: str

    class Config:
        from_attributes = True


class SchoolClassCreate(BaseModel):
    branch_id: int
    name: str


class SchoolClassOut(BaseModel):
    id: int
    branch_id: int
    name: str
    sections: list[SectionOut] = []

    class Config:
        from_attributes = True
