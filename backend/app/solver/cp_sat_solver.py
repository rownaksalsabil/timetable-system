"""
Timetable generation engine using Google OR-Tools CP-SAT.

Model
-----
For every (class, subject, teacher) requirement that needs N periods/week,
we create one boolean variable per candidate (day, period) slot:

    x[requirement_id, day_id, period_id] = 1  if that class is taught that
                                               subject by that teacher in
                                               that slot.

Candidate slots are only: school days (Settings) x the class's own first
`periods_per_day` teaching periods x times the teacher is available.

Hard constraints:
    1. Each requirement gets `periods_per_week` slots (relaxed with a shortfall
       penalty, so over-constrained data still produces the best partial routine).
    2. A class can only be in one place at a time.
    3. A teacher can only teach one class at a time.
    4. A room (when specified) can only host one class at a time.
    5. A teacher is never scheduled outside their declared availability.
    6. A teacher never exceeds max_classes_per_day / max_classes_per_week.
    7. Break periods are never used for teaching.
    8. Spread: a class gets at most ceil(periods / days the class and teacher
       can meet) of one subject a day (or the requirement's own max_per_day).

Soft objective:
    Minimise shortfall (heavily), then avoid teachers' preferred free periods.
"""

from collections import defaultdict

from ortools.sat.python import cp_model
from sqlalchemy.orm import Session

from .. import models
from ..scheduling import Context, class_label


