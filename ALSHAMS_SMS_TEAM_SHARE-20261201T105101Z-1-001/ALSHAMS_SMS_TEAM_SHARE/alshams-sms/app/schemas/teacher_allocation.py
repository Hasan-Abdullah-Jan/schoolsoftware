from pydantic import BaseModel


class TeacherAllocationCreate(BaseModel):
    section_id: int
    subject: str
    is_class_teacher: bool = False


class TeacherAllocationOut(BaseModel):
    id: int
    teacher_id: int
    section_id: int
    subject: str
    is_class_teacher: bool

    class Config:
        from_attributes = True
