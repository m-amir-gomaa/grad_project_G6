"""Integer-minute candidate ranges shared by generation and broader edits."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta

from .editing import Interval
from .generation_inputs import merge


@dataclass(frozen=True)
class DayChoices:
    day: int | str
    origins: tuple[int, ...]
    starts: tuple[Interval, ...]
    by_room: dict[str, tuple[Interval, ...]]


def intersection(left, right):
    rows = []
    i = j = 0
    while i < len(left) and j < len(right):
        a, b = left[i], right[j]
        first, last = max(a.start, b.start), min(a.end, b.end)
        if first < last:
            rows.append(Interval(first, last))
        if a.end < b.end:
            i += 1
        else:
            j += 1
    return tuple(rows)


def subtract(ranges, blocked):
    result = []
    for row in ranges:
        first = row.start
        for window in blocked:
            if window.end <= first:
                continue
            if window.start >= row.end:
                break
            if first < window.start:
                result.append(Interval(first, window.start))
            first = max(first, window.end)
        if first < row.end:
            result.append(Interval(first, row.end))
    return tuple(result)


def available_starts(ranges, openings, origins, duration):
    for origin, windows in zip(origins, openings, strict=True):
        if not ranges:
            break
        local = tuple(Interval(w.start - origin, w.end - origin - duration + 1)
                      for w in windows if w.end - w.start >= duration)
        ranges = intersection(ranges, local)
    return ranges


def exclude_reservations(ranges, windows, origins, duration):
    blocked = merge(Interval(w.start - origin - duration + 1, w.end - origin)
                    for origin in origins for w in windows)
    return subtract(ranges, blocked)


def bookings_by_resource(reservations):
    windows = defaultdict(list)
    for booking in reservations:
        for kind, resources in (('room', booking.rooms), ('professor', booking.professors),
                                ('student', booking.students)):
            for resource in resources:
                windows[kind, resource].append(booking.window)
    return {resource: merge(rows) for resource, rows in windows.items()}


def day_bands(civil_days):
    bands = [civil.starts for civil in civil_days]
    edges = sorted({edge for rows in bands for row in rows for edge in (row.first, row.last + 1)})
    for first, end in zip(edges, edges[1:]):
        matches = [next((band.origin for band in rows if band.first <= first <= band.last), None)
                   for rows in bands]
        if None not in matches:
            yield (Interval(first, end),), tuple(matches)


def choices_for(inputs, requirement, bookings, checkpoint=lambda: None):
    allowed = set(requirement.dates)
    calendar = inputs.calendar
    professor_hours = tuple(p.openings for p in inputs.professors if p.id in requirement.professor_ids)
    staff_blocked = merge(w for key in requirement.professor_ids for w in bookings.get(('professor', key), ()))
    rooms = tuple(room for room in inputs.rooms if room.kind == requirement.room_kind)
    if requirement.weeks:
        days = ((weekday, tuple(monday + timedelta(days=weekday) for monday, _ in requirement.weeks))
                for weekday in range(7))
    else:
        days = ((day.isoformat(), (day,)) for day in requirement.dates)
    for day, dates in days:
        checkpoint()
        if not all(value in allowed for value in dates):
            continue
        for ranges, origins in day_bands(tuple(calendar.dates[value] for value in dates)):
            ranges = available_starts(ranges, requirement.windows, origins, requirement.duration)
            for openings in professor_hours:
                ranges = available_starts(ranges, (openings,) * len(origins), origins, requirement.duration)
            ranges = exclude_reservations(ranges, staff_blocked, origins, requirement.duration)
            if not ranges:
                continue
            by_room = {}
            for room in rooms:
                room_starts = available_starts(ranges, (room.openings,) * len(origins), origins, requirement.duration)
                room_starts = exclude_reservations(
                    room_starts, bookings.get(('room', room.id), ()), origins, requirement.duration)
                if room_starts:
                    by_room[room.id] = room_starts
            if by_room:
                yield DayChoices(day, origins, ranges, by_room)