class TimetableSolver:
    def __init__(self, db: Session, time_limit_seconds: int = 60):
        self.db = db
        self.time_limit_seconds = time_limit_seconds

    def _load_data(self):
        self.ctx = Context(self.db)
        self.teachers = {t.teacher_id: t for t in self.db.query(models.Teacher).all()}
        self.classes = {c.class_id: c for c in self.db.query(models.SchoolClass).all()}
        self.subjects = {s.subject_id: s for s in self.db.query(models.Subject).all()}

        self.requirements = []
        self.skipped = []  # requirement ids not scheduled at all, with reason
        for r in self.db.query(models.ClassSubjectRequirement).all():
            teacher = self.teachers.get(r.teacher_id)
            if teacher is None or r.class_id not in self.classes or r.subject_id not in self.subjects:
                self.skipped.append({"requirement_id": r.requirement_id,
                                     "reason": "points to a deleted teacher, class or subject"})
            elif not teacher.is_active:
                self.skipped.append({"requirement_id": r.requirement_id,
                                     "reason": f"{teacher.name} is marked inactive"})
            else:
                self.requirements.append(r)
        self.req_by_id = {r.requirement_id: r for r in self.requirements}

        pref_free = self.db.query(models.TeacherPreferredFree).all()
        self.preferred_free = {(p.teacher_id, p.day_id, p.period_id) for p in pref_free}

    def solve(self):
        self._load_data()
        if not self.requirements:
            return {"status": "NO_DATA", "message": "No active class-subject-teacher requirements defined yet.",
                    "assignments": [], "unsatisfied": [], "shortfalls": [], "skipped": self.skipped}
        if not self.ctx.days or not self.ctx.periods:
            return {"status": "NO_DATA", "message": "Set the school days and teaching periods in Settings first.",
                    "assignments": [], "unsatisfied": [], "shortfalls": [], "skipped": self.skipped}

        model = cp_model.CpModel()
        x = {}  # (req_id, day_id, period_id) -> BoolVar
        vars_by_req = defaultdict(list)

        for req in self.requirements:
            cls = self.classes[req.class_id]
            for d, p in self.ctx.candidate_slots(req, cls):
                var = model.NewBoolVar(f"x_r{req.requirement_id}_d{d}_p{p.period_id}")
                x[(req.requirement_id, d, p.period_id)] = var
                vars_by_req[req.requirement_id].append(var)

        # --- 1. periods_per_week per requirement (with shortfall slack) ---
        shortfall = {}
        for req in self.requirements:
            short = model.NewIntVar(0, req.periods_per_week, f"short_{req.requirement_id}")
            shortfall[req.requirement_id] = short
            model.Add(sum(vars_by_req[req.requirement_id]) + short == req.periods_per_week)

        by_class_slot = defaultdict(list)
        by_teacher_slot = defaultdict(list)
        by_room_slot = defaultdict(list)
        by_teacher_day = defaultdict(list)
        by_teacher_week = defaultdict(list)
        by_class_subject_day = defaultdict(list)
        for (rid, d, p), var in x.items():
            req = self.req_by_id[rid]
            by_class_slot[(req.class_id, d, p)].append(var)
            by_teacher_slot[(req.teacher_id, d, p)].append(var)
            if req.preferred_room_id:
                by_room_slot[(req.preferred_room_id, d, p)].append(var)
            by_teacher_day[(req.teacher_id, d)].append(var)
            by_teacher_week[req.teacher_id].append(var)
            by_class_subject_day[(req.class_id, req.subject_id, d)].append(var)

        # --- 2/3/4. no double-booking of class, teacher, room ---
        for groups in (by_class_slot, by_teacher_slot, by_room_slot):
            for group in groups.values():
                if len(group) > 1:
                    model.Add(sum(group) <= 1)

        # --- 6. teacher daily / weekly caps ---
        for (tid, _d), group in by_teacher_day.items():
            cap = self.teachers[tid].max_classes_per_day
            if cap:
                model.Add(sum(group) <= cap)
        for tid, group in by_teacher_week.items():
            cap = self.teachers[tid].max_classes_per_week
            if cap:
                model.Add(sum(group) <= cap)

        # --- 8. spread each subject across the week ---
        group_total = defaultdict(int)
        group_explicit = {}
        group_reqs = defaultdict(list)
        for req in self.requirements:
            key = (req.class_id, req.subject_id)
            group_total[key] += req.periods_per_week
            group_reqs[key].append(req)
            if req.max_per_day:
                group_explicit[key] = max(group_explicit.get(key, 0), req.max_per_day)
        group_limit = {
            key: self.ctx.spread_limit(total, group_explicit.get(key),
                                       self.ctx.meeting_days(group_reqs[key], self.classes))
            for key, total in group_total.items()
        }
        for (cid, sid, _d), group in by_class_subject_day.items():
            limit = group_limit[(cid, sid)]
            if len(group) > limit:
                model.Add(sum(group) <= limit)

        # --- Objective ---
        penalty_terms = [v * 1000 for v in shortfall.values()]
        for (rid, d, p), var in x.items():
            if (self.req_by_id[rid].teacher_id, d, p) in self.preferred_free:
                penalty_terms.append(var)
        model.Minimize(sum(penalty_terms))

        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = self.time_limit_seconds
        solver.parameters.num_workers = 8
        status = solver.Solve(model)

        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return {"status": "INFEASIBLE",
                    "message": "The solver could not find any timetable in the time allowed. "
                               "Check the problems listed on the Generate page.",
                    "assignments": [], "unsatisfied": [r.requirement_id for r in self.requirements],
                    "shortfalls": [], "skipped": self.skipped}

        assignments = []
        for (rid, d, p), var in x.items():
            if solver.Value(var) == 1:
                req = self.req_by_id[rid]
                assignments.append({
                    "class_id": req.class_id,
                    "subject_id": req.subject_id,
                    "teacher_id": req.teacher_id,
                    "room_id": req.preferred_room_id,
                    "day_id": d,
                    "period_id": p,
                })

        shortfalls = []
        for rid, var in shortfall.items():
            missing = solver.Value(var)
            if missing > 0:
                req = self.req_by_id[rid]
                class_name = class_label(self.classes[req.class_id])
                subject_name = self.subjects[req.subject_id].subject_name
                teacher_name = self.teachers[req.teacher_id].name
                shortfalls.append({
                    "requirement_id": rid,
                    "description": f"{class_name} · {subject_name} · {teacher_name}",
                    "class_name": class_name,
                    "subject_name": subject_name,
                    "teacher_name": teacher_name,
                    "required": req.periods_per_week,
                    "scheduled": req.periods_per_week - missing,
                })
        unsatisfied = [s["requirement_id"] for s in shortfalls]

        message = "Timetable generated successfully." if not unsatisfied else (
            f"Timetable generated, but {len(unsatisfied)} requirement(s) got fewer periods than needed "
            f"(listed below).")
        if self.skipped:
            message += f" {len(self.skipped)} requirement(s) were skipped (inactive or deleted teacher)."
        return {
            "status": "OK" if not unsatisfied else "PARTIAL",
            "message": message,
            "assignments": assignments,
            "unsatisfied": unsatisfied,
            "shortfalls": shortfalls,
            "skipped": self.skipped,
        }
