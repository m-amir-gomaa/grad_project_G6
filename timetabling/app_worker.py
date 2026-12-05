"""File-based worker protocol. No web requests or database writes happen here."""

import sys
from collections import Counter
from pathlib import Path

from .app_store import dumps, loads


def run(kind, work):
    from .generation import GenerationError, generate, rebuild

    snapshot = work["snapshot"]
    setup, students = snapshot["setup"], snapshot["students"]
    term, mode, reservations = work["term"], work["mode"], work["reservations"]
    try:
        if kind == "generate":
            schedule = generate(setup, students, term, mode, reservations, seconds=20)
            return {"status": "complete", "schedule": schedule}
        from playwright.sync_api import Error as BrowserError

        from .app_export import render

        schedule = work["schedule"]
        _, placements = rebuild(setup, students, term, mode, schedule, reservations, include_domains=False)
        counts = {occurrence: Counter(room for _, room in event.allocation)
                  for occurrence, event in placements.items()}
        try:
            extension = render(snapshot, schedule, term, mode, work["options"], work["output"], counts)
        except BrowserError as exc:
            message = ("Install Chromium for exports using the setup instructions." if
                       "Executable doesn't exist" in str(exc) else "Chromium could not render this timetable. Try again.")
            return {"status": "failed", "message": message}
        return {"status": "complete", "extension": extension}
    except GenerationError as exc:
        return {"status": exc.status, "message": str(exc), "field": exc.field}
    except ValueError as exc:
        return {"status": "invalid", "message": str(exc)}


if __name__ == "__main__":
    kind, directory = sys.argv[1:]
    folder = Path(directory)
    payload = loads((folder / "input.json").read_text(encoding="utf-8"))
    payload["output"] = folder / "export"
    response = run(kind, payload)
    (folder / "output.json").write_text(dumps(response), encoding="utf-8")
