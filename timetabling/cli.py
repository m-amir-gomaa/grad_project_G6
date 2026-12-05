"""Machine-readable CLI for the local G6 scheduling API."""

import argparse
import json
import math
import sys
import time
from email.message import Message
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen


class CLIError(Exception):
    def __init__(self, detail, *, status=None, field=None, job_id=None):
        super().__init__(detail)
        self.status, self.field, self.job_id = status, field, job_id


class Client:
    def __init__(self, url):
        parsed = urlsplit(url)
        if (parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
                or parsed.username or parsed.password or parsed.path not in {"", "/"}
                or parsed.query or parsed.fragment):
            raise CLIError("Use the application's HTTP loopback URL, such as http://127.0.0.1:8765.")
        self.url = url.rstrip("/")

    def open(self, path, body=None, method=None):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        request = Request(self.url + path, data=data, headers=headers, method=method)
        try:
            return urlopen(request, timeout=25)
        except HTTPError as error:
            with error:
                raw = error.read().decode("utf-8", "replace")
            try:
                problem = json.loads(raw)
            except ValueError:
                problem = {}
            raise CLIError(problem.get("detail", raw), status=error.code, field=problem.get("field")) from error
        except URLError as error:
            raise CLIError(f"Could not connect to {self.url}. Start the G6 application first.") from error

    def request(self, path, body=None, method=None):
        with self.open(path, body, method) as response:
            return json.load(response)

    def revision(self, given, result=None):
        return given if given is not None else self.request(result_path(result) if result else "/api/state")["revision"]

    def wait(self, job, seconds):
        deadline = time.monotonic() + seconds
        while job["status"] == "running":
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise CLIError("The job is still running. Check the job ID again or cancel it.", job_id=job["id"])
            time.sleep(min(0.2, remaining))
            job = self.request(job_path(job["id"]))
        return job

    def download(self, job, directory):
        with self.open(job_path(job) + "/download") as response:
            header = Message()
            header["content-disposition"] = response.headers.get("content-disposition", "")
            name = header.get_filename() or "g6-export"
            if name != Path(name).name or name in {"", ".", ".."} or "\\" in name:
                raise CLIError("The server returned an invalid attachment name.", job_id=job)
            target = directory / name
            directory.mkdir(parents=True, exist_ok=True)
            try:
                with target.open("xb") as stream:
                    try:
                        while chunk := response.read(65536):
                            stream.write(chunk)
                    except BaseException:
                        stream.close()
                        target.unlink()
                        raise
            except FileExistsError as error:
                raise CLIError(f"Output already exists: {target}. Choose a different directory.", job_id=job) from error
            return {"job_id": job, "file": str(target), "content_type": response.headers.get_content_type()}


def result_path(result):
    return "/api/results/" + quote(result, safe="")


def job_path(job):
    return "/api/jobs/" + quote(job, safe="")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def show(client, args):
    return client.request(result_path(args.result))


def save_setup(client, args):
    return client.request("/api/setup", {
        "setup": read_json(args.file), "revision": client.revision(args.revision),
    }, "PUT")


def load_workspace(client, args):
    setup = read_json(args.folder / "setup.json")
    files = {year: args.folder / f"students-year-{year}.csv" for year in range(1, 5)}
    sources = {year: path.read_text(encoding="utf-8") for year, path in files.items() if path.is_file()}
    return client.request("/api/workspace/import", {
        "setup": setup, "registration_csv": sources, "revision": client.revision(args.revision),
    })


def add_student(client, args):
    return client.request("/api/students", {
        "courses": args.courses, "year": args.year, "revision": client.revision(args.revision),
    })


def remove_student(client, args):
    query = urlencode({"revision": client.revision(args.revision)})
    return client.request("/api/students/" + quote(args.student, safe="") + "?" + query, method="DELETE")


def csv_action(client, args):
    return client.request("/api/import" if args.commit else "/api/import/preview", {
        "csv": args.file.read_text(encoding="utf-8"),
        "year": args.year, "revision": client.revision(args.revision),
        "confirm_duplicate": args.confirm_duplicate,
    })


def generate(client, args):
    job = client.request("/api/jobs/generate", {
        "term": args.term, "mode": args.mode, "revision": client.revision(args.revision),
    })
    return job if args.no_wait else client.wait(job, args.timeout)


def export(client, args):
    job = client.request("/api/jobs/export", {
        "result_id": args.result, "format": args.format, "year": args.year, "view": args.view,
        "title": args.title, "revision": client.revision(args.revision, args.result),
    })
    if args.no_wait:
        return job
    job = client.wait(job, args.timeout)
    return {**job, **client.download(job["id"], args.directory)} if job["status"] == "complete" else job


def partners(client, args):
    query = urlencode({"selected": args.pattern, "mode": args.mode})
    return client.request(result_path(args.result) + "/partners?" + query)


