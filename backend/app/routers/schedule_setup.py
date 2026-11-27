from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..changes import status as routine_status
from ..database import get_db

router = APIRouter(prefix="/api", tags=["schedule-setup"])


@router.get("/days", response_model=List[schemas.DayOut])
def list_days(db: Session = Depends(get_db)):
    return db.query(models.Day).order_by(models.Day.day_id).all()


@router.put("/days/{day_id}", response_model=schemas.DayOut)
def update_day(day_id: int, payload: schemas.DayUpdate, db: Session = Depends(get_db)):
    day = db.get(models.Day, day_id)
    if not day:
        raise HTTPException(404, "Day not found")
    day.is_school_day = payload.is_school_day
    db.commit()
    db.refresh(day)
    return day


@router.get("/periods", response_model=List[schemas.PeriodOut])
def list_periods(db: Session = Depends(get_db)):
    return db.query(models.Period).order_by(models.Period.start_time, models.Period.period_id).all()


@router.post("/periods", response_model=schemas.PeriodOut, status_code=201)
def upsert_period(payload: schemas.PeriodIn, db: Session = Depends(get_db)):
    for other in db.query(models.Period).filter(models.Period.period_id != payload.period_id).all():
        if payload.start_time < other.end_time and other.start_time < payload.end_time:
            raise HTTPException(409, f"This overlaps with {other.period_label or other.period_id} "
                                     f"({other.start_time:%H:%M}–{other.end_time:%H:%M}).")
    period = db.get(models.Period, payload.period_id)
    if period:
        period.period_label = payload.period_label
        period.start_time = payload.start_time
        period.end_time = payload.end_time
        period.is_break = payload.is_break
    else:
        period = models.Period(**payload.model_dump())
        db.add(period)
    db.commit()
    db.refresh(period)
    return period


@router.delete("/periods/{period_id}", status_code=204)
def delete_period(period_id: int, db: Session = Depends(get_db)):
    period = db.get(models.Period, period_id)
    if not period:
        raise HTTPException(404, "Period not found")
    # Remove anything pointing at this period first (old routine slots,
    # preferred-free entries) so the delete can't fail half way.
    db.query(models.Routine).filter_by(period_id=period_id).delete()
    db.query(models.TeacherPreferredFree).filter_by(period_id=period_id).delete()
    db.delete(period)
    db.commit()


@router.get("/status", response_model=schemas.StatusOut)
def get_status(db: Session = Depends(get_db)):
    return routine_status(db)
