"""SQLite ownership, snapshot revisions and persistent schedules for the local app."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .app_inputs import Setup
from .patterns import civil


class AppError(ValueError):
    def __init__(self, detail, status=400, field=None):
        super().__init__(detail)
        self.status, self.field = status, field


def dumps(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def loads(value):
    return json.loads(value)


SCHEMA = """
CREATE TABLE workspace (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    revision INTEGER NOT NULL DEFAULT 0,
    timeline INTEGER NOT NULL DEFAULT 0,
    next_course INTEGER NOT NULL DEFAULT 1,
    setup TEXT NOT NULL
);
CREATE TABLE students (
    position INTEGER PRIMARY KEY,
    id TEXT NOT NULL UNIQUE,
    year INTEGER NOT NULL CHECK (year BETWEEN 1 AND 4),
    courses TEXT NOT NULL
);
CREATE TABLE imports (
    year INTEGER NOT NULL CHECK (year BETWEEN 1 AND 4),
    digest TEXT NOT NULL,
    PRIMARY KEY (year, digest)
);
CREATE TABLE results (
    id TEXT PRIMARY KEY,
    term TEXT NOT NULL,
    mode TEXT NOT NULL,
    input_revision INTEGER NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0,
    snapshot TEXT NOT NULL,
    schedule TEXT NOT NULL,
    pins TEXT NOT NULL DEFAULT '[]',
    undo TEXT NOT NULL DEFAULT '[]',
    redo TEXT NOT NULL DEFAULT '[]',
    UNIQUE (term, mode)
);
CREATE TABLE proposals (
    id TEXT PRIMARY KEY,
    result_id TEXT NOT NULL REFERENCES results(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL,
    body TEXT NOT NULL
);
CREATE TABLE jobs (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('generate','export')),
    status TEXT NOT NULL,
    message TEXT,
    field TEXT,
    result_id TEXT,
    result_revision INTEGER,
    artifact TEXT
);
CREATE UNIQUE INDEX one_running_job ON jobs (status) WHERE status = 'running';
PRAGMA user_version = 1;
"""


class Store:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                # executescript commits an open transaction. Include its own
                # BEGIN so the schema and initial row commit together.
                db.executescript("BEGIN IMMEDIATE;" + SCHEMA)
                db.execute("INSERT INTO workspace (id, setup) VALUES (1, ?)", (Setup().model_dump_json(),))
            elif version != 1:
                raise RuntimeError(f"Unsupported application database version: {version}")

    @contextmanager
    def transaction(self, write=True):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()


def workspace(db):
    return db.execute("SELECT * FROM workspace WHERE id = 1").fetchone()


def require_revision(expected, current):
    if expected != current:
        raise AppError("The data changed. Reload this screen and try again.", 409)


def students(db):
    return [
        {"id": row["id"], "year": row["year"], "courses": loads(row["courses"])}
        for row in db.execute("SELECT * FROM students ORDER BY position")
    ]


def job_public(row):
    return {key: row[key] for key in ("id", "kind", "status", "message", "field", "result_id")}


def state(db):
    row = workspace(db)
    results = []
    for entry in db.execute("SELECT id, term, mode, revision, input_revision FROM results ORDER BY rowid"):
        summary = dict(entry)
        summary["stale"] = summary.pop("input_revision") != row["revision"]
        results.append(summary)
    job = db.execute("SELECT * FROM jobs ORDER BY rowid DESC LIMIT 1").fetchone()
    return {"setup": loads(row["setup"]), "students": students(db), "revision": row["revision"],
            "results": results, "job": job_public(job) if job else None}


def find_result(db, result_id):
    row = db.execute("SELECT * FROM results WHERE id = ?", (result_id,)).fetchone()
    if row is None:
        raise AppError("This schedule is no longer saved.", 404)
    return row


def find_job(db, job_id):
    row = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if row is None:
        raise AppError("This job does not exist.", 404)
    return row


def check_current(db, row, revision=None):
    if row["input_revision"] != workspace(db)["revision"]:
        raise AppError("The saved schedule is out of date. Generate it again first.", 409)
    if revision is not None:
        require_revision(revision, row["revision"])


def advance_timeline(db, excluding=None):
    db.execute("UPDATE workspace SET timeline = timeline + 1 WHERE id = 1")
    db.execute("UPDATE results SET revision = revision + 1 WHERE id IS NOT ?", (excluding,))
    db.execute("DELETE FROM proposals WHERE result_id IS NOT ?", (excluding,))


def reservations(db, term, mode):
    """Existing schedules remain bookings until their individual scope is replaced."""
    bookings = []
    for row in db.execute("SELECT id, schedule FROM results WHERE term <> ? OR mode <> ?", (term, mode)):
        for pattern in loads(row["schedule"])["patterns"]:
            for occurrence in pattern["occurrences"]:
                bookings.append({
                    "id": row["id"] + "/" + occurrence["id"],
                    "start": occurrence["start"], "end": occurrence["end"],
                    "rooms": pattern["slot"]["rooms"], "professors": pattern["professor_ids"],
                    "students": pattern["student_ids"],
                })
    return bookings


def public_result(row, input_revision):
    snapshot = loads(row["snapshot"])
    setup = snapshot["setup"]
    result = loads(row["schedule"])
    courses = {course["id"]: course["name"] for course in setup["courses"]}
    rooms = {room["id"]: room["name"] for room in setup["rooms"]}
    staff = {prof["id"]: prof["name"] for prof in setup["professors"]}
    zone = setup["calendars"][row["term"]]["timezone"]
    for pattern in result["patterns"]:
        pattern.pop("student_ids")
        pattern["course_name"] = courses[pattern["course_id"]]
        pattern["room_names"] = [rooms[key] for key in pattern["slot"]["rooms"]]
        pattern["professor_names"] = [staff[key] for key in pattern["professor_ids"]]
        for occurrence in pattern["occurrences"]:
            end = civil(occurrence["end"], zone)
            occurrence["end_date"] = end.date().isoformat()
            occurrence["end_time"] = end.strftime("%H:%M")
    return {
        **result, "id": row["id"], "term": row["term"], "mode": row["mode"],
        "title": setup["title"], "revision": row["revision"],
        "stale": row["input_revision"] != input_revision, "pins": loads(row["pins"]),
        "can_undo": bool(loads(row["undo"])), "can_redo": bool(loads(row["redo"])),
    }
