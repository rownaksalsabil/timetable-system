from sqlalchemy import (
    Column, Integer, SmallInteger, String, Boolean, Time, ForeignKey,
    UniqueConstraint, CheckConstraint
)
from sqlalchemy.orm import relationship
from .database import Base


class Day(Base):
    __tablename__ = "days"
    day_id = Column(SmallInteger, primary_key=True)
    day_name = Column(String(10), nullable=False, unique=True)
    # Fixed school-week setting. The solver only schedules on these days.
    is_school_day = Column(Boolean, nullable=False, default=True)


class Period(Base):
    __tablename__ = "periods"
    period_id = Column(SmallInteger, primary_key=True)
    period_label = Column(String(20))
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    is_break = Column(Boolean, nullable=False, default=False)


class Subject(Base):
    __tablename__ = "subjects"
    subject_id = Column(Integer, primary_key=True, autoincrement=True)
    subject_name = Column(String(100), nullable=False, unique=True)
    subject_code = Column(String(20), unique=True)


class Classroom(Base):
    __tablename__ = "classrooms"
    room_id = Column(Integer, primary_key=True, autoincrement=True)
    room_name = Column(String(50), nullable=False, unique=True)
    room_type = Column(String(30))
    capacity = Column(Integer)


class Teacher(Base):
    __tablename__ = "teachers"
    teacher_id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    designation = Column(String(50))
    employment_type = Column(String(10), nullable=False)  # 'Full-Time' / 'Part-Time'
    max_classes_per_day = Column(SmallInteger)
    max_classes_per_week = Column(SmallInteger)
    is_active = Column(Boolean, nullable=False, default=True)

    # No availability rows = available every period of every school day.
    # Any rows = available ONLY inside those windows (one window per day).
    availability = relationship("TeacherAvailability", cascade="all, delete-orphan", backref="teacher")
    preferred_free = relationship("TeacherPreferredFree", cascade="all, delete-orphan", backref="teacher")

    __table_args__ = (
        CheckConstraint("employment_type IN ('Full-Time','Part-Time')", name="ck_employment_type"),
    )


class TeacherAvailability(Base):
    __tablename__ = "teacher_availability"
    teacher_id = Column(Integer, ForeignKey("teachers.teacher_id", ondelete="CASCADE"), primary_key=True)
    day_id = Column(SmallInteger, ForeignKey("days.day_id"), primary_key=True)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)


class TeacherPreferredFree(Base):
    __tablename__ = "teacher_preferred_free_periods"
    teacher_id = Column(Integer, ForeignKey("teachers.teacher_id", ondelete="CASCADE"), primary_key=True)
    day_id = Column(SmallInteger, ForeignKey("days.day_id"), primary_key=True)
    period_id = Column(SmallInteger, ForeignKey("periods.period_id"), primary_key=True)


class SchoolClass(Base):
    __tablename__ = "classes"
    class_id = Column(Integer, primary_key=True, autoincrement=True)
    standard = Column(String(10), nullable=False)
    section = Column(String(5), nullable=False)
    # The class uses the first N teaching periods of each school day.
    periods_per_day = Column(SmallInteger, nullable=False, default=7)

    __table_args__ = (UniqueConstraint("standard", "section", name="uq_standard_section"),)


class ClassSubjectRequirement(Base):
    __tablename__ = "class_subject_requirements"
    requirement_id = Column(Integer, primary_key=True, autoincrement=True)
    class_id = Column(Integer, ForeignKey("classes.class_id", ondelete="CASCADE"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.subject_id"), nullable=False)
    teacher_id = Column(Integer, ForeignKey("teachers.teacher_id"), nullable=False)
    periods_per_week = Column(SmallInteger, nullable=False)
    preferred_room_id = Column(Integer, ForeignKey("classrooms.room_id"))
    # Optional override for how many periods of this subject a class may have in
    # one day. Blank = spread evenly (3/week over 5 days -> at most 1 a day).
    max_per_day = Column(SmallInteger)

    class_ = relationship("SchoolClass")
    subject = relationship("Subject")
    teacher = relationship("Teacher")
    preferred_room = relationship("Classroom")

    __table_args__ = (
        UniqueConstraint("class_id", "subject_id", "teacher_id", name="uq_class_subject_teacher"),
        CheckConstraint("periods_per_week > 0", name="ck_periods_positive"),
    )


class Routine(Base):
    __tablename__ = "routine"
    routine_id = Column(Integer, primary_key=True, autoincrement=True)
    class_id = Column(Integer, ForeignKey("classes.class_id"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.subject_id"), nullable=False)
    teacher_id = Column(Integer, ForeignKey("teachers.teacher_id"), nullable=False)
    room_id = Column(Integer, ForeignKey("classrooms.room_id"), nullable=True)
    day_id = Column(SmallInteger, ForeignKey("days.day_id"), nullable=False)
    period_id = Column(SmallInteger, ForeignKey("periods.period_id"), nullable=False)

    class_ = relationship("SchoolClass")
    subject = relationship("Subject")
    teacher = relationship("Teacher")
    room = relationship("Classroom")
    day = relationship("Day")
    period = relationship("Period")

    __table_args__ = (
        UniqueConstraint("teacher_id", "day_id", "period_id", name="uq_teacher_slot"),
        UniqueConstraint("class_id", "day_id", "period_id", name="uq_class_slot"),
        UniqueConstraint("room_id", "day_id", "period_id", name="uq_room_slot"),
    )


class Setting(Base):
    """Small key/value store. Used to remember whether school data has changed
    since the routine was last generated."""
    __tablename__ = "settings"
    key = Column(String(50), primary_key=True)
    value = Column(String(200))