def change_result(client, args):
    body = {"revision": client.revision(args.revision, args.result)}
    if args.command == "preview":
        body.update(intent=read_json(args.intent), broader=args.broader)
    elif args.command == "apply":
        body["proposal_id"] = args.proposal
    elif args.command in {"pin", "unpin"}:
        body.update(selected=args.pattern, pinned=args.command == "pin")
    route = "pin" if args.command == "unpin" else args.command
    return client.request(result_path(args.result) + "/" + route, body)


def positive(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("enter a positive number of seconds")
    return number


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--url", default="http://127.0.0.1:8765", help="Local application URL")
    sub = cli.add_subparsers(dest="command", required=True)

    def command(name, help_text, handler, revision=False):
        entry = sub.add_parser(name, help=help_text)
        entry.set_defaults(handler=handler)
        if revision:
            entry.add_argument("--revision", type=int, help="Use this known revision for a conditional action")
        return entry

    def wait_flags(entry):
        entry.add_argument("--no-wait", action="store_true", help="Return the queued job immediately")
        entry.add_argument("--timeout", type=positive, default=190, help="Polling deadline in seconds")

    command("state", "Read setup, registration records, results and the latest job",
            lambda c, _: c.request("/api/state"))
    command("schema", "Print the API's OpenAPI schema", lambda c, _: c.request("/openapi.json"))
    command("result", "Inspect one saved timetable", show).add_argument("result")
    command("setup", "Save a setup JSON file", save_setup, True).add_argument("file", type=Path)
    command("load-workspace", "Load setup and year CSVs into an empty database", load_workspace, True
            ).add_argument("folder", type=Path)
    add = command("add-student", "Append one course-only registration", add_student, True)
    add.add_argument("year", type=int, choices=range(1, 5))
    add.add_argument("courses", nargs="+")
    command("remove-student", "Remove an internal student record", remove_student, True).add_argument("student")
    upload = command("csv", "Preview a year CSV or append its validated records", csv_action, True)
    upload.add_argument("year", type=int, choices=range(1, 5))
    upload.add_argument("file", type=Path)
    upload.add_argument("--commit", action="store_true", help="Append the records")
    upload.add_argument("--confirm-duplicate", action="store_true", help="Allow a previously imported file")

    generation = command("generate", "Generate a joint schedule", generate, True)
    generation.add_argument("term", choices=("first", "second", "summer"))
    generation.add_argument("mode", choices=("teaching", "exams"))
    wait_flags(generation)
    command("job", "Check a generation or export job", lambda c, a: c.request(job_path(a.job))).add_argument("job")
    wait = command("wait", "Wait for a job's terminal status", lambda c, a: c.wait(c.request(job_path(a.job)), a.timeout))
    wait.add_argument("job")
    wait.add_argument("--timeout", type=positive, default=190)
    command("cancel", "Cancel a running job", lambda c, a: c.request(job_path(a.job) + "/cancel", {})).add_argument("job")
    output = command("export", "Render and download a validated schedule", export, True)
    output.add_argument("result")
    output.add_argument("format", choices=("pdf", "png", "jpeg"))
    output.add_argument("--year", type=int, choices=range(1, 5))
    output.add_argument("--title")
    output.add_argument("--view", default="default", choices=("default", "rooms"))
    output.add_argument("--directory", type=Path, default=Path("."))
    wait_flags(output)
    attachment = command("download", "Download a completed export", lambda c, a: c.download(a.job, a.directory))
    attachment.add_argument("job")
    attachment.add_argument("--directory", type=Path, default=Path("."))

    options = command("partners", "Retrieve checked whole-pattern swap partners", partners)
    options.add_argument("result")
    options.add_argument("pattern")
    options.add_argument("--mode", default="time_only", choices=("time_only", "time_and_rooms"))
    preview = command("preview", "Check an edit from an intent JSON file", change_result, True)
    preview.add_argument("result")
    preview.add_argument("intent", type=Path)
    preview.add_argument("--broader", action="store_true")
    apply = command("apply", "Apply a server-held checked proposal", change_result)
    apply.add_argument("result")
    apply.add_argument("proposal")
    apply.add_argument("--revision", required=True, type=int, help="Use the revision returned by preview")
    for name in ("pin", "unpin", "undo", "redo"):
        action = command(name, f"{name.capitalize()} an edit operation or pattern", change_result, True)
        action.add_argument("result")
        if name in {"pin", "unpin"}:
            action.add_argument("pattern")
    return cli


def main():
    args = parser().parse_args()
    try:
        outcome = args.handler(Client(args.url), args)
        print(json.dumps(outcome, ensure_ascii=False, indent=2))
    except CLIError as error:
        message = {key: value for key, value in {
            "detail": str(error), "http_status": error.status, "field": error.field, "job_id": error.job_id,
        }.items() if value is not None}
        print(json.dumps(message, ensure_ascii=False), file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        print(json.dumps({"detail": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
    if isinstance(outcome, dict) and "kind" in outcome and outcome.get("status") not in {"running", "complete"}:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
