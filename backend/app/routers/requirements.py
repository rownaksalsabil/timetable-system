from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/requirements", tags=["requirements"])


def _validate(db: Session, payload: schemas.RequirementIn, exclude_id=None):
    if not db.get(models.SchoolClass, payload.class_id):
        raise HTTPException(422, "That class no longer exists.")
    if not db.get(models.Subject, payload.subject_id):
        raise HTTPException(422, "That subject no longer exists.")
    if not db.get(models.Teacher, payload.teacher_id):
        raise HTTPException(422, "That teacher no longer exists.")
    if payload.preferred_room_id and not db.get(models.Classroom, payload.preferred_room_id):
        raise HTTPException(422, "That room no longer exists.")
    q = db.query(models.ClassSubjectRequirement).filter_by(
        class_id=payload.class_id, subject_id=payload.subject_id, teacher_id=payload.teacher_id)
    if exclude_id:
        q = q.filter(models.ClassSubjectRequirement.requirement_id != exclude_id)
    if q.first():
        raise HTTPException(409, "This class already has this subject with this teacher. Edit that row instead.")


@router.get("/", response_model=List[schemas.RequirementOut])
def list_requirements(db: Session = Depends(get_db)):
    return db.query(models.ClassSubjectRequirement).all()


@router.post("/", response_model=schemas.RequirementOut, status_code=201)
def create_requirement(payload: schemas.RequirementIn, db: Session = Depends(get_db)):
    _validate(db, payload)
    req = models.ClassSubjectRequirement(**payload.model_dump())
    db.add(req)
    db.commit()
    db.refresh(req)
    return req


@router.put("/{requirement_id}", response_model=schemas.RequirementOut)
def update_requirement(requirement_id: int, payload: schemas.RequirementIn, db: Session = Depends(get_db)):
    req = db.get(models.ClassSubjectRequirement, requirement_id)
    if not req:
        raise HTTPException(404, "Requirement not found")
    _validate(db, payload, exclude_id=requirement_id)
    for field, value in payload.model_dump().items():
        setattr(req, field, value)
    db.commit()
    db.refresh(req)
    return req


@router.delete("/{requirement_id}", status_code=204)
def delete_requirement(requirement_id: int, db: Session = Depends(get_db)):
    req = db.get(models.ClassSubjectRequirement, requirement_id)
    if not req:
        raise HTTPException(404, "Requirement not found")
    db.delete(req)
    db.commit()
