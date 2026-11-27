# School Timetable Management System

Enter (or import from Excel) your teachers, classes, subjects and who teaches
what, click **Generate**, and get a clash-free weekly routine, with views per
class, per teacher, per room and for the whole school, exportable to PDF and Excel.

```
backend/    FastAPI + SQLAlchemy + Google OR-Tools (CP-SAT solver)
frontend/   React + Vite + Tailwind admin panel
google-forms-setup.gs   optional: builds Google Forms that feed the Excel import
```

## Running it

You need **Python 3.11 or 3.12** and **Node.js 20.19+** installed once.

**Terminal 1, the backend:**

```bash
cd backend
python -m venv venv
venv\Scripts\activate            # Windows
# source venv/bin/activate       # Mac / Linux
pip install -r requirements.txt  # only the first time
uvicorn app.main:app --reload --port 8000
```

**Terminal 2, the admin panel:**

```bash
cd frontend
npm install                      # only the first time
npm run dev
```

Open **http://localhost:5173**.

Next time, skip the `pip install`, the `npm install` and creating `venv`: just
activate `venv`, then run `uvicorn` and `npm run dev`.

### The database

Nothing to create by hand. On start the backend creates `backend/timetable.db`
(SQLite), builds the tables, and fills in the days and a default bell schedule.
Always start `uvicorn` from inside `backend/`. To start from scratch, stop the
backend and delete `timetable.db`.

A database made by the older version is **upgraded automatically** on the next
start (new columns are added; school days start as Sunday–Thursday).

`schema_reference.sql` is documentation only; nothing runs it.

For Postgres instead of SQLite, create an empty database and set
`DATABASE_URL=postgresql://user:password@host:5432/timetable` before starting.

## Using it: tabs in order

| Tab | What you do |
|---|---|
| **Settings** | Tick the school days (default Sun–Thu) and set the period/break times. |
| **Subjects** | Every subject once. |
| **Classes** | One row per section (VI-A, VI-B…) with its periods per day (e.g. Play 4, VI 7). A class uses the first N periods of the day. |
| **Rooms** | Optional: only rooms that must not be double-booked, e.g. ICT Lab. |
| **Teachers** | Name, full/part-time, max periods per week/day, and hours **for each day**. A full-timer who leaves at 12:00 on Sunday and Tuesday: tick every day and set "until 12:00" on those two. Untick "Active" for someone on leave. |
| **Who teaches what** | One line per class + subject + teacher + periods per week. Filter by class, teacher or subject; the Teacher loads / Class loads views show who is over-loaded. |
| **Generate** | Shows a data check first (anything that can't fit, in plain words), then builds the whole week. |
| **Views** | Routine per class, teacher, room, or the whole school; export PDF or Excel. |

**When something changes** (new term, a teacher leaves or joins, a class
changes teacher): edit it in Teachers or Who teaches what, then press
**Generate** again. A red banner reminds you whenever the published routine is
out of date.

**Deleting** a teacher, subject, class or room that is still in use asks first
and tells you what else will be removed. For a teacher who leaves, unticking
**Active** is usually better than deleting.

## Excel import

On **Import Excel**, download a template for each sheet. Each one has an
*Example* tab and a *How to fill* tab. Import in this order: Subjects → Classes →
Teachers → Who teaches what. Importing is safe to repeat: rows that already
exist are **updated**, not duplicated, and one bad row is reported without
stopping the rest.

- **Subjects:** `subject_name, subject_code`
- **Classes:** `standard, section, periods_per_day`
- **Teachers:** `name, designation, employment_type, max_classes_per_day,
  max_classes_per_week, active`, then `{day}_start` / `{day}_end` for sunday…saturday.
  - Full-Time: a blank day = there all day. Fill only days they arrive late or
    leave early (e.g. `sunday_end = 12:00`). Write `off` for a day they don't come.
  - Part-Time: fill start **and** end for each day they work; blank = not there.
- **Who teaches what:** `standard, section, subject_name, teacher_name,
  periods_per_week, max_per_day, room_name`.
  - `section` may be `A`, a list like `A,B` (one row per section is created), or `all`.
  - Tick **Replace all** when importing a whole new term: the file becomes the
    complete list. It's all-or-nothing, so a file with errors changes nothing.
- **Download current data** gives you today's data in the same format, so a
  term change is: download → edit in Excel → import.

### Google Forms (optional)

`google-forms-setup.gs` builds two Google Forms (teacher information, and who
teaches what) whose response sheets keep an **Import Ready** tab in exactly the
import format. Paste it into a new project at script.google.com, run
`setupForms`, and check **View → Logs** for the links. To import, download the
Import Ready tab as .xlsx and upload it.

## What's enforced

| Rule | How |
|---|---|
| Teacher, class or room never in two places at once | Solver hard rule + database unique constraint |
| Only the school days ticked in Settings; never in a break | Solver hard rule |
| Each class only uses its own periods per day | Solver hard rule |
| Teacher only inside their hours for that day | Solver hard rule |
| Teacher max periods per day / week | Solver hard rule |
| Subject spread across the week (3 a week → at most 1 a day) | Solver hard rule; set *max per day* (e.g. 2 for double lab periods) to override |
| Exact periods per week | Solver target; if the data can't fit, the best possible routine is still made and the shortfall is listed |
| Teacher's preferred free period | Best-effort |

The **Generate** page checks the data before solving and explains anything
that can't fit, for example "Teacher C is assigned 12 periods a week but is only
available for 8", or "VI-A needs 40 periods a week but only has 35".

## Files of interest

- `backend/app/scheduling.py`: the shared rules (school days, class periods, teacher hours, spread) and the data check
- `backend/app/solver/cp_sat_solver.py`: the scheduling engine
- `backend/app/routers/import_excel.py`: Excel import, templates and export of current data
- `backend/app/routers/overview.py`: "who teaches what" and teacher/class loads
- `backend/app/changes.py`: tracks when the routine is out of date
- `frontend/src/components/`: one file per tab
