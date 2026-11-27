"""'Who teaches what' — one call that returns every assignment with names,
plus each teacher's and each class's weekly load, for the overview page."""
from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..scheduling import Context, class_label, standard_rank

router = APIRouter(prefix="/api/overview", tags=["overview"])


@router.get("/")
def overview(db: Session = Depends(get_db)):
    ctx = Context(db)
    teachers = {t.teacher_id: t for t in db.query(models.Teacher).all()}
    classes = {c.class_id: c for c in db.query(models.SchoolClass).all()}
    subjects = {s.subject_id: s for s in db.query(models.Subject).all()}
    rooms = {r.room_id: r for r in db.query(models.Classroom).all()}

    rows = []
    teacher_load = defaultdict(int)
    class_load = defaultdict(int)
    for r in db.query(models.ClassSubjectRequirement).all():
        t, c, s = teachers.get(r.teacher_id), classes.get(r.class_id), subjects.get(r.subject_id)
        if not (t and c and s):
            continue
        rows.append({
            "requirement_id": r.requirement_id,
            "class_id": c.class_id, "class_name": class_label(c),
            "subject_id": s.subject_id, "subject_name": s.subject_name,
            "teacher_id": t.teacher_id, "teacher_name": t.name, "teacher_active": t.is_active,
            "periods_per_week": r.periods_per_week,
            "max_per_day": r.max_per_day,
            "room_name": rooms[r.preferred_room_id].room_name if r.preferred_room_id in rooms else None,
        })
        if t.is_active:
            teacher_load[t.teacher_id] += r.periods_per_week
            class_load[c.class_id] += r.periods_per_week

    teacher_rows = []
    for t in sorted(teachers.values(), key=lambda t: t.name.lower()):
        assigned = teacher_load[t.teacher_id]
        free = ctx.teacher_free_slots(t.teacher_id)
        cap = t.max_classes_per_week
        teacher_rows.append({
            "teacher_id": t.teacher_id, "name": t.name, "employment_type": t.employment_type,
            "is_active": t.is_active,
            "assigned": assigned,
            "max_classes_per_week": cap,
            "available_slots": free,
            "hours": ctx.hours_text(t.teacher_id),
            "overloaded": t.is_active and (assigned > free or bool(cap and assigned > cap)),
        })

    class_rows = []
    for c in sorted(classes.values(), key=lambda c: (standard_rank(c.standard), c.section.lower())):
        capacity = len(ctx.days) * len(ctx.class_periods(c))
        class_rows.append({
            "class_id": c.class_id, "class_name": class_label(c),
            "periods_per_day": len(ctx.class_periods(c)),
            "assigned": class_load[c.class_id],
            "capacity": capacity,
            "overloaded": class_load[c.class_id] > capacity,
        })

    return {"assignments": rows, "teachers": teacher_rows, "classes": class_rows,
            "school_days": len(ctx.days)}
