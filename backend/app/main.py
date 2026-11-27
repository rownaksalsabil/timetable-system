from datetime import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from .database import Base, engine, SessionLocal
from . import models
from . import changes  # noqa: F401  (registers the "routine is out of date" tracker)
from .routers import (
    teachers, subjects, classrooms, classes, requirements,
    schedule_setup, import_excel, generate, routine, overview,
)

app = FastAPI(title="School Timetable Management System")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten this to your frontend's origin in production
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(teachers.router)
app.include_router(subjects.router)
app.include_router(classrooms.router)
app.include_router(classes.router)
app.include_router(requirements.router)
app.include_router(schedule_setup.router)
app.include_router(import_excel.router)
app.include_router(generate.router)
app.include_router(routine.router)
app.include_router(overview.router)


@app.exception_handler(IntegrityError)
def integrity_error_handler(_request: Request, _exc: IntegrityError):
    """Duplicate names etc. come back as a readable message, not a crash."""
    return JSONResponse(status_code=409, content={
        "detail": "That clashes with an existing record (for example a duplicate name or code, "
                  "or the same class + subject + teacher twice)."})


DAY_NAMES = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
DEFAULT_SCHOOL_DAYS = {1, 2, 3, 4, 5}  # Sunday..Thursday; change in Settings

DEFAULT_PERIODS = [
    # (period_id, label, start, end, is_break)
    (1, "Period 1", time(8, 0), time(8, 40), False),
    (2, "Period 2", time(8, 40), time(9, 20), False),
    (3, "Period 3", time(9, 20), time(10, 0), False),
    (4, "Break", time(10, 0), time(10, 20), True),
    (5, "Period 4", time(10, 20), time(11, 0), False),
    (6, "Period 5", time(11, 0), time(11, 40), False),
    (7, "Period 6", time(11, 40), time(12, 20), False),
    (8, "Period 7", time(12, 20), time(13, 0), False),
]

# Columns added after the first release. create_all() never alters existing
# tables, so add them here for databases created by the older version.
NEW_COLUMNS = [
    ("days", "is_school_day", "BOOLEAN NOT NULL DEFAULT TRUE"),
    ("class_subject_requirements", "max_per_day", "SMALLINT"),
]


def upgrade_existing_database():
    inspector = inspect(engine)
    added = set()
    with engine.begin() as conn:
        for table, column, ddl in NEW_COLUMNS:
            if not inspector.has_table(table):
                continue
            existing = {c["name"] for c in inspector.get_columns(table)}
            if column not in existing:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
                added.add((table, column))
        if ("days", "is_school_day") in added:
            # Older versions had no school-day setting: start from Sunday–Thursday.
            conn.execute(text("UPDATE days SET is_school_day = (day_id BETWEEN 1 AND 5)"))


def seed_reference_data():
    """Days are a fixed calendar concept; periods get a sensible default that
    the admin can edit later from the Settings screen."""
    db = SessionLocal()
    try:
        if db.query(models.Day).count() == 0:
            for i, name in enumerate(DAY_NAMES, start=1):
                db.add(models.Day(day_id=i, day_name=name, is_school_day=i in DEFAULT_SCHOOL_DAYS))
        if db.query(models.Period).count() == 0:
            for pid, label, start, end, is_break in DEFAULT_PERIODS:
                db.add(models.Period(period_id=pid, period_label=label,
                                     start_time=start, end_time=end, is_break=is_break))
        db.commit()
    finally:
        db.close()


@app.on_event("startup")
def on_startup():
    upgrade_existing_database()
    Base.metadata.create_all(bind=engine)
    seed_reference_data()


@app.get("/api/health")
def health():
    return {"status": "ok"}
