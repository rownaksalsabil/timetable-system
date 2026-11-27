from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ._common import in_use

router = APIRouter(prefix="/api/subjects", tags=["subjects"])


def _check_unique(db: Session, payload: schemas.SubjectIn, exclude_id=None):
    q = db.query(models.Subject).filter(func.lower(models.Subject.subject_name) == payload.subject_name.lower())
    if exclude_id:
        q = q.filter(models.Subject.subject_id != exclude_id)
    if q.first():
        raise HTTPException(409, f"Subject '{payload.subject_name}' already exists.")
    if payload.subject_code:
        q = db.query(models.Subject).filter(func.lower(models.Subject.subject_code) == payload.subject_code.lower())
        if exclude_id:
            q = q.filter(models.Subject.subject_id != exclude_id)
        if q.first():
            raise HTTPException(409, f"Subject code '{payload.subject_code}' is already used.")


@router.get("/", response_model=List[schemas.SubjectOut])
def list_subjects(db: Session = Depends(get_db)):
    return db.query(models.Subject).order_by(models.Subject.subject_name).all()


@router.post("/", response_model=schemas.SubjectOut, status_code=201)
def create_subject(payload: schemas.SubjectIn, db: Session = Depends(get_db)):
    _check_unique(db, payload)
    subject = models.Subject(**payload.model_dump())
    db.add(subject)
    db.commit()
    db.refresh(subject)
    return subject


@router.put("/{subject_id}", response_model=schemas.SubjectOut)
def update_subject(subject_id: int, payload: schemas.SubjectIn, db: Session = Depends(get_db)):
    subject = db.get(models.Subject, subject_id)
    if not subject:
        raise HTTPException(404, "Subject not found")
    _check_unique(db, payload, exclude_id=subject_id)
    subject.subject_name = payload.subject_name
    subject.subject_code = payload.subject_code
    db.commit()
    db.refresh(subject)
    return subject


@router.delete("/{subject_id}", status_code=204)
def delete_subject(subject_id: int, force: bool = False, db: Session = Depends(get_db)):
    subject = db.get(models.Subject, subject_id)
    if not subject:
        raise HTTPException(404, "Subject not found")
    reqs = db.query(models.ClassSubjectRequirement).filter_by(subject_id=subject_id).all()
    if reqs and not force:
        in_use(f"{subject.subject_name} is taught in {len(reqs)} class(es). Deleting will also remove "
               f"those assignments.", len(reqs))
    for r in reqs:
        db.delete(r)
    db.query(models.Routine).filter_by(subject_id=subject_id).delete()
    db.delete(subject)
    db.commit()
