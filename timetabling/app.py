"""Loopback-only application API and built frontend."""

import argparse
import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse

from . import app_edit
from .app_example import example
from .app_inputs import (
    SWAP_MODE, ApplyChange, Export, Generate, PinChange, PreviewChange, Revision, SetupChange,
    StudentChange, Upload, WorkspaceImport, inspect_csv,
)
from .app_jobs import JobRunner, own_database
from .app_store import (
    AppError, Store, check_current, dumps, find_job, find_result, job_public, loads, public_result,
    require_revision, reservations, state, students, workspace,
)

ROOT = Path(__file__).resolve().parent.parent
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
FILE_TYPES = {"pdf": "application/pdf", "png": "image/png", "jpeg": "image/jpeg", "zip": "application/zip"}


def key():
    return uuid.uuid4().hex


def save_students(db, rows):
    db.executemany("INSERT INTO students (id,year,courses) VALUES (?,?,?)",
                   [(key(), year, dumps(courses)) for year, courses in rows])
    db.execute("UPDATE workspace SET revision = revision + 1 WHERE id = 1")


def verify_setup(db, new, row, *, imported=False):
    old = loads(row["setup"])
    previous = {course["id"] for course in old["courses"]}
    next_reference = row["next_course"]
    courses = set()
    for course in new["courses"]:
        if course["id"] and course["id"] not in previous and not imported:
            raise AppError("Leave the reference blank when adding a course.", field="courses")
        if not course["id"]:
            if imported:
                raise AppError("Each imported course needs a stable CSV reference.", field="courses")
            while f"C{next_reference:03}" in previous:
                next_reference += 1
            course["id"] = f"C{next_reference:03}"
            next_reference += 1
        if course["id"] in courses:
            raise AppError("A course reference appears more than once.", field="courses")
        courses.add(course["id"])
        sequence = course["id"].removeprefix("C")
        if imported and sequence != course["id"] and len(sequence) <= 9 and sequence.isdigit():
            next_reference = max(next_reference, int(sequence) + 1)
    if any(not set(student["courses"]) <= courses for student in students(db)):
        raise AppError("Remove student registrations for this course before deleting it.", field="courses")
    groups = {
        "professors": [prof["id"] for prof in new["professors"]],
        "rooms": [room["id"] for room in new["rooms"]],
        "courses": [component["id"] for course in new["courses"] for component in course["components"]],
    }
    for field, ids in groups.items():
        if len(ids) != len(set(ids)):
            raise AppError("Some records have the same internal reference.", field=field)
    for calendar in new["calendars"].values():
        ids = [window["id"] for window in calendar["windows"]]
        if len(ids) != len(set(ids)):
            raise AppError("Assessment windows need distinct references.", field="calendar")
    return old, next_reference


