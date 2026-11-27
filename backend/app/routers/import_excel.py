"""
Bulk Excel import / export.

* Every import is an UPSERT: rows that match an existing record (same
  teacher name, subject name, class+section, or class+subject+teacher)
  update it instead of creating a duplicate, so the same file can be
  re-imported safely after fixing it.
* Each row is saved on its own: one bad row is reported and skipped, the
  rest still go in.
* Requirements can be imported in "replace" mode for a new term: the file
  becomes the complete list (all-or-nothing).
* /api/import/export/{entity} downloads the current data in exactly the
  import format, so a term change is: export -> edit -> import.
"""
import io
import math
import re
from collections import defaultdict
from datetime import datetime, time
from difflib import get_close_matches
from typing import Dict, List, Optional

import pandas as pd
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models, changes
from ..database import get_db
from ..scheduling import ScheduleContext, class_label, standard_rank

router = APIRouter(prefix="/api/import", tags=["excel-import"])

DAY_ORDER = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]
DAY_ID = {name: i for i, name in enumerate(DAY_ORDER, start=1)}
DAY_COLUMNS = [f"{d}_{part}" for d in DAY_ORDER for part in ("start", "end")]

TEMPLATES: Dict[str, list] = {
    "teachers": ["name", "designation", "employment_type",
                 "max_classes_per_day", "max_classes_per_week", "active"] + DAY_COLUMNS,
    "classes": ["standard", "section", "periods_per_day"],
    "subjects": ["subject_name", "subject_code"],
    "requirements": ["standard", "section", "subject_name", "teacher_name",
                     "periods_per_week", "max_per_day", "room_name"],
}

EXAMPLES: Dict[str, list] = {
    "teachers": [
        ["Teacher A", "Senior Teacher", "Full-Time", 6, 20, "yes",
         "", "12:00", "", "", "", "12:00", "", "", "", "", "", "", "", ""],
        ["Teacher B", "", "Full-Time", "", 17, "yes"] + [""] * 14,
        ["Teacher C", "", "Part-Time", "", "", "yes",
         "08:00", "11:00", "", "", "10:00", "13:00", "off", "", "", "", "", "", "", ""],
    ],
    "classes": [["Play", "A", 4], ["KG", "A", 5], ["VI", "A", 7], ["VI", "B", 7]],
    "subjects": [["Physics", "PHY"], ["Biology", "BIO"], ["ICT", ""]],
    "requirements": [
        ["VI", "A", "Physics", "Teacher A", 2, "", ""],
        ["VI", "A,B", "Biology", "Teacher A", 2, "", ""],
        ["VIII", "all", "Biology", "Teacher A", 2, "", ""],
        ["IX", "A", "ICT", "Teacher A", 3, "", "ICT Lab"],
        ["IX", "A", "Physics", "Teacher B", 4, 2, ""],
    ],
}

NOTES: Dict[str, List[str]] = {
    "teachers": [
        "One row per teacher. Re-importing a name that already exists updates that teacher.",
        "employment_type: Full-Time or Part-Time.",
        "max_classes_per_day / max_classes_per_week: optional limits (e.g. 20).",
        "active: yes/no. 'no' keeps the teacher on record but leaves them out of the next routine.",
        "Day columns (e.g. sunday_start, sunday_end), times like 08:00 or 1:30 PM:",
        "  Full-Time: leave a day blank = there all day. Fill only days they arrive late or leave early.",
        "    Only one of start/end filled? The other defaults to the school day's start/end.",
        "    Write 'off' in either column for a day they don't come.",
        "  Part-Time: fill start AND end for every day they work. Blank day = not available.",
    ],
    "classes": [
        "One row per class section. standard: Play, Nursery, KG, I ... X (or 1 ... 10).",
        "section: A, B ... (use A if the class has only one section).",
        "periods_per_day: how many teaching periods this class has each day (it gets the first N).",
    ],
    "subjects": ["One row per subject. subject_code is optional but must be unique."],
    "requirements": [
        "One row = one teacher teaching one subject to a class, N periods per week.",
        "Import subjects, classes and teachers first; names must match (not case-sensitive).",
        "section: A, a list like A,B, or 'all'. Blank is fine only if the standard has one section.",
        "max_per_day: optional. Blank spreads the subject across the week automatically",
        "  (3/week over 5 days -> at most 1 a day). Use 2 for double lab periods.",
        "room_name: optional; only for rooms that can't be double-booked (labs).",
        "Tick 'Replace all' when importing a whole new term: the file becomes the complete list.",
    ],
}

