from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ._common import in_use

router = APIRouter(prefix="/api/classes", tags=["classes"])


def _check_unique(db: Session, payload: schemas.SchoolClassIn, exclude_id=None):
    q = db.query(models.SchoolClass).filter(
        func.lower(models.SchoolClass.standard) == payload.standard.lower(),
        func.lower(models.SchoolClass.section) == payload.section.lower(),
    )
    if exclude_id:
        q = q.filter(models.SchoolClass.class_id != exclude_id)
    if q.first():
        raise HTTPException(409, f"Class {payload.standard}-{payload.section} already exists.")


@router.get("/", response_model=List[schemas.SchoolClassOut])
def list_classes(db: Session = Depends(get_db)):
    return db.query(models.SchoolClass).all()


@router.post("/", response_model=schemas.SchoolClassOut, status_code=201)
def create_class(payload: schemas.SchoolClassIn, db: Session = Depends(get_db)):
    _check_unique(db, payload)
    cls = models.SchoolClass(**payload.model_dump())
    db.add(cls)
    db.commit()
    db.refresh(cls)
    return cls


@router.put("/{class_id}", response_model=schemas.SchoolClassOut)
def update_class(class_id: int, payload: schemas.SchoolClassIn, db: Session = Depends(get_db)):
    cls = db.get(models.SchoolClass, class_id)
    if not cls:
        raise HTTPException(404, "Class not found")
    _check_unique(db, payload, exclude_id=class_id)
    cls.standard = payload.standard
    cls.section = payload.section
    cls.periods_per_day = payload.periods_per_day
    db.commit()
    db.refresh(cls)
    return cls


@router.delete("/{class_id}", status_code=204)
def delete_class(class_id: int, force: bool = False, db: Session = Depends(get_db)):
    cls = db.get(models.SchoolClass, class_id)
    if not cls:
        raise HTTPException(404, "Class not found")
    reqs = db.query(models.ClassSubjectRequirement).filter_by(class_id=class_id).all()
    if reqs and not force:
        in_use(f"{cls.standard}-{cls.section} has {len(reqs)} subject assignment(s). Deleting will also "
               f"remove them.", len(reqs))
    for r in reqs:
        db.delete(r)
    db.query(models.Routine).filter_by(class_id=class_id).delete()
    db.delete(cls)
    db.commit()
