"""Validated request shapes and the setter's CSV import format."""

import csv
import hashlib
import io
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Term = Literal["first", "second", "summer"]
Mode = Literal["teaching", "exams"]
Year = Annotated[int, Field(ge=1, le=4)]
ROOM_KIND = Literal["hall", "lab"]
KINDS = Literal["lecture", "section", "lab", "midterm", "final", "practical", "oral", "retake", "deferred"]
SWAP_MODE = Literal["time_only", "time_and_rooms"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
Key = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")]
PatternKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$")]
TimeText = Annotated[str, StringConstraints(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$|^24:00$")]


class Shape(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Hours(Shape):
    weekday: Annotated[int, Field(ge=0, le=6)]
    start: TimeText
    end: TimeText


class Professor(Shape):
    id: Key
    name: Text
    availability: list[Hours] = []


class Room(Professor):
    kind: ROOM_KIND
    capacity: Annotated[int, Field(ge=0, le=50000)]
    building: Text = ""
    floor: Text = ""


class Component(Shape):
    id: Key
    kind: KINDS
    duration: Annotated[int, Field(ge=0, le=1440)]
    frequency: Annotated[int, Field(ge=0, le=365)]
    professor_ids: list[Key]
    room_kind: ROOM_KIND
    week_pattern: Literal["all", "odd", "even"] = "all"
    window_id: Key | Literal[""] | None = None


class Course(Shape):
    id: Key | Literal[""] = ""
    name: Text
    components: list[Component] = []


class Week(Shape):
    monday: date
    number: Annotated[int, Field(ge=1, le=366)]


class Window(Shape):
    id: Key
    name: Text
    start_date: date
    end_date: date


class Calendar(Shape):
    start_date: date | Literal[""] | None = ""
    end_date: date | Literal[""] | None = ""
    timezone: Text = "Africa/Cairo"
    hours: list[Hours] = []
    weeks: list[Week] = []
    closed_dates: list[date] = []
    windows: list[Window] = []


class Setup(Shape):
    title: Text = ""
    courses: list[Course] = []
    professors: list[Professor] = []
    rooms: list[Room] = []
    calendars: dict[Term, Calendar] = {term: Calendar() for term in ("first", "second", "summer")}


class Revision(Shape):
    revision: Annotated[int, Field(ge=0)]


class SetupChange(Revision):
    setup: Setup


class WorkspaceImport(SetupChange):
    registration_csv: dict[Year, Annotated[str, Field(max_length=2_000_000)]] = Field(min_length=1)


class StudentChange(Revision):
    year: Year
    courses: list[Key] = Field(min_length=1)


class Upload(Revision):
    year: Year
    csv: str = Field(max_length=2_000_000)
    confirm_duplicate: bool = False


class Generate(Revision):
    term: Term
    mode: Mode


class Export(Revision):
    result_id: Key
    format: Literal["pdf", "png", "jpeg"]
    year: Year | None = None
    title: Text | None = None
    view: Literal["default", "rooms"] = "default"


class Target(Shape):
    day: Annotated[int, Field(ge=0, le=6)] | date
    minute: Annotated[int, Field(ge=0, le=1439)]
    rooms: list[Key] = Field(min_length=1)


class EditIntent(Shape):
    kind: Literal["move", "swap"]
    selected: PatternKey
    other: PatternKey | None = None
    target: Target | None = None
    mode: SWAP_MODE = "time_only"


class PreviewChange(Revision):
    intent: EditIntent
    broader: bool = False


class ApplyChange(Revision):
    proposal_id: Key


class PinChange(Revision):
    selected: PatternKey
    pinned: bool


def inspect_csv(source, known_courses):
    """Keep rows independent and report physical source line numbers."""
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    reader = csv.reader(io.StringIO(source.removeprefix("\ufeff"), newline=""), strict=True)
    accepted, errors = [], []
    try:
        if next(reader, None) != ["courses"]:
            return accepted, [{"row": 1, "message": "Use the single-column header 'courses'."}], digest
        for row in reader:
            line = reader.line_num
            if len(row) != 1:
                errors.append({"row": line, "message": "Enter one field of course references per row."})
                continue
            courses = [code.strip() for code in row[0].split("|")]
            unknown = sorted(set(courses) - known_courses)
            if not all(courses):
                message = "Enter at least one course reference and fill every slot."
            elif len(courses) != len(set(courses)):
                message = "A row repeats a course reference."
            elif unknown:
                message = "Unknown course references: " + ", ".join(unknown)
            else:
                accepted.append(courses)
                continue
            errors.append({"row": line, "message": message})
    except csv.Error:
        errors.append({"row": reader.line_num, "message": "The CSV quoting or field length is invalid."})
    if not errors and not accepted:
        errors.append({"row": 2, "message": "The file contains no student rows."})
    return accepted, errors, digest
