from datetime import time
from typing import Optional, List, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _clean(text: Optional[str]) -> Optional[str]:
    """Trim and collapse spaces; blank becomes None."""
    if text is None:
        return None
    text = " ".join(str(text).split())
    return text or None


def _required(text: str) -> str:
    text = _clean(text)
    if not text:
        raise ValueError("This field can't be blank")
    return text


# ---------- Days & Periods ----------
class DayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    day_id: int
    day_name: str
    is_school_day: bool = True


class DayUpdate(BaseModel):
    is_school_day: bool


class PeriodIn(BaseModel):
    period_id: int = Field(ge=1, le=30)
    period_label: Optional[str] = None
    start_time: time
    end_time: time
    is_break: bool = False

    @model_validator(mode="after")
    def _check_times(self):
        if self.end_time <= self.start_time:
            raise ValueError("End time must be after start time")
        return self


class PeriodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    period_id: int
    period_label: Optional[str] = None
    start_time: time
    end_time: time
    is_break: bool = False


class StatusOut(BaseModel):
    has_routine: bool
    generated_at: Optional[str] = None
    stale: bool


# ---------- Subjects ----------
class SubjectIn(BaseModel):
    subject_name: str = Field(min_length=1)
    subject_code: Optional[str] = None

    @field_validator("subject_name")
    @classmethod
    def _req(cls, v):
        return _required(v)

    @field_validator("subject_code")
    @classmethod
    def _opt(cls, v):
        return _clean(v)


class SubjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    subject_id: int
    subject_name: str
    subject_code: Optional[str] = None


# ---------- Classrooms ----------
class ClassroomIn(BaseModel):
    room_name: str = Field(min_length=1)
    room_type: Optional[str] = None
    capacity: Optional[int] = None

    @field_validator("room_name")
    @classmethod
    def _req(cls, v):
        return _required(v)

    @field_validator("room_type")
    @classmethod
    def _opt(cls, v):
        return _clean(v)


class ClassroomOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    room_id: int
    room_name: str
    room_type: Optional[str] = None
    capacity: Optional[int] = None


# ---------- Teacher availability ----------
class AvailabilityIn(BaseModel):
    day_id: int = Field(ge=1, le=7)
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def _check_times(self):
        if self.end_time <= self.start_time:
            raise ValueError("Available-until time must be after available-from time")
        return self


class AvailabilityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    day_id: int
    start_time: time
    end_time: time


# ---------- Teachers ----------
class TeacherIn(BaseModel):
    name: str = Field(min_length=1)
    designation: Optional[str] = None
    employment_type: Literal["Full-Time", "Part-Time"]
    max_classes_per_day: Optional[int] = Field(default=None, ge=0)
    max_classes_per_week: Optional[int] = Field(default=None, ge=0)
    is_active: bool = True
    # Empty list = available all day on every school day.
    availability: List[AvailabilityIn] = []

    @field_validator("name")
    @classmethod
    def _req(cls, v):
        return _required(v)

    @field_validator("designation")
    @classmethod
    def _opt(cls, v):
        return _clean(v)

    @field_validator("availability")
    @classmethod
    def _one_window_per_day(cls, value):
        days = [a.day_id for a in value]
        if len(days) != len(set(days)):
            raise ValueError("Only one time window per day is allowed")
        return value


class TeacherOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    teacher_id: int
    name: str
    designation: Optional[str] = None
    employment_type: str
    max_classes_per_day: Optional[int] = None
    max_classes_per_week: Optional[int] = None
    is_active: bool
    availability: List[AvailabilityOut] = []


# ---------- Classes ----------
class SchoolClassIn(BaseModel):
    standard: str = Field(min_length=1)
    section: str = Field(min_length=1)
    periods_per_day: int = Field(default=7, ge=1, le=30)

    @field_validator("standard", "section")
    @classmethod
    def _req(cls, v):
        return _required(v)


class SchoolClassOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    class_id: int
    standard: str
    section: str
    periods_per_day: int


# ---------- Subject requirements ----------
class RequirementIn(BaseModel):
    class_id: int
    subject_id: int
    teacher_id: int
    periods_per_week: int = Field(ge=1)
    preferred_room_id: Optional[int] = None
    max_per_day: Optional[int] = Field(default=None, ge=1)


class RequirementOut(RequirementIn):
    model_config = ConfigDict(from_attributes=True)
    requirement_id: int


# ---------- Routine (generated timetable) ----------
class ShortfallOut(BaseModel):
    requirement_id: int
    description: str
    class_name: str
    subject_name: str
    teacher_name: str
    required: int
    scheduled: int


class SkippedOut(BaseModel):
    requirement_id: int
    reason: str


class ProblemOut(BaseModel):
    level: str
    message: str


class GenerateResponse(BaseModel):
    status: str
    message: str
    entries_created: int = 0
    unsatisfied_requirements: List[int] = []
    shortfalls: List[ShortfallOut] = []
    skipped: List[SkippedOut] = []
    problems: List[ProblemOut] = []
