"""Exercise the normal loopback API, job subprocess and restart behavior."""

import json
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import uvicorn

from timetabling.app import create_app
from timetabling.app_store import Store


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Path(self.directory.name) / "test.sqlite"
        self.start()

    def start(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        self.base = f"http://127.0.0.1:{listener.getsockname()[1]}/api"
        self.server = uvicorn.Server(uvicorn.Config(create_app(self.database), log_level="critical"))
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [listener]}, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop, self.server, self.thread, listener)
        for _ in range(250):
            if self.server.started:
                return
            if not self.thread.is_alive():
                break
            time.sleep(0.02)
        self.fail("The local application did not start.")

    @staticmethod
    def stop(server, thread, listener):
        server.should_exit = True
        thread.join(timeout=5)
        listener.close()

    def request(self, path, body=None, method=None, *, status=200, headers=None):
        request = Request(self.base + path, data=json.dumps(body).encode() if body is not None else None,
                          headers={"Content-Type": "application/json", **(headers or {})}, method=method)
        try:
            response = urlopen(request, timeout=10)
        except HTTPError as error:
            response = error
        with response:
            data = json.load(response)
            self.assertEqual(response.status, status, data)
            return data

    def finish(self, job):
        for _ in range(300):
            state = self.request("/jobs/" + job["id"])
            if state["status"] != "running":
                return state
            time.sleep(0.05)
        self.fail("The worker did not return a terminal state.")

    def test_csv_rejects_whole_file_and_keeps_identical_rows_distinct(self):
        initial = self.request("/demo", {"revision": 0})
        rev = initial["revision"]
        source = {"year": 1, "csv": "courses\nC001\nC999", "revision": rev}
        preview = self.request("/import/preview", source)
        self.assertEqual(preview["errors"][0]["row"], 3)
        self.request("/import", source, status=400)
        self.assertEqual(self.request("/state")["revision"], rev)
        source["csv"] = "\ufeffcourses\r\nC001|C002\r\nC001|C002\r\n"
        state = self.request("/import", source)
        self.assertEqual(len(state["students"]), len(initial["students"]) + 2)
        first, second = state["students"][-2:]
        self.assertEqual(first["courses"], second["courses"])
        self.assertNotEqual(first["id"], second["id"])
        source["revision"] = state["revision"]
        self.assertTrue(self.request("/import/preview", source)["duplicate"])
        self.request("/import", source, status=409)
        self.assertTrue(self.request("/import/preview", {**source, "year": 2})["duplicate"])
        self.request("/students", {"revision": state["revision"], "year": 1, "courses": ["C001"]},
                     status=403, headers={"Origin": "https://elsewhere.example"})

    def test_durable_checked_edit_history_and_input_staleness(self):
        state = self.request("/demo", {"revision": 0})
        job = self.finish(self.request("/jobs/generate", {"revision": state["revision"], "term": "first",
                                                          "mode": "teaching"}))
        self.assertEqual(job["status"], "complete", job)
        base = "/results/" + job["result_id"]
        result = self.request(base)
        self.assertEqual({year for row in result["patterns"] for year in row["years"]}, {1, 2, 3, 4})
        self.assertTrue(all("student_ids" not in row for row in result["patterns"]))
        selected = next(row for row in result["patterns"] if row["kind"] == "lecture")
        before = selected["slot"]
        target = {**before, "day": (before["day"] + 2) % 7, "minute": 600}
        intent = {"kind": "move", "selected": selected["id"], "target": target}
        proposed = []
        for day in (5, 6, 0, 1, 2):
            target["day"] = day
            proposal = self.request(base + "/preview", {"intent": intent, "revision": result["revision"]})
            if proposal.get("proposal_id"):
                proposed.append(proposal)
                if len(proposed) == 2:
                    break
        self.assertTrue(proposed)
        command = {"proposal_id": proposed[0]["proposal_id"], "revision": result["revision"]}
        edited = self.request(base + "/apply", command)
        self.request(base + "/apply", command, status=409)
        self.assertGreater(edited["revision"], result["revision"])
        self.assertTrue(edited["can_undo"])

        self.server.should_exit = True
        self.thread.join(timeout=5)
        self.assertFalse(self.thread.is_alive())
        self.start()
        persisted = self.request(base)
        self.assertEqual(persisted, edited)
        pinned = self.request(base + "/pin", {"revision": persisted["revision"], "selected": selected["id"],
                                             "pinned": True})
        self.request(base + "/undo", {"revision": pinned["revision"]}, status=409)
        unpinned = self.request(base + "/pin", {"revision": pinned["revision"], "selected": selected["id"],
                                               "pinned": False})
        undone = self.request(base + "/undo", {"revision": unpinned["revision"]})
        self.assertEqual(undone["patterns"], result["patterns"])
        redone = self.request(base + "/redo", {"revision": undone["revision"]})
        self.assertEqual(redone["patterns"], edited["patterns"])
        state = self.request("/state")
        self.request("/students", {"revision": state["revision"], "year": 1, "courses": ["C001"]})
        self.assertTrue(self.request(base)["stale"])
        self.request("/jobs/export", {"revision": redone["revision"], "result_id": redone["id"],
                                      "format": "pdf"}, status=409)

    def test_cli_workspace_import_is_atomic_and_preserves_existing_data(self):
        folder = Path(__file__).resolve().parents[1] / "examples/tanta-demo/workspaces/first"
        setup = json.loads((folder / "setup.json").read_text(encoding="utf-8"))
        csv = (folder / "students-year-1.csv").read_text(encoding="utf-8")
        payload = {"revision": 0, "setup": setup, "registration_csv": {"1": csv, "4": "courses\nUNKNOWN\n"}}
        failure = self.request("/workspace/import", payload, status=400)
        self.assertIn("Year 4, CSV row 2", failure["detail"])
        self.assertEqual(self.request("/state")["students"], [])
        self.assertEqual(self.request("/state")["setup"]["courses"], [])

        command = [sys.executable, "-m", "timetabling.cli", "--url", self.base.removesuffix("/api"),
                   "load-workspace", str(folder)]
        completed = subprocess.run(command, capture_output=True, text=True, timeout=10)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(len(json.loads(completed.stdout)["students"]), 48)
        repeated = subprocess.run(command, capture_output=True, text=True, timeout=10)
        self.assertEqual(repeated.returncode, 1)
        self.assertEqual(json.loads(repeated.stderr)["http_status"], 409)
        current = self.request("/state")
        self.assertEqual(len(current["students"]), 48)
        current["setup"]["courses"].append({"name": "Additional course"})
        updated = self.request("/setup", {"revision": current["revision"], "setup": current["setup"]}, method="PUT")
        self.assertEqual(updated["setup"]["courses"][-1]["id"], "C013")

    def test_running_job_is_interrupted_when_server_restarts(self):
        self.server.should_exit = True
        self.thread.join(timeout=5)
        with Store(self.database).transaction() as db:
            db.execute("INSERT INTO jobs (id,kind,status) VALUES ('test-interrupted','generate','running')")
        self.start()
        self.assertEqual(self.request("/jobs/test-interrupted")["status"], "interrupted")
