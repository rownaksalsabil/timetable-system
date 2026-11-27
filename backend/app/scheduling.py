"""Shared scheduling rules, used by the solver, the pre-generation check and
the "who teaches what" overview, so all three always agree.

Rules in one place:
  * School days  = days marked is_school_day in Settings.
  * Teaching periods = non-break periods, in time order.
  * A class uses the first `periods_per_day` teaching periods of each day.
  * A teacher with NO availability rows is available every period of every
    school day. A teacher WITH rows is available only inside those windows
    (a day with no row = not available that day).
  * Spread rule: a class gets at most ceil(periods_per_week / school days) of
    one subject per day, unless a requirement sets max_per_day.
"""
import math
from collections import defaultdict
from datetime import time
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from . import models

DEFAULT_SCHOOL_START = time(8, 0)
DEFAULT_SCHOOL_END = time(14, 0)


def school_hours(db: Session) -> Tuple[time, time]:
    """Earliest start and latest end across all periods (used as 'all day')."""
    periods = db.query(models.Period).all()
    if not periods:
        return DEFAULT_SCHOOL_START, DEFAULT_SCHOOL_END
    return min(p.start_time for p in periods), max(p.end_time for p in periods)


class Context:
    def __init__(self, db: Session):
        self.db = db
        days = db.query(models.Day).order_by(models.Day.day_id).all()
        self.day_names: Dict[int, str] = {d.day_id: d.day_name for d in days}
        self.days: List[int] = [d.day_id for d in days if d.is_school_day]
        self.periods: List[models.Period] = sorted(
            (p for p in db.query(models.Period).all() if not p.is_break),
            key=lambda p: (p.start_time, p.period_id),
        )
        all_periods = db.query(models.Period).all()
        self.school_start: Optional[time] = min((p.start_time for p in all_periods), default=None)
        self.school_end: Optional[time] = max((p.end_time for p in all_periods), default=None)
        self.availability: Dict[int, Dict[int, Tuple[time, time]]] = defaultdict(dict)
        for a in db.query(models.TeacherAvailability).all():
            self.availability[a.teacher_id][a.day_id] = (a.start_time, a.end_time)

    def class_periods(self, cls: models.SchoolClass) -> List[models.Period]:
        n = cls.periods_per_day if cls.periods_per_day and cls.periods_per_day > 0 else len(self.periods)
        return self.periods[:n]

    def teacher_available(self, teacher_id: int, day_id: int, period: models.Period) -> bool:
        windows = self.availability.get(teacher_id)
        if not windows:
            return True
        window = windows.get(day_id)
        if window is None:
            return False
        return period.start_time >= window[0] and period.end_time <= window[1]

    def teacher_free_slots(self, teacher_id: int) -> int:
        return sum(1 for d in self.days for p in self.periods if self.teacher_available(teacher_id, d, p))

    def teacher_days(self, teacher_id: int) -> int:
        return sum(1 for d in self.days
                   if any(self.teacher_available(teacher_id, d, p) for p in self.periods))

    def candidate_slots(self, req: models.ClassSubjectRequirement, cls: models.SchoolClass):
        return [(d, p) for d in self.days for p in self.class_periods(cls)
                if self.teacher_available(req.teacher_id, d, p)]

    def meeting_days(self, reqs, classes) -> int:
        """Days on which the class and (any of) its teacher(s) for this subject can meet."""
        days = {d for r in reqs for d, _p in self.candidate_slots(r, classes[r.class_id])}
        return len(days)

    def spread_limit(self, total_per_week: int, explicit: Optional[int], n_days: Optional[int] = None) -> int:
        """Most periods of one subject a class may get in a day. Spread over the
        days the class and teacher can actually meet (a part-timer who comes
        2 days a week can't be spread over 5)."""
        if explicit and explicit > 0:
            return explicit
        n_days = n_days if n_days is not None else len(self.days)
        if n_days <= 0:
            return total_per_week
        return max(1, math.ceil(total_per_week / n_days))


    def hours_text(self, teacher_id: int) -> str:
        """e.g. 'All day' or 'Sun until 12:00, Tue until 12:00, Thu off'."""
        windows = self.availability.get(teacher_id)
        if not windows:
            return "All day"
        parts = []
        for d in self.days:
            name = self.day_names.get(d, str(d))[:3]
            w = windows.get(d)
            if w is None:
                parts.append(f"{name} off")
                continue
            late = self.school_start and w[0] > self.school_start
            early = self.school_end and w[1] < self.school_end
            if late and early:
                parts.append(f"{name} {w[0]:%H:%M}–{w[1]:%H:%M}")
            elif late:
                parts.append(f"{name} from {w[0]:%H:%M}")
            elif early:
                parts.append(f"{name} until {w[1]:%H:%M}")
        return ", ".join(parts) or "All day"


ScheduleContext = Context  # name used by the Excel import module


def class_label(cls: models.SchoolClass) -> str:
    return f"{cls.standard}-{cls.section}"


_PRE_PRIMARY = {"play": -4, "playgroup": -4, "play group": -4, "pg": -4, "nursery": -3, "nur": -3,
                "kg": -2, "kg1": -2, "kg-1": -2, "kg 1": -2, "kg2": -1, "kg-2": -1, "kg 2": -1}
