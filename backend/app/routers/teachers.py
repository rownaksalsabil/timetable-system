from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ._common import in_use

router = APIRouter(prefix="/api/teachers", tags=["teachers"])


def _check_unique_name(db: Session, name: str, exclude_id: Optional[int] = None):
    q = db.query(models.Teacher).filter(func.lower(models.Teacher.name) == name.lower())
    if exclude_id:
        q = q.filter(models.Teacher.teacher_id != exclude_id)
    if q.first():
        raise HTTPException(409, f"A teacher named '{name}' already exists. Names must be unique so "
                                 f"Excel imports can match them.")


def _set_availability(db: Session, teacher: models.Teacher, rows):
    # Remove old windows first and flush, so a new window for the same day
    # doesn't collide with the old one in the same save.
    teacher.availability.clear()
    db.flush()
    for a in rows:
        teacher.availability.append(models.TeacherAvailability(
            day_id=a.day_id, start_time=a.start_time, end_time=a.end_time))


@router.get("/", response_model=List[schemas.TeacherOut])
def list_teachers(db: Session = Depends(get_db)):
    return db.query(models.Teacher).order_by(models.Teacher.name).all()


@router.get("/{teacher_id}", response_model=schemas.TeacherOut)
def get_teacher(teacher_id: int, db: Session = Depends(get_db)):
    teacher = db.get(models.Teacher, teacher_id)
    if not teacher:
        raise HTTPException(404, "Teacher not found")
    return teacher


@router.post("/", response_model=schemas.TeacherOut, status_code=201)
def create_teacher(payload: schemas.TeacherIn, db: Session = Depends(get_db)):
    _check_unique_name(db, payload.name)
    teacher = models.Teacher(
        name=payload.name,
        designation=payload.designation,
        employment_type=payload.employment_type,
        max_classes_per_day=payload.max_classes_per_day or None,
        max_classes_per_week=payload.max_classes_per_week or None,
        is_active=payload.is_active,
    )
    db.add(teacher)
    db.flush()
    _set_availability(db, teacher, payload.availability)
    db.commit()
    db.refresh(teacher)
    return teacher


@router.put("/{teacher_id}", response_model=schemas.TeacherOut)
def update_teacher(teacher_id: int, payload: schemas.TeacherIn, db: Session = Depends(get_db)):
    teacher = db.get(models.Teacher, teacher_id)
    if not teacher:
        raise HTTPException(404, "Teacher not found")
    _check_unique_name(db, payload.name, exclude_id=teacher_id)
    teacher.name = payload.name
    teacher.designation = payload.designation
    teacher.employment_type = payload.employment_type
    teacher.max_classes_per_day = payload.max_classes_per_day or None
    teacher.max_classes_per_week = payload.max_classes_per_week or None
    teacher.is_active = payload.is_active
    _set_availability(db, teacher, payload.availability)
    db.commit()
    db.refresh(teacher)
    return teacher


@router.delete("/{teacher_id}", status_code=204)
def delete_teacher(teacher_id: int, force: bool = False, db: Session = Depends(get_db)):
    teacher = db.get(models.Teacher, teacher_id)
    if not teacher:
        raise HTTPException(404, "Teacher not found")
    reqs = db.query(models.ClassSubjectRequirement).filter_by(teacher_id=teacher_id).all()
    if reqs and not force:
        in_use(f"{teacher.name} still teaches {len(reqs)} class-subject(s). Deleting will also remove "
               f"those assignments. Tip: to keep the history, edit the teacher and untick 'Active' instead.",
               len(reqs))
    for r in reqs:
        db.delete(r)
    db.query(models.Routine).filter_by(teacher_id=teacher_id).delete()
    db.delete(teacher)
    db.commit()
