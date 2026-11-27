from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import models, schemas
from ..changes import mark_generated
from ..database import get_db
from ..scheduling import find_problems
from ..solver.cp_sat_solver import TimetableSolver

router = APIRouter(prefix="/api/generate", tags=["generate"])


@router.get("/check", response_model=List[schemas.ProblemOut])
def check_data(db: Session = Depends(get_db)):
    """Lists data problems that would stop a complete timetable, before solving."""
    return find_problems(db)


@router.post("/", response_model=schemas.GenerateResponse)
def generate_routine(db: Session = Depends(get_db)):
    problems = find_problems(db)
    solver = TimetableSolver(db)
    result = solver.solve()

    if result["status"] in ("NO_DATA", "INFEASIBLE"):
        return schemas.GenerateResponse(
            status=result["status"],
            message=result["message"],
            unsatisfied_requirements=result["unsatisfied"],
            skipped=result.get("skipped", []),
            problems=problems,
        )

    # Wipe the previous timetable and replace it with the freshly solved one.
    db.query(models.Routine).delete()
    db.flush()
    for a in result["assignments"]:
        db.add(models.Routine(**a))
    mark_generated(db)
    db.commit()

    return schemas.GenerateResponse(
        status=result["status"],
        message=result["message"],
        entries_created=len(result["assignments"]),
        unsatisfied_requirements=result["unsatisfied"],
        shortfalls=result["shortfalls"],
        skipped=result.get("skipped", []),
        problems=problems,
    )
