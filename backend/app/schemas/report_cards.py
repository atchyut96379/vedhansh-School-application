from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Remark = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
Stage = Literal["draft", "verified", "coordinator_approved", "principal_approved", "published"]


class GradeBand(BaseModel):
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24)]
    minimum: float = Field(ge=0, le=100)


class ReportCardInput(BaseModel):
    id: UUID | None = None
    section_id: UUID
    student_id: UUID
    term: Label
    starts_on: date
    ends_on: date
    publish_on: date | None = None
    family_access: bool = True
    roll_number: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = ""
    teacher_remarks: Remark = ""
    promotion_status: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""
    grade_bands: list[GradeBand] = Field(default_factory=list, max_length=20)


class ReportSubject(BaseModel):
    name: str
    marks: float
    maximum: float
    grade: str | None


class ReportSnapshot(BaseModel):
    institution: str
    name: str
    admission_number: str
    roll_number: str
    academic_year: str
    classroom: str
    section: str
    teacher_remarks: str
    promotion_status: str
    grade_bands: list[GradeBand]
    subjects: list[ReportSubject]
    exams: list[str]
    attendance: dict[str, int]
    marks: float
    maximum: float
    percentage: float


class Approval(BaseModel):
    stage: Stage
    by: str
    at: datetime
    remarks: str = ""


class ReportCardRecord(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    section_id: UUID
    student_id: UUID
    term: str
    starts_on: date
    ends_on: date
    publish_on: date | None
    family_access: bool
    status: Stage
    snapshot: ReportSnapshot
    approvals: list[Approval]


class ReviewInput(BaseModel):
    card_id: UUID
    expected_stage: Stage
    action: Literal["advance", "return"]
    remarks: Remark = ""