def create_app(database=None, frontend=None):
    database = Path(database or os.environ.get("G6_DB", ROOT / "data/private/app.sqlite"))
    frontend = Path(frontend or ROOT / "web/dist").resolve()

    @asynccontextmanager
    async def lifespan(app):
        with own_database(database):
            app.state.store = Store(database)
            app.state.jobs = JobRunner(app.state.store)
            try:
                yield
            finally:
                app.state.jobs.close()

    app = FastAPI(title="G6 Timetabling", lifespan=lifespan, docs_url=None, redoc_url=None)

    def store():
        return app.state.store

    def jobs():
        return app.state.jobs

    @app.middleware("http")
    async def restrict_local(request: Request, call_next):
        host = request.headers.get("host", "").lower()
        origin = request.headers.get("origin")
        try:
            valid_host = urlsplit("//" + host).hostname in LOCAL_HOSTS
            origin_url = urlsplit(origin) if origin else None
        except ValueError:
            valid_host, origin_url = False, None
        if not valid_host:
            return JSONResponse({"detail": "Open this app on its local address."}, status_code=403)
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            if origin_url and (origin_url.scheme not in {"http", "https"} or origin_url.netloc.lower() != host):
                return JSONResponse({"detail": "Open the app on the same local origin before changing data."}, status_code=403)
            media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if request.method != "DELETE" and media_type != "application/json":
                return JSONResponse({"detail": "Send setup and action requests as JSON."}, status_code=415)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(AppError)
    async def application_error(_request, error):
        return JSONResponse({"detail": str(error), "field": error.field}, status_code=error.status)

    @app.exception_handler(RequestValidationError)
    async def data_error(_request, error):
        problem = error.errors()[0]
        location = [str(part) for part in problem["loc"][1:] if part != "setup"]
        field = next((part for part in location if part in ("courses", "professors", "rooms", "calendars")), None)
        label = " / ".join(location)
        return JSONResponse({"detail": f"{label}: {problem['msg']}" if label else problem["msg"],
                             "field": "calendar" if field == "calendars" else field}, status_code=422)

    @app.get("/api/state")
    def get_state():
        with store().transaction(write=False) as db:
            return state(db)

    @app.put("/api/setup")
    def setup(body: SetupChange):
        with store().transaction() as db:
            row = workspace(db)
            require_revision(body.revision, row["revision"])
            update = body.setup.model_dump(mode="json")
            old, counter = verify_setup(db, update, row)
            if update != old:
                db.execute("UPDATE workspace SET setup = ?, next_course = ?, revision = revision + 1 WHERE id = 1",
                           (dumps(update), counter))
            return state(db)

    @app.post("/api/workspace/import", summary="Load setup and year CSVs into a new workspace")
    def import_workspace(body: WorkspaceImport):
        with store().transaction() as db:
            row = workspace(db)
            require_revision(body.revision, row["revision"])
            if row["revision"] != 0:
                raise AppError("Workspace import needs a fresh database. Existing data was preserved.", 409)
            setup = body.setup.model_dump(mode="json")
            _, counter = verify_setup(db, setup, row, imported=True)
            known = {course["id"] for course in setup["courses"]}
            registrations, imports = [], []
            for year, source in sorted(body.registration_csv.items()):
                rows, errors, digest = inspect_csv(source, known)
                if errors:
                    problem = errors[0]
                    raise AppError(f"Year {year}, CSV row {problem['row']}: {problem['message']}", field="students")
                registrations.extend((year, courses) for courses in rows)
                imports.append((year, digest))
            db.execute("UPDATE workspace SET setup = ?, next_course = ? WHERE id = 1", (dumps(setup), counter))
            save_students(db, registrations)
            db.executemany("INSERT INTO imports (year, digest) VALUES (?, ?)", imports)
            return state(db)

    @app.post("/api/students")
    def add_student(body: StudentChange):
        with store().transaction() as db:
            row = workspace(db)
            require_revision(body.revision, row["revision"])
            known = {course["id"] for course in loads(row["setup"])["courses"]}
            if len(body.courses) != len(set(body.courses)) or not set(body.courses) <= known:
                raise AppError("Select distinct courses from the saved setup.", field="students")
            save_students(db, [(body.year, body.courses)])
            return state(db)

    @app.delete("/api/students/{student_id}")
    def delete_student(student_id: str, revision: int = Query(ge=0)):
        with store().transaction() as db:
            require_revision(revision, workspace(db)["revision"])
            if not db.execute("DELETE FROM students WHERE id = ?", (student_id,)).rowcount:
                raise AppError("This student record was already removed.", 404)
            db.execute("UPDATE workspace SET revision = revision + 1 WHERE id = 1")
            return state(db)

    def upload_data(db, body):
        row = workspace(db)
        require_revision(body.revision, row["revision"])
        known = {course["id"] for course in loads(row["setup"])["courses"]}
        rows, errors, digest = inspect_csv(body.csv, known)
        duplicate = db.execute("SELECT 1 FROM imports WHERE digest = ?", (digest,)).fetchone()
        return rows, errors, digest, duplicate is not None

    @app.post("/api/import/preview")
    def preview_csv(body: Upload):
        with store().transaction(write=False) as db:
            rows, errors, _, duplicate = upload_data(db, body)
            return {"count": len(rows), "errors": errors, "duplicate": duplicate}

    @app.post("/api/import")
    def import_csv(body: Upload):
        with store().transaction() as db:
            rows, errors, digest, duplicate = upload_data(db, body)
            if errors:
                first = errors[0]
                raise AppError(f"CSV row {first['row']}: {first['message']}", field="students")
            if duplicate and not body.confirm_duplicate:
                raise AppError("This file was already imported. Confirm to append it again.", 409)
            save_students(db, [(body.year, courses) for courses in rows])
            db.execute("INSERT OR IGNORE INTO imports (year, digest) VALUES (?, ?)", (body.year, digest))
            return state(db)

    @app.get("/api/import/template")
    def csv_template():
        return FileResponse(ROOT / "examples/simple-ui/students-template.csv", filename="students-template.csv",
                            media_type="text/csv")

    @app.post("/api/demo")
    def create_demo(body: Revision):
        with store().transaction() as db:
            row = workspace(db)
            require_revision(body.revision, row["revision"])
            saved = loads(row["setup"])
            if (row["revision"] or saved["courses"] or saved["rooms"] or saved["professors"] or
                    db.execute("SELECT 1 FROM students LIMIT 1").fetchone()):
                raise AppError("The synthetic example can only be added to a fresh workspace.", 409)
            fixture, records = example()
            db.execute("UPDATE workspace SET setup = ?, next_course = ? WHERE id = 1",
                       (dumps(fixture), len(fixture["courses"]) + 1))
            save_students(db, records)
            return state(db)

    @app.post("/api/jobs/generate")
    def generate(body: Generate):
        job_id = key()
        with store().transaction() as db:
            current = workspace(db)
            require_revision(body.revision, current["revision"])
            payload = {
                "input_revision": current["revision"], "timeline": current["timeline"],
                "term": body.term, "mode": body.mode,
                "snapshot": {"setup": loads(current["setup"]), "students": students(db)},
                "reservations": reservations(db, body.term, body.mode),
            }
            job = jobs().enqueue(db, job_id, "generate")
        jobs().start(job_id, "generate", payload)
        return job_public(job)

    @app.post("/api/jobs/export")
    def export(body: Export):
        job_id = key()
        with store().transaction() as db:
            row = find_result(db, body.result_id)
            check_current(db, row, body.revision)
            payload = {
                "term": row["term"], "mode": row["mode"], "schedule": loads(row["schedule"]),
                "snapshot": loads(row["snapshot"]), "options": body.model_dump(mode="json"),
                "reservations": reservations(db, row["term"], row["mode"]),
            }
            job = jobs().enqueue(db, job_id, "export", row["id"], row["revision"])
        jobs().start(job_id, "export", payload)
        return job_public(job)

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str):
        with store().transaction(write=False) as db:
            return job_public(find_job(db, job_id))

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str):
        return job_public(jobs().cancel(job_id))

    @app.get("/api/jobs/{job_id}/download")
    def download(job_id: str):
        with store().transaction(write=False) as db:
            job = find_job(db, job_id)
            if not job["artifact"] or job["status"] != "complete":
                raise AppError("This download is unavailable. Export the timetable again.", 404)
            result = find_result(db, job["result_id"])
            check_current(db, result, job["result_revision"])
            path = jobs().artifacts / job["artifact"]
            if not path.is_file():
                raise AppError("The file is missing. Export the timetable again.", 404)
            extension = path.suffix[1:]
            return FileResponse(path, media_type=FILE_TYPES[extension],
                                filename=f"g6-{result['term']}-{result['mode']}.{extension}")

    @app.get("/api/results/{result_id}")
    def get_result(result_id: str):
        with store().transaction(write=False) as db:
            return public_result(find_result(db, result_id), workspace(db)["revision"])

    @app.get("/api/results/{result_id}/partners")
    def get_partners(result_id: str, selected: str, mode: SWAP_MODE = "time_only"):
        with store().transaction(write=False) as db:
            row, bookings = app_edit.load_edit(db, result_id)
        try:
            return app_edit.partners(row, bookings, selected, mode)
        except ValueError as exc:
            raise app_edit.edit_error(exc) from exc

    @app.post("/api/results/{result_id}/preview")
    def edit_preview(result_id: str, body: PreviewChange):
        with store().transaction(write=False) as db:
            row, bookings = app_edit.load_edit(db, result_id, body.revision)
        try:
            response, proposal = app_edit.preview(row, bookings, body.intent.model_dump(mode="json"), body.broader)
        except ValueError as exc:
            raise app_edit.edit_error(exc) from exc
        if proposal:
            proposal_id = key()
            with store().transaction() as db:
                check_current(db, find_result(db, result_id), body.revision)
                db.execute("INSERT INTO proposals (id,result_id,revision,body) VALUES (?,?,?,?)",
                           (proposal_id, result_id, body.revision, dumps(proposal)))
            response["proposal_id"] = proposal_id
        return response

    @app.post("/api/results/{result_id}/apply")
    def edit_apply(result_id: str, body: ApplyChange):
        with store().transaction() as db:
            row, bookings = app_edit.load_edit(db, result_id, body.revision)
            try:
                return app_edit.apply(db, row, bookings, body.proposal_id)
            except AppError:
                raise
            except ValueError as exc:
                raise app_edit.edit_error(exc) from exc

    @app.post("/api/results/{result_id}/pin")
    def edit_pin(result_id: str, body: PinChange):
        with store().transaction() as db:
            row = find_result(db, result_id)
            check_current(db, row, body.revision)
            return app_edit.pin(db, row, body.selected, body.pinned)

    def history(result_id, body, direction):
        with store().transaction() as db:
            row, bookings = app_edit.load_edit(db, result_id, body.revision)
            try:
                return app_edit.history(db, row, bookings, direction)
            except AppError:
                raise
            except ValueError as exc:
                raise app_edit.edit_error(exc) from exc

    @app.post("/api/results/{result_id}/undo")
    def undo_edit(result_id: str, body: Revision):
        return history(result_id, body, "undo")

    @app.post("/api/results/{result_id}/redo")
    def redo_edit(result_id: str, body: Revision):
        return history(result_id, body, "redo")

    @app.get("/{path:path}", include_in_schema=False)
    def static(path: str):
        if path == "api" or path.startswith("api/"):
            raise AppError("This API path does not exist.", 404)
        file = (frontend / (path or "index.html")).resolve()
        if not file.is_relative_to(frontend) or not file.is_file():
            return PlainTextResponse("Build the frontend with npm ci and npm run build in web/.", status_code=404)
        return FileResponse(file)

    return app


def main():
    cli = argparse.ArgumentParser(description="Run the standalone G6 timetable application.")
    cli.add_argument("--port", type=int, default=8765)
    cli.add_argument("--database", type=Path, default=None)
    args = cli.parse_args()
    uvicorn.run(create_app(args.database), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
