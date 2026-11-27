"""Remembers whether the school data changed after the routine was generated,
so the admin panel can say "the routine is out of date — regenerate".

Every save of teachers, classes, subjects, rooms, requirements, days or
periods bumps `data_version`. Generating copies it into `generated_version`.
"""
from datetime import datetime

from sqlalchemy import event
from sqlalchemy.orm import Session

from . import models

_IGNORED = (models.Routine, models.Setting)


def get_setting(db: Session, key: str, default=None):
    row = db.get(models.Setting, key)
    return row.value if row else default


def set_setting(db: Session, key: str, value) -> None:
    row = db.get(models.Setting, key)
    if row:
        row.value = str(value)
    else:
        db.add(models.Setting(key=key, value=str(value)))


def mark_changed(db: Session) -> None:
    set_setting(db, "data_version", int(get_setting(db, "data_version", "0")) + 1)


def mark_generated(db: Session) -> None:
    set_setting(db, "generated_version", get_setting(db, "data_version", "0"))
    set_setting(db, "generated_at", datetime.now().isoformat(timespec="minutes"))


def status(db: Session) -> dict:
    generated = get_setting(db, "generated_version")
    has_routine = db.query(models.Routine).first() is not None
    return {
        "has_routine": has_routine,
        "generated_at": get_setting(db, "generated_at"),
        "stale": has_routine and generated != get_setting(db, "data_version", "0"),
    }


@event.listens_for(Session, "before_flush")
def _track_changes(session, _flush_context, _instances):
    if session.info.get("_marking"):
        return
    touched = list(session.new) + list(session.dirty) + list(session.deleted)
    if any(not isinstance(obj, _IGNORED) for obj in touched):
        session.info["_marking"] = True
        try:
            mark_changed(session)
        finally:
            session.info["_marking"] = False
