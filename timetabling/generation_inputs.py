"""Normalize scheduling inputs and expand the entered civil calendar."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from functools import cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .editing import Interval, Professor, Reservation, Room, integer

TEACHING = frozenset({'lecture', 'section', 'lab'})
EXAMS = frozenset({'midterm', 'final', 'practical', 'oral', 'retake', 'deferred'})
GROUPED = frozenset({'section', 'lab', 'practical', 'oral'})
TERMS = frozenset({'first', 'second', 'summer'})
ROOM_KINDS = frozenset({'hall', 'lab'})
MAX_GROUPS = 16
MAX_JOINT_ROOMS = 3
ONE_DAY = timedelta(days=1)
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


class GenerationError(ValueError):
    def __init__(self, status, field, message):
        self.status = status
        self.field = field
        super().__init__(message)


def require(condition, field, message):
    if not condition:
        raise GenerationError('invalid', field, message)


def records(value, field):
    require(isinstance(value, list) and all(isinstance(row, dict) for row in value),
            field, 'Expected a list of records')
    return value


def identifier(value, field):
    require(isinstance(value, str) and bool(value.strip()), field, 'A stable record ID is required')
    return value


def indexed(rows, field):
    rows = records(rows, field)
    result = {identifier(row.get('id'), field): row for row in rows}
    require(len(result) == len(rows), field, 'Duplicate record ID')
    return result


def ids(value, field):
    require(isinstance(value, (list, tuple)), field, 'Expected a list of record IDs')
    answer = frozenset(identifier(item, field) for item in value)
    require(len(answer) == len(value), field, 'Duplicate reference')
    return answer


def positive(value, field, message):
    require(integer(value) and value > 0, field, message)
    return value


def selected(value, choices, field, message):
    require(isinstance(value, str) and value in choices, field, message)
    return value


def iso_date(value):
    try:
        result = date.fromisoformat(value)
    except (ValueError, TypeError):
        result = None
    require(result is not None and result.isoformat() == value, 'calendar',
            'Enter a calendar date in YYYY-MM-DD format')
    return result


def minute(value, endpoint=False):
    if endpoint and value == '24:00':
        return 1440
    if isinstance(value, str) and len(value) == 5 and value[2] == ':':
        hour, minutes = value.split(':')
        if (hour + minutes).isascii() and (hour + minutes).isdigit():
            h, m = int(hour), int(minutes)
            if h < 24 and m < 60:
                return 60 * h + m
    raise ValueError('Enter a time in HH:MM format')


def availability(rows, field):
    by_day = defaultdict(list)
    for row in records(rows, field):
        weekday = row.get('weekday')
        require(integer(weekday) and 0 <= weekday < 7, field, 'Weekday must be between 0 and 6')
        try:
            start, end = minute(row.get('start')), minute(row.get('end'), endpoint=True)
        except ValueError as exc:
            raise GenerationError('invalid', field, str(exc)) from exc
        require(end > start, field, 'Availability must end after it begins')
        by_day[weekday].append(Interval(start, end))
    return {weekday: merge(windows) for weekday, windows in by_day.items()}


def merge(windows):
    result = []
    for window in sorted(windows):
        if result and window.start <= result[-1].end:
            result[-1] = Interval(result[-1].start, max(window.end, result[-1].end))
        else:
            result.append(window)
    return tuple(result)


@dataclass(frozen=True)
class CivilBand:
    first: int
    last: int  # Inclusive local start minute.
    origin: int  # UTC minute corresponding to local minute zero for this band.


@dataclass(frozen=True)
class CivilDay:
    starts: tuple[CivilBand, ...]  # Only unambiguous local times.
    pieces: tuple[CivilBand, ...]  # All real minutes for opening interval coverage.

    def openings(self, windows):
        return merge(
            Interval(band.origin + max(band.first, window.start),
                     band.origin + min(band.last + 1, window.end))
            for band in self.pieces for window in windows
            if max(band.first, window.start) < min(band.last + 1, window.end)
        )


def civil_day(day, zone):
    midnight = datetime.combine(day, time.min)
    tomorrow = midnight + ONE_DAY
    offsets = {item.replace(tzinfo=zone, fold=fold).utcoffset()
               for item in (midnight, tomorrow) for fold in (0, 1)}
    if len(offsets) == 1:
        minutes = (midnight.replace(tzinfo=zone).astimezone(timezone.utc) - EPOCH).total_seconds() / 60
        if minutes.is_integer():
            row = (CivilBand(0, 1439, int(minutes)),)
            return CivilDay(row, row)

    all_minutes = defaultdict(list)
    unique_minutes = defaultdict(list)
    for local in range(1440):
        naive = midnight + timedelta(minutes=local)
        origins = set()
        for fold in (0, 1):
            utc = naive.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
            seconds = (utc - EPOCH).total_seconds()
            if not seconds % 60 and utc.astimezone(zone).replace(tzinfo=None) == naive:
                origins.add(int(seconds // 60) - local)
        for origin in origins:
            all_minutes[origin].append(local)
        if len(origins) == 1:
            unique_minutes[next(iter(origins))].append(local)

    def bands(by_origin):
        rows = []
        for origin, values in by_origin.items():
            first = last = values[0]
            for value in values[1:]:
                if value > last + 1:
                    rows.append(CivilBand(first, last, origin))
                    first = value
                last = value
            rows.append(CivilBand(first, last, origin))
        return tuple(sorted(rows, key=lambda band: (band.first, band.origin)))

    return CivilDay(bands(unique_minutes), bands(all_minutes))


@dataclass(frozen=True)
class Calendar:
    zone: str
    dates: dict[date, CivilDay]
    hours: dict[date, tuple[Interval, ...]]
    weeks: tuple[tuple[date, int], ...]
    windows: dict[str, tuple[date, date]]

    def resource_openings(self, weekly_hours):
        return merge(window for day, civil in self.dates.items()
                     for window in civil.openings(weekly_hours.get(day.weekday(), ())))


@dataclass(frozen=True)
class Requirement:
    course: str
    component: str
    kind: str
    duration: int
    frequency: int
    professor_ids: frozenset[str]
    room_kind: str
    parity: str
    students: frozenset[str]
    weeks: tuple[tuple[date, int], ...]
    dates: tuple[date, ...]
    windows: tuple[tuple[Interval, ...], ...]
    min_groups: int
    max_groups: int

    @property
    def key(self):
        return self.course, self.component

    @property
    def grouped(self):
        return self.kind in GROUPED


@dataclass(frozen=True)
class Inputs:
    term: str
    mode: str
    calendar: Calendar
    student_years: dict[str, int]
    rooms: tuple[Room, ...]
    professors: tuple[Professor, ...]
    requirements: tuple[Requirement, ...]
    reservations: tuple[Reservation, ...]


def calendar_for(row, mode, checkpoint):
    require(isinstance(row, dict), 'calendar', 'Set up the selected term calendar')
    start, end = iso_date(row.get('start_date')), iso_date(row.get('end_date'))
    require(start <= end, 'calendar', 'Term end must be on or after term start')
    zone_name = identifier(row.get('timezone'), 'calendar')
    try:
        zone = ZoneInfo(zone_name)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise GenerationError('invalid', 'calendar', 'Use a valid IANA term time zone') from exc
    hours = availability(row.get('hours'), 'calendar')
    require(hours, 'calendar', 'Enter working days and hours for this term')
    closed_dates = row.get('closed_dates', [])
    require(isinstance(closed_dates, list), 'calendar', 'Closed dates must be a list of dates')
    closed = {iso_date(value) for value in closed_dates}

    weeks = []
    if mode == 'teaching':
        for week in records(row.get('weeks'), 'calendar'):
            monday = iso_date(week.get('monday'))
            number = positive(week.get('number'), 'calendar', 'Academic week numbers must be positive')
            require(monday.weekday() == 0 and (start - monday).days <= 6 and monday <= end,
                    'calendar', 'Each teaching week must start on a Monday and intersect the term')
            weeks.append((monday, number))
        require(weeks, 'calendar', 'Enter the active academic teaching weeks')
        require(len({m for m, _ in weeks}) == len({n for _, n in weeks}) == len(weeks),
                'calendar', 'Academic week numbers and Mondays must be distinct')

    windows = {}
    for key, window in indexed(row.get('windows', []), 'calendar').items():
        first, last = iso_date(window.get('start_date')), iso_date(window.get('end_date'))
        require(start <= first <= last <= end, 'calendar', 'Component windows must fit within the term')
        windows[key] = first, last

    dates, working = {}, {}
    for offset in range((end - start).days + 1):
        checkpoint()
        day = start + timedelta(days=offset)
        if day in closed or day.weekday() not in hours:
            continue
        try:
            civil = civil_day(day, zone)
        except (OverflowError, ValueError) as exc:
            raise GenerationError('invalid', 'calendar', 'Term date is outside the supported civil time range') from exc
        dates[day] = civil
        working[day] = civil.openings(hours[day.weekday()])
    return Calendar(zone_name, dates, working, tuple(sorted(weeks)), windows)


def selection_window(component, calendar, calendars, mode):
    window_id = component.get('window_id')
    if window_id in (None, ''):
        require(mode != 'exams', 'courses', 'Assign an assessment window to every active exam component')
        return True, None
    window_id = identifier(window_id, 'courses')
    if window_id in calendar.windows:
        return True, calendar.windows[window_id]
    for row in calendars.values():
        if isinstance(row, dict) and isinstance(row.get('windows'), list) and any(
            isinstance(window, dict) and window.get('id') == window_id for window in row['windows']
        ):
            return False, None
    raise GenerationError('invalid', 'courses', 'Component references an unknown calendar window')


def read_inputs(setup, students, term, mode, reservations, checkpoint=lambda: None):
    selected(term, TERMS, 'calendar', 'Choose first, second, or summer term')
    selected(mode, {'teaching', 'exams'}, None, 'Choose teaching or examinations')
    require(isinstance(setup, dict), 'courses', 'Enter a college setup')
    courses = indexed(setup.get('courses'), 'courses')
    student_rows = indexed(students, 'students')
    require(student_rows, 'students', 'Add at least one student with registered courses')
    years, enrolled = {}, defaultdict(set)
    for key, row in student_rows.items():
        year = row.get('year')
        require(integer(year) and 1 <= year <= 4, 'students', 'Student year must be between 1 and 4')
        registrations = ids(row.get('courses'), 'students')
        require(registrations and registrations <= courses.keys(), 'students',
                'Student registrations must reference entered courses')
        years[key] = year
        for course in registrations:
            enrolled[course].add(key)

    calendars = setup.get('calendars')
    require(isinstance(calendars, dict), 'calendar', 'Set up the selected term calendar')
    calendar = calendar_for(calendars.get(term), mode, checkpoint)

    rooms = []
    for key, row in sorted(indexed(setup.get('rooms'), 'rooms').items()):
        checkpoint()
        kind = selected(row.get('kind'), ROOM_KINDS, 'rooms', 'Choose hall or lab for each room')
        capacity = positive(row.get('capacity'), 'rooms', 'Enter a positive capacity for every room')
        openings = calendar.resource_openings(availability(row.get('availability'), 'rooms'))
        rooms.append(Room(key, kind, capacity, openings))
    professors = []
    staff_availability = {}
    for key, row in sorted(indexed(setup.get('professors'), 'professors').items()):
        checkpoint()
        weekly_hours = availability(row.get('availability'), 'professors')
        staff_availability[key] = weekly_hours
        professors.append(Professor(key, calendar.resource_openings(weekly_hours)))

    @cache
    def date_windows(limit):
        dates = tuple(day for day in calendar.dates if limit is None or limit[0] <= day <= limit[1])
        by_week = defaultdict(list)
        for day in dates:
            by_week[day - timedelta(days=day.weekday())].extend(calendar.hours[day])
        return dates, {week: merge(rows) for week, rows in by_week.items()}

    requirements = []
    for course, attendees in sorted(enrolled.items()):
        checkpoint()
        components = indexed(courses[course].get('components'), 'courses')
        require(components, 'courses', f'Enter required components for enrolled course {course}')
        for key, component in sorted(components.items()):
            checkpoint()
            kind = selected(component.get('kind'), TEACHING | EXAMS, 'courses',
                            'Choose a valid teaching or assessment component')
            if kind not in (TEACHING if mode == 'teaching' else EXAMS):
                continue
            active, limit = selection_window(component, calendar, calendars, mode)
            if not active:
                continue
            duration = positive(component.get('duration'), 'courses', 'Enter a positive component duration')
            frequency = positive(component.get('frequency'), 'courses', 'Enter a positive component frequency')
            staff = ids(component.get('professor_ids'), 'professors')
            require(staff and staff <= staff_availability.keys(), 'professors',
                    'Assign entered professors to every active component')
            require(all(staff_availability[key] for key in staff), 'professors',
                    'Enter availability for every assigned professor')
            room_kind = selected(component.get('room_kind'), ROOM_KINDS, 'rooms',
                                 'Choose the room type required by each active component')
            parity = selected(component.get('week_pattern'), {'all', 'odd', 'even'}, 'courses',
                              'Choose all, odd, or even academic weeks')
            dates, by_week = date_windows(limit)
            if mode == 'teaching':
                weeks = tuple((monday, number) for monday, number in calendar.weeks
                              if (parity == 'all' or number % 2 == int(parity == 'odd'))
                              and (limit is None or (limit[0] - monday).days <= 6 and monday <= limit[1]))
                require(weeks, 'calendar', 'No active teaching weeks match a required component')
                windows = tuple(by_week.get(monday, ()) for monday, _ in weeks)
            else:
                # Dated assessments are scoped by their windows, including dates outside teaching weeks.
                parity, weeks = 'all', ()
                windows = (merge(window for day in dates for window in calendar.hours[day]),)

            capacities = sorted((room.capacity for room in rooms if room.kind == room_kind), reverse=True)
            label = f'{course}/{key}'
            if not capacities:
                raise GenerationError('infeasible', 'rooms', f'No {room_kind} room is available for {label}')
            if kind in GROUPED:
                min_groups = (len(attendees) + capacities[0] - 1) // capacities[0]
                max_groups = min(len(attendees), MAX_GROUPS)
                if min_groups > max_groups:
                    raise GenerationError('infeasible', 'rooms',
                                          f'{label} exceeds capacity with the {MAX_GROUPS}-group search bound')
            else:
                min_groups = max_groups = 1
                if sum(capacities[:MAX_JOINT_ROOMS]) < len(attendees):
                    raise GenerationError('infeasible', 'rooms',
                                          f'{label} exceeds capacity with the {MAX_JOINT_ROOMS}-room limit')
            requirements.append(Requirement(course, key, kind, duration, frequency, staff, room_kind, parity,
                                            frozenset(attendees), weeks, dates, windows, min_groups, max_groups))
    require(requirements, 'courses', 'No components in this term and mode match the current registrations')
    bookings = read_reservations(reservations, {r.id for r in rooms}, staff_availability.keys(), years.keys())
    return Inputs(term, mode, calendar, years, tuple(rooms), tuple(professors), tuple(requirements), bookings)


def read_reservations(rows, rooms, professors, students):
    try:
        index = indexed(list(rows), None)
    except TypeError as exc:
        raise GenerationError('invalid', None, 'Expected a list of resource reservations') from exc
    results = []
    for key, row in sorted(index.items()):
        try:
            window = Interval(row.get('start'), row.get('end'))
        except ValueError as exc:
            raise GenerationError('invalid', None, 'Reservation times must be positive-duration UTC minutes') from exc
        used_rooms = ids(row.get('rooms', ()), None) & rooms
        used_professors = ids(row.get('professors', ()), None) & professors
        used_students = ids(row.get('students', ()), None) & students
        if used_rooms or used_professors or used_students:
            # Namespacing preserves distinct IDs even if a reservation cites an occurrence ID.
            results.append(Reservation('reservation:' + key, window, used_rooms, used_professors, used_students))
    return tuple(results)
