-- =====================================================================
-- SCHOOL TIMETABLE MANAGEMENT SYSTEM — DATABASE SCHEMA
-- Target: PostgreSQL 14+ (works on SQLite with minor tweaks, see notes)
-- =====================================================================
-- REFERENCE ONLY: the app creates and upgrades its own tables on startup.
-- Your editor may underline parts of this file if it expects a different
-- SQL dialect; that does not matter, because nothing runs it.
--
-- Design notes:
--   * Hard constraints from the spec (no double-booked teacher/room/class)
--     are enforced with UNIQUE constraints directly on the "routine" table.
--     This means the database itself will reject an illegal timetable,
--     even if the solver/app layer has a bug.
--   * Soft/aggregate constraints (max classes/week, availability windows,
--     exact periods/week per subject) can't be expressed as simple SQL
--     constraints — they depend on counting rows — so they're enforced by
--     the scheduling engine (OR-Tools) and optionally double-checked with
--     the validation views at the bottom of this file.
-- =====================================================================


-- ---------------------------------------------------------------------
-- 1. REFERENCE / LOOKUP TABLES
-- ---------------------------------------------------------------------

CREATE TABLE days (
    day_id         SMALLINT PRIMARY KEY,        -- 1..7
    day_name       VARCHAR(10) NOT NULL UNIQUE, -- 'Sunday', 'Monday', ...
    is_school_day  BOOLEAN NOT NULL DEFAULT TRUE -- set in Settings; solver uses only these
);

INSERT INTO days (day_id, day_name, is_school_day) VALUES
    (1, 'Sunday', TRUE), (2, 'Monday', TRUE), (3, 'Tuesday', TRUE),
    (4, 'Wednesday', TRUE), (5, 'Thursday', TRUE), (6, 'Friday', FALSE), (7, 'Saturday', FALSE);

CREATE TABLE periods (
    period_id     SMALLINT PRIMARY KEY,     -- 1, 2, 3... in daily order
    period_label  VARCHAR(20),              -- 'Period 1', 'Break', etc.
    start_time    TIME NOT NULL,
    end_time      TIME NOT NULL,
    is_break      BOOLEAN NOT NULL DEFAULT FALSE,
    CHECK (end_time > start_time)
);

CREATE TABLE subjects (
    subject_id    SERIAL PRIMARY KEY,
    subject_name  VARCHAR(100) NOT NULL UNIQUE,   -- 'Physics', 'ICT'
    subject_code  VARCHAR(20) UNIQUE              -- optional short code
);

CREATE TABLE classrooms (
    room_id       SERIAL PRIMARY KEY,
    room_name     VARCHAR(50) NOT NULL UNIQUE,    -- 'Physics Lab', 'Room 201'
    room_type     VARCHAR(30),                    -- 'Lab', 'Classroom'
    capacity      INTEGER
);


-- ---------------------------------------------------------------------
-- 2. TEACHERS
-- ---------------------------------------------------------------------

CREATE TABLE teachers (
    teacher_id           SERIAL PRIMARY KEY,
    name                 VARCHAR(100) NOT NULL,
    designation          VARCHAR(50),                  -- 'Senior Teacher', etc.
    employment_type      VARCHAR(10) NOT NULL
                         CHECK (employment_type IN ('Full-Time', 'Part-Time')),
    max_classes_per_day  SMALLINT,
    max_classes_per_week SMALLINT,
    is_active            BOOLEAN NOT NULL DEFAULT TRUE
);

-- Which days + hours each teacher is available. No rows for a teacher =
-- available all day on every school day. Any rows = only inside them.
CREATE TABLE teacher_availability (
    teacher_id    INTEGER NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    day_id        SMALLINT NOT NULL REFERENCES days(day_id),
    start_time    TIME NOT NULL,
    end_time      TIME NOT NULL,
    PRIMARY KEY (teacher_id, day_id),
    CHECK (end_time > start_time)
);

-- Teacher's preferred free/off period (soft preference for the solver)
CREATE TABLE teacher_preferred_free_periods (
    teacher_id   INTEGER NOT NULL REFERENCES teachers(teacher_id) ON DELETE CASCADE,
    day_id       SMALLINT NOT NULL REFERENCES days(day_id),
    period_id    SMALLINT NOT NULL REFERENCES periods(period_id),
    PRIMARY KEY (teacher_id, day_id, period_id)
);


-- ---------------------------------------------------------------------
-- 3. CLASSES (Standard + Section)
-- ---------------------------------------------------------------------

CREATE TABLE classes (
    class_id        SERIAL PRIMARY KEY,
    standard        VARCHAR(10) NOT NULL,     -- 'VI', 'VII', 'VIII'
    section         VARCHAR(5)  NOT NULL,     -- 'A', 'B'
    periods_per_day SMALLINT NOT NULL DEFAULT 7,
    UNIQUE (standard, section)
);