ALIASES = {
    "subject": "subject_name", "teacher": "teacher_name", "room": "room_name",
    "periods": "periods_per_week", "class_name": "class", "type": "employment_type",
    "teacher_name_": "teacher_name", "is_active": "active",
}

OFF_WORDS = {"off", "no", "-", "x", "absent", "n/a", "na", "not available", "none"}


# ---------------------------------------------------------------- reading
def _read_sheet(data: bytes, filename: str) -> pd.DataFrame:
    """Prefers a sheet named 'Import Ready' (template + Google Forms setup),
    otherwise the first sheet. CSV files are also accepted."""
    try:
        if filename.lower().endswith(".csv"):
            df = pd.read_csv(io.BytesIO(data), dtype=object)
        else:
            xls = pd.ExcelFile(io.BytesIO(data))
            sheet = "Import Ready" if "Import Ready" in xls.sheet_names else xls.sheet_names[0]
            df = pd.read_excel(xls, sheet_name=sheet, dtype=object)
    except Exception as e:
        raise HTTPException(400, f"Couldn't read that file as Excel/CSV: {e}")
    cols = []
    for c in df.columns:
        key = re.sub(r"[\s\-]+", "_", str(c).strip().lower())
        cols.append(ALIASES.get(key, key))
    df.columns = cols
    return df.dropna(how="all")


def _blank(v) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    if v is pd.NaT:
        return True
    return isinstance(v, str) and v.strip() == ""


def _text(v) -> Optional[str]:
    if _blank(v):
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return " ".join(str(v).split()) or None


def _int(v, field: str, minimum: int = 0) -> Optional[int]:
    if _blank(v):
        return None
    try:
        f = float(str(v).strip())
    except ValueError:
        raise ValueError(f"{field} must be a number, got '{v}'")
    if not f.is_integer() or f < minimum:
        raise ValueError(f"{field} must be a whole number of at least {minimum}, got '{v}'")
    return int(f)


def _yes_no(v, default=True) -> bool:
    t = (_text(v) or "").lower()
    if not t:
        return default
    if t in ("yes", "y", "true", "1", "active"):
        return True
    if t in ("no", "n", "false", "0", "inactive"):
        return False
    raise ValueError(f"active must be yes or no, got '{v}'")


_TIME_FORMATS = ["%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p", "%I:%M:%S %p", "%I %p", "%I%p", "%H.%M"]


