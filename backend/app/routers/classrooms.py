from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ._common import in_use

router = APIRouter(prefix="/api/classrooms", tags=["classrooms"])


def _check_unique(db: Session, payload: schemas.ClassroomIn, exclude_id=None):
    q = db.query(models.Classroom).filter(func.lower(models.Classroom.room_name) == payload.room_name.lower())
    if exclude_id:
        q = q.filter(models.Classroom.room_id != exclude_id)
    if q.first():
        raise HTTPException(409, f"Room '{payload.room_name}' already exists.")


@router.get("/", response_model=List[schemas.ClassroomOut])
def list_classrooms(db: Session = Depends(get_db)):
    return db.query(models.Classroom).order_by(models.Classroom.room_name).all()


@router.post("/", response_model=schemas.ClassroomOut, status_code=201)
def create_classroom(payload: schemas.ClassroomIn, db: Session = Depends(get_db)):
    _check_unique(db, payload)
    room = models.Classroom(**payload.model_dump())
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


@router.put("/{room_id}", response_model=schemas.ClassroomOut)
def update_classroom(room_id: int, payload: schemas.ClassroomIn, db: Session = Depends(get_db)):
    room = db.get(models.Classroom, room_id)
    if not room:
        raise HTTPException(404, "Classroom not found")
    _check_unique(db, payload, exclude_id=room_id)
    room.room_name = payload.room_name
    room.room_type = payload.room_type
    room.capacity = payload.capacity
    db.commit()
    db.refresh(room)
    return room


@router.delete("/{room_id}", status_code=204)
def delete_classroom(room_id: int, force: bool = False, db: Session = Depends(get_db)):
    room = db.get(models.Classroom, room_id)
    if not room:
        raise HTTPException(404, "Classroom not found")
    reqs = db.query(models.ClassSubjectRequirement).filter_by(preferred_room_id=room_id).all()
    if reqs and not force:
        in_use(f"{room.room_name} is the set room for {len(reqs)} class-subject(s). Deleting will clear "
               f"the room from them (they'll be scheduled with no fixed room).", len(reqs))
    for r in reqs:
        r.preferred_room_id = None
    db.query(models.Routine).filter_by(room_id=room_id).update({"room_id": None})
    db.delete(room)
    db.commit()
