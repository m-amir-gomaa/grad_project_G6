#!/usr/bin/env python3
"""Build deterministic course-only demo workspaces from reviewed public facts."""

import argparse
import csv
import json
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples/tanta-demo"
TERMS = {
    # Teaching weeks are modeled. Exam windows span the published period.
    "first": ("2026-09-26", "2026-09-28", 6, "2026-11-07", "2026-11-12", "midterm", 60),
    "second": ("2026-02-28", "2026-03-02", 4, "2026-03-28", "2026-04-02", "midterm", 60),
    "summer": ("2026-07-11", "2026-07-13", 6, "2026-08-24", "2026-08-31", "final", 120),
}
ROOMS = (
    ("hall-1", "مدرج 1", "hall", 120),
    ("hall-2", "مدرج 2", "hall", 80),
    ("hall-3", "مدرج 3", "hall", 64),
    ("lab-1", "معمل 1", "lab", 10),
    ("lab-2", "معمل 2", "lab", 9),
    ("lab-d", "معمل D", "lab", 9),
)
DAYS = (5, 6, 0, 1, 2, 3)


def hours(start, end):
    return [{"weekday": day, "start": start, "end": end} for day in DAYS]


def calendar(term):
    start, monday, count, exam_start, end, kind, _ = TERMS[term]
    start_week = date.fromisoformat(monday)
    return {"start_date": start, "end_date": end, "timezone": "Africa/Cairo",
            "hours": hours("09:00", "17:00"), "closed_dates": [],
            "weeks": [{"monday": (start_week + timedelta(weeks=i)).isoformat(), "number": i + 1}
                      for i in range(count)],
            "windows": [{"id": f"{term}-exam", "name": "منتصف الفصل" if kind == "midterm" else "امتحانات الصيف",
                         "start_date": exam_start, "end_date": end}]}


def component(reference, kind, professor, duration, room_kind, pattern="all", window=None):
    return {"id": f"{reference}-{kind}", "kind": kind, "duration": duration, "frequency": 1,
            "professor_ids": [professor], "room_kind": room_kind, "week_pattern": pattern, "window_id": window}


def make_setup(term, selected):
    staff = {name: f"p{i:02}" for i, name in enumerate(sorted({row["instructor"] for row in selected}), 1)}
    calendars = {key: calendar(key) if key == term else {
        "start_date": "", "end_date": "", "timezone": "Africa/Cairo", "hours": [],
        "weeks": [], "closed_dates": [], "windows": [],
    } for key in TERMS}
    courses = []
    _, _, _, _, _, assessment_kind, assessment_duration = TERMS[term]
    for i, row in enumerate(selected):
        ref, name, activity = row["reference"], row["course"], row["activity"]
        professor = staff[row["instructor"]]
        components = [
            component(ref, "lecture", professor, 120, "hall"),
            component(ref, assessment_kind, professor, assessment_duration, "hall", window=f"{term}-exam"),
        ]
        if activity != "none":
            components.append(component(ref, activity, professor, 75 if activity == "lab" else 60,
                                        "lab" if activity == "lab" else "hall", "odd" if i % 2 else "even"))
        courses.append({"id": ref, "name": name, "components": components})
    return {"title": "مثال غير رسمي مستند إلى جداول منشورة", "courses": courses,
            "professors": [{"id": key, "name": name, "availability": hours("09:00", "17:00")}
                           for name, key in staff.items()],
            "rooms": [{"id": key, "name": name, "kind": kind, "capacity": capacity, "building": "", "floor": "",
                       "availability": hours("09:00", "17:00")} for key, name, kind, capacity in ROOMS],
            "calendars": calendars}


def make_registrations(selected):
    by_year = {year: [row["reference"] for row in selected if int(row["year"]) == year] for year in range(1, 5)}
    result = {}
    for year, (first, second, elective) in by_year.items():
        result[year] = []
        for number in range(12):
            courses = [first, second]
            if number % 4:
                courses.append(elective)
            if number == 0:
                courses.append(by_year[year % 4 + 1][0])
            result[year].append(courses)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=DEMO / "workspaces")
    args = cli.parse_args()
    manifest = json.loads((DEMO / "sources.json").read_text(encoding="utf-8"))
    source_ids = {row["source_id"] for row in manifest["documents"]}
    with (DEMO / "selection.csv").open(encoding="utf-8", newline="") as stream:
        selection = list(csv.DictReader(stream))
    if any(row["source_id"] not in source_ids for row in selection):
        raise SystemExit("A reviewed course refers to a document missing from sources.json.")
    for term in TERMS:
        selected = [row for row in selection if row["term"] == term]
        folder = args.output / term
        folder.mkdir(parents=True, exist_ok=True)
        setup = json.dumps(make_setup(term, selected), ensure_ascii=False, indent=2)
        (folder / "setup.json").write_text(setup + "\n", encoding="utf-8")
        for year, entries in make_registrations(selected).items():
            with (folder / f"students-year-{year}.csv").open("w", encoding="utf-8", newline="") as stream:
                stream.write("courses\n")
                stream.writelines("|".join(courses) + "\n" for courses in entries)


if __name__ == "__main__":
    main()