def _time(v, field: str) -> Optional[time]:
    if _blank(v):
        return None
    if isinstance(v, time):
        return v.replace(second=0, microsecond=0)
    if isinstance(v, datetime):  # includes pandas Timestamp
        return v.time().replace(second=0, microsecond=0)
    if isinstance(v, (int, float)) and 0 <= v < 1:  # Excel stores times as a fraction of a day
        minutes = int(round(v * 24 * 60))
        return time(minutes // 60, minutes % 60)
    s = str(v).strip().upper()
    for fmt in _TIME_FORMATS:
        try:
            return datetime.strptime(s, fmt).time()
        except ValueError:
            continue
    raise ValueError(f"{field}: can't read '{v}' as a time (use 08:30 or 1:30 PM)")


def _is_off(v) -> bool:
    return isinstance(v, str) and v.strip().lower() in OFF_WORDS


def _employment(v) -> str:
    t = re.sub(r"[^a-z]", "", (_text(v) or "").lower())
    if t in ("fulltime", "full", "ft", "permanent"):
        return "Full-Time"
    if t in ("parttime", "part", "pt"):
        return "Part-Time"
    raise ValueError(f"employment_type must be Full-Time or Part-Time, got '{v}'")


def _norm(s: str) -> str:
    return " ".join(str(s).lower().split())


def _suggest(name: str, options) -> str:
    match = get_close_matches(_norm(name), list(options), n=1, cutoff=0.75)
    return f" Did you mean '{options[match[0]]}'?" if match else ""


def _result(created, updated, errors, warnings, rolled_back=False):
    return {"created": created, "updated": updated, "errors": errors,
            "warnings": warnings, "rolled_back": rolled_back}


def _row_error(i, e) -> str:
    if isinstance(e, IntegrityError):
        return f"Row {i + 2}: clashes with an existing record (duplicate name or code)."
    return f"Row {i + 2}: {e}"


# ---------------------------------------------------------------- templates / export
def _workbook(entity: str, rows: Optional[list] = None) -> io.BytesIO:
    headers = TEMPLATES[entity]
    wb = Workbook()
    ws = wb.active
    ws.title = "Import Ready"
    ws.append(headers)
    for r in rows or []:
        ws.append(r)
    for c in ws[1]:
        c.font = Font(bold=True)
    for idx, h in enumerate(headers, start=1):
        ws.column_dimensions[ws.cell(row=1, column=idx).column_letter].width = max(12, len(h) + 2)
    ws.freeze_panes = "A2"

    if rows is None:
        ex = wb.create_sheet("Example")
        ex.append(headers)
        for r in EXAMPLES[entity]:
            ex.append(r)
        for c in ex[1]:
            c.font = Font(bold=True)
    notes = wb.create_sheet("How to fill")
    for line in NOTES[entity]:
        notes.append([line])
    notes.column_dimensions["A"].width = 110

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def _xlsx_response(buf: io.BytesIO, filename: str) -> StreamingResponse:
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/template/{entity}")
def download_template(entity: str):
    if entity not in TEMPLATES:
        raise HTTPException(404, f"No template for '{entity}'. Choose from {list(TEMPLATES)}")
    return _xlsx_response(_workbook(entity), f"{entity}_template.xlsx")


def _fmt(t: time) -> str:
    return t.strftime("%H:%M")


@router.get("/export/{entity}")
def export_current(entity: str, db: Session = Depends(get_db)):
    """Current data in the import format: edit it and import it back."""
    if entity not in TEMPLATES:
        raise HTTPException(404, f"Choose from {list(TEMPLATES)}")
    rows = []
    if entity == "subjects":
        for s in db.query(models.Subject).order_by(models.Subject.subject_name):
            rows.append([s.subject_name, s.subject_code or ""])
    elif entity == "classes":
        for c in sorted(db.query(models.SchoolClass).all(), key=lambda c: (standard_rank(c.standard), c.section)):
            rows.append([c.standard, c.section, c.periods_per_day])
    elif entity == "teachers":
        ctx = ScheduleContext(db)
        for t in db.query(models.Teacher).order_by(models.Teacher.name):
            windows = {a.day_id: (a.start_time, a.end_time) for a in t.availability}
            day_cells = []
            for d in DAY_ORDER:
                w = windows.get(DAY_ID[d])
                if not windows:
                    day_cells += ["", ""]
                elif t.employment_type == "Full-Time":
                    if w is None:
                        day_cells += ["off", ""]
                    else:
                        full_start = ctx.school_start and w[0] <= ctx.school_start
                        full_end = ctx.school_end and w[1] >= ctx.school_end
                        day_cells += ["" if full_start else _fmt(w[0]), "" if full_end else _fmt(w[1])]
                else:
                    day_cells += [_fmt(w[0]), _fmt(w[1])] if w else ["", ""]
            rows.append([t.name, t.designation or "", t.employment_type,
                         t.max_classes_per_day or "", t.max_classes_per_week or "",
                         "yes" if t.is_active else "no"] + day_cells)
    else:
        reqs = db.query(models.ClassSubjectRequirement).all()
        reqs.sort(key=lambda r: (standard_rank(r.class_.standard), r.class_.section,
                                 r.subject.subject_name.lower()))
        for r in reqs:
            rows.append([r.class_.standard, r.class_.section, r.subject.subject_name, r.teacher.name,
                         r.periods_per_week, r.max_per_day or "",
                         r.preferred_room.room_name if r.preferred_room else ""])
    return _xlsx_response(_workbook(entity, rows), f"{entity}_current.xlsx")


# ---------------------------------------------------------------- subjects
@router.post("/subjects")
async def import_subjects(file: UploadFile = File(...), db: Session = Depends(get_db)):
    df = _read_sheet(await file.read(), file.filename or "")
    if "subject_name" not in df.columns:
        raise HTTPException(400, "Missing column 'subject_name'. Download the template to see the columns.")
    existing = {_norm(s.subject_name): s for s in db.query(models.Subject).all()}
    created = updated = 0
    errors, warnings, seen = [], [], set()
    for i, row in df.iterrows():
        try:
            name = _text(row.get("subject_name"))
            if not name:
                raise ValueError("subject_name is empty")
            key = _norm(name)
            if key in seen:
                warnings.append(f"Row {i + 2}: '{name}' appears more than once; the last row wins.")
            seen.add(key)
            subject = existing.get(key)
            with db.begin_nested():
                is_new = subject is None
                if is_new:
                    subject = models.Subject(subject_name=name)
                    db.add(subject)
                if "subject_code" in df.columns:
                    subject.subject_code = _text(row.get("subject_code"))
            existing[key] = subject
            created, updated = (created + 1, updated) if is_new else (created, updated + 1)
        except Exception as e:
            errors.append(_row_error(i, e))
    db.commit()
    return _result(created, updated, errors, warnings)


# ---------------------------------------------------------------- classes
@router.post("/classes")
async def import_classes(file: UploadFile = File(...), db: Session = Depends(get_db)):
    df = _read_sheet(await file.read(), file.filename or "")
    for col in ("standard", "section"):
        if col not in df.columns:
            raise HTTPException(400, f"Missing column '{col}'. Download the template to see the columns.")
    existing = {(_norm(c.standard), _norm(c.section)): c for c in db.query(models.SchoolClass).all()}
    created = updated = 0
    errors, warnings = [], []
    for i, row in df.iterrows():
        try:
            standard, section = _text(row.get("standard")), _text(row.get("section"))
            if not standard:
                raise ValueError("standard is empty")
            if not section:
                raise ValueError("section is empty (use A if the class has only one section)")
            ppd = _int(row.get("periods_per_day"), "periods_per_day", minimum=1)
            key = (_norm(standard), _norm(section))
            cls = existing.get(key)
            with db.begin_nested():
                is_new = cls is None
                if is_new:
                    cls = models.SchoolClass(standard=standard, section=section, periods_per_day=ppd or 7)
                    db.add(cls)
                elif ppd:
                    cls.periods_per_day = ppd
            existing[key] = cls
            created, updated = (created + 1, updated) if is_new else (created, updated + 1)
        except Exception as e:
            errors.append(_row_error(i, e))
    db.commit()
    return _result(created, updated, errors, warnings)


# ---------------------------------------------------------------- teachers
def _teacher_windows(row, emp: str, columns, day_start: time, day_end: time):
    """List of (day_id, start, end). Empty list = available all the time."""
    get = (lambda c: row.get(c) if c in columns else None)
    any_filled = any(not _blank(get(c)) for c in DAY_COLUMNS)
    if emp == "Full-Time" and not any_filled:
        return []
    windows = []
    for d in DAY_ORDER:
        s_raw, e_raw = get(f"{d}_start"), get(f"{d}_end")
        if _is_off(s_raw) or _is_off(e_raw):
            continue
        start, end = _time(s_raw, f"{d}_start"), _time(e_raw, f"{d}_end")
        if start is None and end is None:
            if emp == "Full-Time":
                windows.append((DAY_ID[d], day_start, day_end))
            continue
        if emp == "Part-Time" and (start is None or end is None):
            raise ValueError(f"{d.capitalize()}: fill in both start and end time (or leave both blank)")
        start, end = start or day_start, end or day_end
        if end <= start:
            raise ValueError(f"{d.capitalize()}: end time {_fmt(end)} is not after start time {_fmt(start)}")
        windows.append((DAY_ID[d], start, end))
    if emp == "Part-Time" and not windows:
        raise ValueError("Part-Time teacher has no working days filled in")
    return windows


@router.post("/teachers")
async def import_teachers(file: UploadFile = File(...), db: Session = Depends(get_db)):
    df = _read_sheet(await file.read(), file.filename or "")
    for col in ("name", "employment_type"):
        if col not in df.columns:
            raise HTTPException(400, f"Missing column '{col}'. Download the template to see the columns.")
    ctx = ScheduleContext(db)
    day_start = ctx.school_start or time(0, 0)
    day_end = ctx.school_end or time(23, 59)
    cols = set(df.columns)

    existing = {_norm(t.name): t for t in db.query(models.Teacher).all()}
    created = updated = 0
    errors, warnings, seen = [], [], set()
    for i, row in df.iterrows():
        try:
            name = _text(row.get("name"))
            if not name:
                raise ValueError("name is empty")
            emp = _employment(row.get("employment_type"))
            windows = _teacher_windows(row, emp, cols, day_start, day_end)
            per_day = _int(row.get("max_classes_per_day"), "max_classes_per_day")
            per_week = _int(row.get("max_classes_per_week"), "max_classes_per_week")
            active = _yes_no(row.get("active")) if "active" in cols else None

            key = _norm(name)
            if key in seen:
                warnings.append(f"Row {i + 2}: '{name}' appears more than once; the last row wins.")
            seen.add(key)
            teacher = existing.get(key)
            with db.begin_nested():
                is_new = teacher is None
                if is_new:
                    teacher = models.Teacher(name=name, employment_type=emp, is_active=True)
                    db.add(teacher)
                teacher.employment_type = emp
                if "designation" in cols:
                    teacher.designation = _text(row.get("designation"))
                if "max_classes_per_day" in cols:
                    teacher.max_classes_per_day = per_day
                if "max_classes_per_week" in cols:
                    teacher.max_classes_per_week = per_week
                if active is not None:
                    teacher.is_active = active
                teacher.availability.clear()
                db.flush()
                for day_id, start, end in windows:
                    teacher.availability.append(
                        models.TeacherAvailability(day_id=day_id, start_time=start, end_time=end))
            existing[key] = teacher
            created, updated = (created + 1, updated) if is_new else (created, updated + 1)
        except Exception as e:
            errors.append(_row_error(i, e))
    db.commit()
    return _result(created, updated, errors, warnings)


# ---------------------------------------------------------------- requirements
def _resolve_classes(row, columns, classes_by_std) -> List[models.SchoolClass]:
    standard = _text(row.get("standard")) if "standard" in columns else None
    section_raw = _text(row.get("section")) if "section" in columns else None
    if not standard and "class" in columns:  # e.g. a single 'class' column with "VI-A"
        label = _text(row.get("class")) or ""
        standard, _, sec = label.rpartition("-")
        if not standard:
            standard, sec = sec, ""
        section_raw = section_raw or (sec or None)
    if not standard:
        raise ValueError("standard is empty")
    options = classes_by_std.get(_norm(standard), [])
    if not options:
        raise ValueError(f"no class '{standard}' found. Import classes first.")
    if not section_raw:
        if len(options) == 1:
            return options
        secs = ", ".join(sorted(c.section for c in options))
        raise ValueError(f"'{standard}' has several sections ({secs}). Put the section, a list like A,B, or 'all'.")
    if _norm(section_raw) in ("all", "*"):
        return options
    by_sec = {_norm(c.section): c for c in options}
    picked = []
    for sec in re.split(r"[,/;&]+|\s+and\s+", section_raw):
        sec = sec.strip()
        if not sec:
            continue
        if _norm(sec) not in by_sec:
            have = ", ".join(sorted(c.section for c in options))
            raise ValueError(f"no section '{sec}' in '{standard}' (it has {have})")
        picked.append(by_sec[_norm(sec)])
    return picked


@router.post("/requirements")
async def import_requirements(file: UploadFile = File(...), replace: bool = False, db: Session = Depends(get_db)):
    df = _read_sheet(await file.read(), file.filename or "")
    cols = set(df.columns)
    needed = ["subject_name", "teacher_name", "periods_per_week"]
    if "standard" not in cols and "class" not in cols:
        needed.insert(0, "standard")
    for col in needed:
        if col not in cols:
            raise HTTPException(400, f"Missing column '{col}'. Download the template to see the columns.")

    classes_by_std = defaultdict(list)
    for c in db.query(models.SchoolClass).all():
        classes_by_std[_norm(c.standard)].append(c)
    subjects = {_norm(s.subject_name): s for s in db.query(models.Subject).all()}
    subject_names = {k: s.subject_name for k, s in subjects.items()}
    teachers = {_norm(t.name): t for t in db.query(models.Teacher).all()}
    teacher_names = {k: t.name for k, t in teachers.items()}
    rooms = {_norm(r.room_name): r for r in db.query(models.Classroom).all()}

    if replace:
        db.query(models.ClassSubjectRequirement).delete(synchronize_session=False)
        changes.mark_changed(db)
        db.flush()
        existing = {}
    else:
        existing = {(r.class_id, r.subject_id, r.teacher_id): r
                    for r in db.query(models.ClassSubjectRequirement).all()}

    created = updated = 0
    errors, warnings = [], []
    touched = set()
    for i, row in df.iterrows():
        try:
            target_classes = _resolve_classes(row, cols, classes_by_std)
            subj_name = _text(row.get("subject_name"))
            teacher_name = _text(row.get("teacher_name"))
            if not subj_name:
                raise ValueError("subject_name is empty")
            if not teacher_name:
                raise ValueError("teacher_name is empty")
            subject = subjects.get(_norm(subj_name))
            if not subject:
                raise ValueError(f"subject '{subj_name}' not found. Import subjects first."
                                 + _suggest(subj_name, subject_names))
            teacher = teachers.get(_norm(teacher_name))
            if not teacher:
                raise ValueError(f"teacher '{teacher_name}' not found. Import teachers first."
                                 + _suggest(teacher_name, teacher_names))
            ppw = _int(row.get("periods_per_week"), "periods_per_week", minimum=1)
            if ppw is None:
                raise ValueError("periods_per_week is empty")
            max_per_day = _int(row.get("max_per_day"), "max_per_day", minimum=1) if "max_per_day" in cols else None
            room = None
            room_name = _text(row.get("room_name")) if "room_name" in cols else None
            if room_name:
                room = rooms.get(_norm(room_name))
                if not room:
                    raise ValueError(f"room '{room_name}' not found. Add it in Rooms first.")

            with db.begin_nested():
                row_created = row_updated = 0
                for cls in target_classes:
                    key = (cls.class_id, subject.subject_id, teacher.teacher_id)
                    req = existing.get(key)
                    if req is None:
                        req = models.ClassSubjectRequirement(
                            class_id=cls.class_id, subject_id=subject.subject_id, teacher_id=teacher.teacher_id,
                            periods_per_week=ppw)
                        db.add(req)
                        existing[key] = req
                        row_created += 1
                    else:
                        row_updated += 1
                    req.periods_per_week = ppw
                    if "max_per_day" in cols:
                        req.max_per_day = max_per_day
                    if "room_name" in cols:
                        req.preferred_room_id = room.room_id if room else None
                    touched.add((cls.class_id, subject.subject_id))
            created += row_created
            updated += row_updated
        except Exception as e:
            # anything added for this row was rolled back with the savepoint
            existing = {k: v for k, v in existing.items() if v in db}
            errors.append(_row_error(i, e))

    if replace and errors:
        db.rollback()
        return _result(0, 0, errors,
                       ["'Replace all' only applies a file with no errors, so nothing was changed. "
                        "Fix the rows above and import again."], rolled_back=True)

    # Flag class-subjects that now have more than one teacher: usually a
    # teacher change where the old assignment should be removed.
    db.flush()
    groups = defaultdict(list)
    for r in db.query(models.ClassSubjectRequirement).all():
        if (r.class_id, r.subject_id) in touched:
            groups[(r.class_id, r.subject_id)].append(r)
    for (cid, sid), group in groups.items():
        if len(group) > 1:
            names = ", ".join(sorted(r.teacher.name for r in group))
            warnings.append(f"{class_label(group[0].class_)} {group[0].subject.subject_name} is now split between "
                            f"{names}. If the teacher changed, delete the old one in 'Who teaches what'.")
    db.commit()
    return _result(created, updated, errors, warnings)