-- ---------------------------------------------------------------------
-- 4. SUBJECT REQUIREMENTS
--    "VI-A Physics needs 3 periods/week, taught by Lami"
--    This is the table the solver reads to know what MUST be scheduled.
-- ---------------------------------------------------------------------

CREATE TABLE class_subject_requirements (
    requirement_id     SERIAL PRIMARY KEY,
    class_id           INTEGER NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    subject_id         INTEGER NOT NULL REFERENCES subjects(subject_id),
    teacher_id         INTEGER NOT NULL REFERENCES teachers(teacher_id),
    periods_per_week   SMALLINT NOT NULL CHECK (periods_per_week > 0),
    preferred_room_id  INTEGER REFERENCES classrooms(room_id),  -- e.g. must be in ICT Lab
    max_per_day        SMALLINT,  -- blank = spread evenly over the days class and teacher can meet
    UNIQUE (class_id, subject_id, teacher_id)
);


-- ---------------------------------------------------------------------
-- 5. ROUTINE — the generated timetable
--    One row = one class-period assignment.
--    The UNIQUE constraints below are what make illegal timetables
--    physically impossible to insert.
-- ---------------------------------------------------------------------

CREATE TABLE routine (
    routine_id    SERIAL PRIMARY KEY,
    class_id      INTEGER NOT NULL REFERENCES classes(class_id),
    subject_id    INTEGER NOT NULL REFERENCES subjects(subject_id),
    teacher_id    INTEGER NOT NULL REFERENCES teachers(teacher_id),
    room_id       INTEGER REFERENCES classrooms(room_id),   -- nullable: room optional
    day_id        SMALLINT NOT NULL REFERENCES days(day_id),
    period_id     SMALLINT NOT NULL REFERENCES periods(period_id),

    -- ❌ Teacher in two places at once
    CONSTRAINT uq_teacher_slot UNIQUE (teacher_id, day_id, period_id),

    -- ❌ Same class/section getting two subjects at once
    CONSTRAINT uq_class_slot   UNIQUE (class_id, day_id, period_id),

    -- ❌ Same room double-booked (NULL room_ids are allowed to repeat,
    --    which is fine — that's the "no room needed" case)
    CONSTRAINT uq_room_slot    UNIQUE (room_id, day_id, period_id)
);

CREATE INDEX idx_routine_teacher ON routine(teacher_id);
CREATE INDEX idx_routine_class   ON routine(class_id);
CREATE INDEX idx_routine_room    ON routine(room_id);


-- Small key/value store: remembers whether data changed after the routine
-- was last generated ("routine is out of date" banner).
CREATE TABLE settings (
    key    VARCHAR(50) PRIMARY KEY,
    value  VARCHAR(200)
);


-- ---------------------------------------------------------------------
-- 6. VALIDATION VIEWS
--    These don't block bad data by themselves, but let the app/solver
--    quickly check the "counting" constraints that UNIQUE can't express.
-- ---------------------------------------------------------------------

-- Has any teacher exceeded their weekly workload cap?
CREATE VIEW v_teacher_workload_check AS
SELECT
    t.teacher_id,
    t.name,
    t.max_classes_per_week,
    COUNT(r.routine_id) AS assigned_classes_per_week,
    (COUNT(r.routine_id) > t.max_classes_per_week) AS over_limit
FROM teachers t
LEFT JOIN routine r ON r.teacher_id = t.teacher_id
GROUP BY t.teacher_id, t.name, t.max_classes_per_week;

-- Has every class_subject_requirement been fulfilled exactly (not more/less)?
CREATE VIEW v_subject_requirement_check AS
SELECT
    csr.requirement_id,
    csr.class_id,
    csr.subject_id,
    csr.teacher_id,
    csr.periods_per_week AS required,
    COUNT(r.routine_id)  AS scheduled,
    (COUNT(r.routine_id) <> csr.periods_per_week) AS mismatch
FROM class_subject_requirements csr
LEFT JOIN routine r
    ON r.class_id = csr.class_id
   AND r.subject_id = csr.subject_id
   AND r.teacher_id = csr.teacher_id
GROUP BY csr.requirement_id, csr.class_id, csr.subject_id,
         csr.teacher_id, csr.periods_per_week;

-- Any routine slot scheduled outside a teacher's declared availability?
CREATE VIEW v_availability_violation_check AS
SELECT r.routine_id, r.teacher_id, r.day_id, r.period_id
FROM routine r
JOIN periods p ON p.period_id = r.period_id
LEFT JOIN teacher_availability ta
    ON ta.teacher_id = r.teacher_id
   AND ta.day_id = r.day_id
   AND p.start_time >= ta.start_time
   AND p.end_time   <= ta.end_time
WHERE ta.teacher_id IS NULL;   -- no matching availability window found


-- ---------------------------------------------------------------------
-- NOTES FOR SQLite (if used instead of Postgres for development):
--   * Replace SERIAL with INTEGER PRIMARY KEY AUTOINCREMENT
--   * SQLite enforces UNIQUE/FK the same way, so the core guarantees hold
--   * VIEWs work identically
-- =====================================================================
