from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..exports.pdf_export import build_routine_pdf
from ..exports.excel_export import build_routine_excel

router = APIRouter(prefix="/api/routine", tags=["routine"])


def _enrich(entries):
    out = []
    for r in entries:
        out.append({
            "routine_id": r.routine_id,
            "day_id": r.day_id,
            "day_name": r.day.day_name if r.day else None,
            "period_id": r.period_id,
            "period_label": r.period.period_label if r.period else None,
            "start_time": r.period.start_time.strftime("%H:%M") if r.period else None,
            "end_time": r.period.end_time.strftime("%H:%M") if r.period else None,
            "class_id": r.class_id,
            "class_name": f"{r.class_.standard}-{r.class_.section}" if r.class_ else None,
            "subject_id": r.subject_id,
            "subject_name": r.subject.subject_name if r.subject else None,
            "teacher_id": r.teacher_id,
            "teacher_name": r.teacher.name if r.teacher else None,
            "room_id": r.room_id,
            "room_name": r.room.room_name if r.room else None,
        })
    return out


@router.get("/teacher/{teacher_id}")
def teacher_routine(teacher_id: int, db: Session = Depends(get_db)):
    teacher = db.get(models.Teacher, teacher_id)
    if not teacher:
        raise HTTPException(404, "Teacher not found")
    entries = db.query(models.Routine).filter_by(teacher_id=teacher_id).all()
    return {"teacher": teacher.name, "entries": _enrich(entries)}


@router.get("/class/{class_id}")
def class_routine(class_id: int, db: Session = Depends(get_db)):
    cls = db.get(models.SchoolClass, class_id)
    if not cls:
        raise HTTPException(404, "Class not found")
    entries = db.query(models.Routine).filter_by(class_id=class_id).all()
    return {"class_name": f"{cls.standard}-{cls.section}", "entries": _enrich(entries)}


@router.get("/room/{room_id}")
def room_routine(room_id: int, db: Session = Depends(get_db)):
    room = db.get(models.Classroom, room_id)
    if not room:
        raise HTTPException(404, "Room not found")
    entries = db.query(models.Routine).filter_by(room_id=room_id).all()
    return {"room_name": room.room_name, "entries": _enrich(entries)}


@router.get("/all")
def all_routine(db: Session = Depends(get_db)):
    entries = db.query(models.Routine).all()
    return {"entries": _enrich(entries)}


@router.get("/export")
def export_routine(
    scope: str = Query(..., pattern="^(teacher|class|room|all)$"),
    fmt: str = Query(..., pattern="^(pdf|xlsx)$"),
    id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    query = db.query(models.Routine)
    title = "Full School Routine"

    if scope == "teacher":
        teacher = db.get(models.Teacher, id) if id else None
        if not teacher:
            raise HTTPException(404, "Teacher not found")
        query = query.filter_by(teacher_id=id)
        title = f"Routine — {teacher.name}"
    elif scope == "class":
        cls = db.get(models.SchoolClass, id) if id else None
        if not cls:
            raise HTTPException(404, "Class not found")
        query = query.filter_by(class_id=id)
        title = f"Routine — {cls.standard}-{cls.section}"
    elif scope == "room":
        room = db.get(models.Classroom, id) if id else None
        if not room:
            raise HTTPException(404, "Room not found")
        query = query.filter_by(room_id=id)
        title = f"Routine — {room.room_name}"

    entries = _enrich(query.order_by(models.Routine.day_id, models.Routine.period_id).all())
    days = [d.day_name for d in db.query(models.Day).order_by(models.Day.day_id).all() if d.is_school_day]
    periods = db.query(models.Period).filter_by(is_break=False).order_by(
        models.Period.start_time, models.Period.period_id).all()

    if fmt == "pdf":
        buf = build_routine_pdf(title, entries, days, periods, scope)
        media = "application/pdf"
        filename = f"{scope}_routine.pdf"
    else:
        buf = build_routine_excel(title, entries, days, periods, scope)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = f"{scope}_routine.xlsx"

    return StreamingResponse(buf, media_type=media,
                              headers={"Content-Disposition": f"attachment; filename={filename}"})