_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8,
          "ix": 9, "x": 10, "xi": 11, "xii": 12}


def standard_rank(standard: str):
    """Sort key: Play < Nursery < KG < I/1 < II/2 ... < X/10, anything else last."""
    s = " ".join(str(standard or "").lower().replace("class", "").replace("std", "").split())
    if s in _PRE_PRIMARY:
        return (_PRE_PRIMARY[s], "")
    if s in _ROMAN:
        return (_ROMAN[s], "")
    if s.isdigit():
        return (int(s), "")
    return (100, s)


def class_sort_key(name: str):
    """Sort key for 'VI-A' style labels."""
    standard, _, section = str(name or "").rpartition("-")
    if not standard:
        standard, section = section, ""
    return (standard_rank(standard), section.lower())


def find_problems(db: Session, ctx: Optional[Context] = None) -> List[dict]:
    """Checks the data BEFORE solving and explains, in plain words, anything
    that makes a complete timetable impossible."""
    ctx = ctx or Context(db)
    problems: List[dict] = []

    def add(level, message):
        problems.append({"level": level, "message": message})

    if not ctx.days:
        add("error", "No school days are switched on. Turn them on in Settings.")
    if not ctx.periods:
        add("error", "There are no teaching periods. Add them in Settings.")
    if problems:
        return problems

    teachers = {t.teacher_id: t for t in db.query(models.Teacher).all()}
    classes = {c.class_id: c for c in db.query(models.SchoolClass).all()}
    subjects = {s.subject_id: s for s in db.query(models.Subject).all()}
    reqs = db.query(models.ClassSubjectRequirement).all()

    seen = {}
    for t in teachers.values():
        key = " ".join(t.name.split()).lower()
        if key in seen:
            add("warning", f"Two teachers are named '{t.name}'. Excel imports match by name, "
                           f"so rename one of them.")
        seen[key] = t

    active_reqs = []
    for r in reqs:
        t = teachers.get(r.teacher_id)
        if t is None or r.class_id not in classes or r.subject_id not in subjects:
            add("warning", f"Requirement #{r.requirement_id} points to a deleted teacher, class or subject "
                           f"and will be skipped.")
            continue
        if not t.is_active:
            add("warning", f"{t.name} is marked inactive, so {class_label(classes[r.class_id])} "
                           f"{subjects[r.subject_id].subject_name} will not be scheduled.")
            continue
        active_reqs.append(r)

    # Classes: total periods must fit into the class's week.
    class_total = defaultdict(int)
    for r in active_reqs:
        class_total[r.class_id] += r.periods_per_week
    for cid, total in class_total.items():
        cls = classes[cid]
        capacity = len(ctx.days) * len(ctx.class_periods(cls))
        if total > capacity:
            add("error", f"{class_label(cls)} needs {total} periods a week but only has {capacity} "
                         f"({len(ctx.days)} days × {len(ctx.class_periods(cls))} periods).")

    # Teachers: total vs weekly cap, free slots and daily cap.
    teacher_total = defaultdict(int)
    for r in active_reqs:
        teacher_total[r.teacher_id] += r.periods_per_week
    for tid, total in teacher_total.items():
        t = teachers[tid]
        if t.max_classes_per_week and total > t.max_classes_per_week:
            add("error", f"{t.name} is assigned {total} periods a week but the limit is "
                         f"{t.max_classes_per_week}.")
        free = ctx.teacher_free_slots(tid)
        if total > free:
            add("error", f"{t.name} is assigned {total} periods a week but is only available for {free}.")
        if t.max_classes_per_day:
            cap = t.max_classes_per_day * ctx.teacher_days(tid)
            if total > cap:
                add("error", f"{t.name} is assigned {total} periods a week but the daily limit of "
                             f"{t.max_classes_per_day} allows only {cap}.")

    # Each requirement must have enough slots where class and teacher overlap.
    group_total = defaultdict(int)
    group_explicit = {}
    group_reqs = defaultdict(list)
    for r in active_reqs:
        cls = classes[r.class_id]
        slots = len(ctx.candidate_slots(r, cls))
        if slots < r.periods_per_week:
            add("error", f"{class_label(cls)} {subjects[r.subject_id].subject_name} needs "
                         f"{r.periods_per_week} periods with {teachers[r.teacher_id].name}, but they only "
                         f"overlap in {slots} of the class's periods.")
        key = (r.class_id, r.subject_id)
        group_total[key] += r.periods_per_week
        group_reqs[key].append(r)
        if r.max_per_day:
            group_explicit[key] = max(group_explicit.get(key, 0), r.max_per_day)

    for (cid, sid), total in group_total.items():
        n_days = ctx.meeting_days(group_reqs[(cid, sid)], classes)
        limit = ctx.spread_limit(total, group_explicit.get((cid, sid)), n_days)
        if n_days and limit * n_days < total:
            add("error", f"{class_label(classes[cid])} {subjects[sid].subject_name} needs {total} periods "
                         f"but 'max per day' is {limit} and the class can only have it on {n_days} day(s), "
                         f"which allows {limit * n_days}.")

    return problems
