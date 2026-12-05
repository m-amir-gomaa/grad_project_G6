"""Restart-safe job records and one supervised scheduling/export subprocess."""

import logging
import os
import signal
import subprocess
import sys
import tempfile
import threading
from contextlib import closing, contextmanager
from pathlib import Path

from .app_store import (
    AppError, advance_timeline, check_current, dumps, find_job, find_result, loads, workspace,
)

LOG = logging.getLogger(__name__)
ACTIVE = "running"
JOB_ERRORS = {"invalid", "infeasible", "unknown", "failed"}
EXTENSIONS = {"pdf", "png", "jpeg", "zip"}


@contextmanager
def own_database(path):
    """An OS-released SQLite lock prevents a second server claiming live jobs."""
    import sqlite3

    path = Path(path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path.with_suffix(path.suffix + ".owner.sqlite"), timeout=0)) as lock:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as exc:
            raise RuntimeError("Another server already owns this application database.") from exc
        yield


class JobRunner:
    def __init__(self, store):
        self.store = store
        self.artifacts = store.path.parent / (store.path.name + ".artifacts")
        self.artifacts.mkdir(mode=0o700, exist_ok=True)
        self._lock = threading.Lock()
        self._worker_slot = threading.Lock()
        self._children = {}
        self._threads = set()
        with store.transaction() as db:
            db.execute(
                "UPDATE jobs SET status = 'interrupted', message = ? WHERE status = 'running'",
                ("The application closed during this job. Run it again.",),
            )

    def enqueue(self, db, job_id, kind, result_id=None, result_revision=None):
        if db.execute("SELECT 1 FROM jobs WHERE status = 'running'").fetchone():
            raise AppError("Wait for the current job or cancel it first.", 409)
        db.execute(
            "INSERT INTO jobs (id,kind,status,result_id,result_revision) VALUES (?, ?, 'running', ?, ?)",
            (job_id, kind, result_id, result_revision),
        )
        return find_job(db, job_id)

    def start(self, job_id, kind, payload):
        thread = threading.Thread(target=self._run, args=(job_id, kind, payload), daemon=True)
        with self._lock:
            self._threads.add(thread)
            thread.start()

    def _run(self, job_id, kind, payload):
        try:
            with self._worker_slot, tempfile.TemporaryDirectory(prefix=job_id + "-", dir=self.artifacts) as folder:
                work = Path(folder)
                (work / "input.json").write_text(dumps(payload), encoding="utf-8")
                code = self._execute(job_id, kind, work)
                if code is None:
                    return
                response = (work / "output.json")
                data = loads(response.read_text(encoding="utf-8")) if code == 0 and response.is_file() else {
                    "status": "failed", "message": "The worker stopped unexpectedly. Try again.",
                }
                self._finish(job_id, kind, payload, data, work / "export")
        except Exception:
            LOG.exception("Could not finish %s job %s", kind, job_id)
            with self.store.transaction() as db:
                db.execute(
                    "UPDATE jobs SET status = 'failed', message = ? WHERE id = ? AND status = 'running'",
                    ("The job could not finish. Try again.", job_id),
                )
        finally:
            with self._lock:
                self._threads.discard(threading.current_thread())

    def _execute(self, job_id, kind, work):
        with self._lock:
            with self.store.transaction(write=False) as db:
                if find_job(db, job_id)["status"] != ACTIVE:
                    return None
            proc = subprocess.Popen(
                [sys.executable, "-m", "timetabling.app_worker", kind, str(work)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                cwd=Path(__file__).resolve().parents[1], start_new_session=os.name == "posix",
            )
            self._children[job_id] = proc
        try:
            try:
                return proc.wait(timeout=180)
            except subprocess.TimeoutExpired:
                self._terminate(proc)
                return proc.wait(timeout=5)
        finally:
            with self._lock:
                self._children.pop(job_id, None)

    def _finish(self, job_id, kind, payload, data, file):
        with self.store.transaction() as db:
            job = find_job(db, job_id)
            if job["status"] != ACTIVE:
                return
            current = workspace(db)
            if data["status"] == "complete":
                try:
                    if kind == "generate":
                        if (payload["input_revision"], payload["timeline"]) != (current["revision"], current["timeline"]):
                            raise AppError("The inputs or other schedules changed. Generate again.", 409)
                        result_id = job_id
                        db.execute("DELETE FROM results WHERE term = ? AND mode = ?", (payload["term"], payload["mode"]))
                        db.execute(
                            "INSERT INTO results (id,term,mode,input_revision,snapshot,schedule) VALUES (?,?,?,?,?,?)",
                            (result_id, payload["term"], payload["mode"], payload["input_revision"],
                             dumps(payload["snapshot"]), dumps(data["schedule"])),
                        )
                        advance_timeline(db, excluding=result_id)
                        db.execute("UPDATE jobs SET status = 'complete', result_id = ? WHERE id = ?", (result_id, job_id))
                    else:
                        result = find_result(db, job["result_id"])
                        check_current(db, result, job["result_revision"])
                        extension = data["extension"]
                        if extension not in EXTENSIONS:
                            raise ValueError("Unexpected export format")
                        artifact = job_id + "." + extension
                        os.replace(file, self.artifacts / artifact)
                        db.execute("UPDATE jobs SET status = 'complete', artifact = ? WHERE id = ?", (artifact, job_id))
                    return
                except AppError as exc:
                    data = {"status": "invalid", "message": str(exc)}
            status = data["status"] if data["status"] in JOB_ERRORS else "failed"
            db.execute("UPDATE jobs SET status = ?, message = ?, field = ? WHERE id = ?",
                       (status, data.get("message"), data.get("field"), job_id))

    @staticmethod
    def _terminate(proc):
        if proc.poll() is not None:
            return
        try:
            if os.name == "posix":
                os.killpg(proc.pid, signal.SIGTERM)
            else:
                proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                if os.name == "posix":
                    os.killpg(proc.pid, signal.SIGKILL)
                else:
                    proc.kill()
        except ProcessLookupError:
            pass

    def cancel(self, job_id):
        with self.store.transaction() as db:
            find_job(db, job_id)
            db.execute("UPDATE jobs SET status = 'cancelled' WHERE id = ? AND status = 'running'", (job_id,))
            row = find_job(db, job_id)
        with self._lock:
            child = self._children.get(job_id)
        if child is not None:
            self._terminate(child)
        return row

    def close(self):
        with self.store.transaction() as db:
            db.execute("UPDATE jobs SET status = 'interrupted' WHERE status = 'running'")
        with self._lock:
            children, threads = list(self._children.values()), list(self._threads)
        for child in children:
            self._terminate(child)
        for thread in threads:
            thread.join(timeout=5)
