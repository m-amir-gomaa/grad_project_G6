"""Generate a validated joint timetable and adapt it to the existing editor."""
from __future__ import annotations

from collections import defaultdict
from functools import cache
from hashlib import sha256
from itertools import chain, combinations, islice, zip_longest
import json
import math
from time import monotonic

from .editing import Occurrence, Problem, integer, placement, validate
from .generation_domains import bookings_by_resource, choices_for, exclude_reservations, intersection
from .generation_inputs import (
    GenerationError, MAX_GROUPS, MAX_JOINT_ROOMS, ids, indexed, merge, read_inputs, require,
)
from .generation_solver import solve
from .patterns import (
    Member, Plan, Series, Slot, civil, pattern_errors, series_moves, series_slot,
)

MAX_BROADER_SLOTS = 20


def pattern_id(inputs, requirement, group, repeat):
    identity = (inputs.term, inputs.mode, *requirement.key, group, repeat)
    return 'p-' + sha256(json.dumps(identity, ensure_ascii=True).encode()).hexdigest()


def make_series(inputs, requirement, key):
    if requirement.weeks:
        members = tuple(Member(f'{key}:week:{number}', monday, number) for monday, number in requirement.weeks)
        return Series(key, inputs.calendar.zone, members, 'weekly', requirement.parity)
    # A dated appointment's identity follows it when edited into another window date.
    member = Member(f'{key}:dated', requirement.dates[0])
    return Series(key, inputs.calendar.zone, (member,), 'dated')


def slot_json(slot):
    return {'day': slot.day, 'minute': slot.minute, 'rooms': list(slot.rooms)}


def dated_json(series, member, start, end):
    return {'id': member.occurrence, 'date': civil(start, series.timezone).date().isoformat(),
            'start': start, 'end': end, 'week': member.teaching_week}


def student_years(inputs, attendees):
    return sorted({inputs.student_years[s] for s in attendees})


def generate(setup, students, term, mode, reservations=(), seconds=20):
    """Return a JSON-compatible schedule checked against the editor and entered inputs."""
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or seconds <= 0:
        raise GenerationError('invalid', None, 'A positive finite generation time limit is required')
    deadline = monotonic() + seconds

    def checkpoint():
        if monotonic() >= deadline:
            raise GenerationError('unknown', None, 'The time limit expired while preparing the schedule')

    reservations = tuple_reservations(reservations)
    inputs = read_inputs(setup, students, term, mode, reservations, checkpoint)
    solution = solve(inputs, deadline)
    try:
        result = assemble(inputs, solution, seconds)
        rebuild(setup, students, term, mode, result, reservations)
    except (ValueError, KeyError) as exc:
        field = exc.field if isinstance(exc, GenerationError) else None
        raise GenerationError('failed', field, f'Generated schedule failed validation: {exc}') from exc
    return result


def tuple_reservations(reservations):
    try:
        return tuple(reservations)
    except TypeError as exc:
        raise GenerationError('invalid', None, 'Expected a list of resource reservations') from exc


def assemble(inputs, solution, seconds):
    rows = []
    by_requirement = {req.key: req for req in inputs.requirements}
    for identity, slot in sorted(solution.slots.items()):
        course, component, group, repeat = identity
        req = by_requirement[course, component]
        key = pattern_id(inputs, req, group, repeat)
        series = make_series(inputs, req, key)
        attendees = solution.groups[course, component, group]
        moves = series_moves(series, slot)
        rows.append({
            'id': key, 'course_id': course, 'component_id': component, 'kind': req.kind,
            'group': group, 'years': student_years(inputs, attendees), 'student_ids': sorted(attendees),
            'professor_ids': sorted(req.professor_ids), 'duration': req.duration, 'week_pattern': req.parity,
            'slot': slot_json(slot),
            'occurrences': [dated_json(series, member, move.start, move.start + req.duration)
                            for member, move in zip(series.members, moves, strict=True)],
        })
    return {
        'patterns': rows,
        'statistics': {
            'solver_status': solution.status,
            'solver_time_limit_seconds': seconds,
            'start_resolution_minutes': 1,
            'max_groups_per_component': MAX_GROUPS,
            'max_rooms_per_joint_session': MAX_JOINT_ROOMS,
            'max_rooms_per_group_session': 1,
            'max_broader_slots_per_pattern': MAX_BROADER_SLOTS,
            'patterns': len(rows),
            'occurrences': sum(len(row['occurrences']) for row in rows),
            'students': len({student for row in rows for student in row['student_ids']}),
            'components': [
                {'course_id': req.course, 'component_id': req.component,
                 'minimum_groups': req.min_groups, 'maximum_groups': req.max_groups,
                 'group_sizes': [len(members) for key, members in sorted(solution.groups.items())
                                 if key[:2] == req.key]}
                for req in inputs.requirements
            ],
        },
    }


def audit(condition, message):
    require(condition, None, message)


def rows_by_requirement(inputs, result):
    audit(isinstance(result, dict), 'Saved schedule must contain pattern records')
    requirements = {req.key for req in inputs.requirements}
    groups = defaultdict(lambda: defaultdict(dict))
    for key, row in indexed(result.get('patterns'), None).items():
        course, component = row.get('course_id'), row.get('component_id')
        audit(isinstance(course, str) and isinstance(component, str) and (course, component) in requirements,
              'Saved pattern references an unexpected course component')
        group = row.get('group')
        audit(integer(group) and group >= 1, 'Saved pattern has an invalid group number')
        groups[course, component][group][key] = row
    audit(set(groups) == requirements, 'Saved schedule is missing a required course component')
    return groups


def check_pattern(inputs, req, row, series, attendees):
    audit(row.get('kind') == req.kind and row.get('week_pattern') == req.parity,
          'Saved pattern activity or academic parity does not match setup')
    duration = row.get('duration')
    audit(integer(duration) and duration == req.duration, 'Saved pattern has the wrong duration')
    audit(ids(row.get('professor_ids'), None) == req.professor_ids, 'Saved pattern changed its fixed professors')
    years = row.get('years')
    audit(isinstance(years, list) and all(integer(year) for year in years)
          and sorted(years) == student_years(inputs, attendees), 'Saved pattern has incorrect student years')

    raw_slot = row.get('slot')
    audit(isinstance(raw_slot, dict), 'Saved pattern is missing its placement')
    day, minute = raw_slot.get('day'), raw_slot.get('minute')
    if series.kind == 'weekly':
        audit(integer(day) and 0 <= day < 7, 'Saved teaching pattern has an invalid weekday')
    else:
        audit(isinstance(day, str) and day in {value.isoformat() for value in req.dates},
              'Saved assessment date is outside its permitted dates')
    try:
        slot = Slot(day, minute, tuple(ids(raw_slot.get('rooms'), None)))
        moves = series_moves(series, slot)
    except ValueError as exc:
        raise GenerationError('invalid', None, f'Invalid saved slot: {exc}') from exc
    occurrences = indexed(row.get('occurrences'), None)
    audit(len(occurrences) == len(series.members), 'Saved pattern has the wrong number of occurrences')
    for member, move in zip(series.members, moves, strict=True):
        actual = occurrences.get(member.occurrence)
        expected = dated_json(series, member, move.start, move.start + req.duration)
        audit(actual is not None and all(field in actual and actual[field] == value
                                         and (not integer(value) or integer(actual[field]))
                                         for field, value in expected.items()),
              'Saved occurrence does not match its pattern time, date, academic week, or duration')
    return slot, moves


def rebuild(setup, students, term, mode, result, reservations=(), *, include_domains=True):
    """Reconstruct expected requirements, verify the full saved result, and build an editable plan."""
    inputs = read_inputs(setup, students, term, mode, reservations)
    by_requirement = rows_by_requirement(inputs, result)

    @cache
    def eligible_rooms(kind, size, single):
        rooms = tuple(room for room in inputs.rooms if room.kind == kind)
        max_rooms = 1 if single else min(len(rooms), MAX_JOINT_ROOMS)
        return tuple(tuple(room.id for room in combo)
                     for count in range(1, max_rooms + 1) for combo in combinations(rooms, count)
                     if sum(room.capacity for room in combo) >= size)

    events, series, checked_moves, editor_rows = [], [], [], []
    for req in inputs.requirements:
        groups = by_requirement[req.key]
        count = len(groups)
        audit(req.min_groups <= count <= req.max_groups and set(groups) == set(range(1, count + 1)),
              'Saved component groups do not meet the expected group bounds')
        covered = set()
        for group, patterns in sorted(groups.items()):
            audit(len(patterns) == req.frequency, 'Saved group does not meet the required frequency')
            group_members = None
            for repeat in range(1, req.frequency + 1):
                key = pattern_id(inputs, req, group, repeat)
                audit(key in patterns, 'Saved pattern is missing an expected stable identity')
                row = patterns[key]
                attendees = ids(row.get('student_ids'), None)
                audit(attendees and attendees <= req.students, 'Saved group has missing or unexpected students')
                if group_members is None:
                    group_members = attendees
                    audit(not (covered & attendees), 'A student appears in more than one group for the component')
                    covered.update(attendees)
                audit(attendees == group_members, 'Saved group membership changes between required repetitions')
                if not req.weeks:
                    audit(bool(req.dates), 'Saved assessment has no eligible dates')
                current = make_series(inputs, req, key)
                slot, moves = check_pattern(inputs, req, row, current, attendees)
                rooms = eligible_rooms(req.room_kind, len(attendees), req.grouped)
                audit(bool(rooms), 'Saved group exceeds eligible room capacity')
                for member, windows in zip(current.members, req.windows, strict=True):
                    events.append(Occurrence(member.occurrence, req.course, req.component, req.duration,
                                             attendees, req.professor_ids, windows, frozenset({req.room_kind}),
                                             rooms, years=frozenset(student_years(inputs, attendees))))
                series.append(current)
                checked_moves.extend(moves)
                editor_rows.append((req, key, attendees, slot, rooms))
        audit(covered == req.students, 'Saved component does not cover every enrolled student')

    try:
        base = Problem(tuple(events), inputs.rooms, inputs.professors, inputs.reservations)
        placements = {move.occurrence: placement(base, move.occurrence, move.start, move.rooms)
                      for move in checked_moves}
        plan = Plan(base, tuple(series))
    except ValueError as exc:
        raise GenerationError('invalid', None, f'Invalid saved assignment: {exc}') from exc
    audit_placements(plan, placements)
    if include_domains:
        plan = Plan(base, plan.series, edit_domains(inputs, editor_rows))
    return plan, placements


def audit_placements(plan, placements):
    violations = (*validate(plan.base, placements), *pattern_errors(plan, placements))
    if violations:
        problem = violations[0]
        resource = f' ({problem.resource})' if problem.resource else ''
        raise GenerationError('invalid', None, f'Assignment violates {problem.code}{resource}')


def edit_domains(inputs, rows):
    bookings = bookings_by_resource(inputs.reservations)
    requirements = {req.key: req for req in inputs.requirements}

    @cache
    def choices(key):
        return tuple(choices_for(inputs, requirements[key], bookings))

    anchors = defaultdict(set)
    for req, _, _, old, _ in rows:
        anchors[old.day].update((old.minute, old.minute + req.duration))

    domains = []
    for req, key, attendees, old, room_options in rows:
        conflicts = merge(window for student in attendees for window in bookings.get(('student', student), ()))
        choices_by_day = sorted(choices(req.key), key=lambda option: (option.day != old.day, option.day))
        options = (room_samples(option, room_options, conflicts, old, req.duration, anchors[option.day])
                   for option in choices_by_day)
        # Round-robin across dates before trying every room group on one date.
        candidates = tuple(islice((sample for line in zip_longest(*options) for sample in line if sample),
                                  MAX_BROADER_SLOTS))
        domain = {old: None}
        for slot in (slot for line in zip_longest(*candidates) for slot in line if slot):
            domain[slot] = None
            if len(domain) >= MAX_BROADER_SLOTS:
                break
        domains.append((key, tuple(domain)))
    return tuple(domains)


def room_samples(option, room_options, conflicts, old, duration, anchors):
    free = exclude_reservations(option.starts, conflicts, option.origins, duration)
    for rooms in chain((old.rooms,), (r for r in room_options if r != old.rooms)):
        starts = free
        for room in rooms:
            starts = intersection(starts, option.by_room.get(room, ()))
            if not starts:
                break
        if starts:
            yield iter_samples(option.day, rooms, starts, old, duration, anchors)


def iter_samples(day, rooms, starts, old, duration, anchors):
    # Boundary times, nearby existing classes and a coarse sample are enough
    # for bounded rearrangement. Direct edits use unrestricted exact minutes.
    samples = set()
    targets = {old.minute, old.minute - duration, old.minute + duration, *anchors,
               *(anchor - duration for anchor in anchors)}
    for interval in starts:
        first, last = interval.start, interval.end - 1
        samples.update((first, last))
        samples.update(max(first, min(last, minute)) for minute in targets)
        samples.update(range(-(-first // 15) * 15, last + 1, 15))
    for minute in sorted(samples, key=lambda minute: (abs(minute - old.minute), minute)):
        yield Slot(day, minute, rooms)


def project_result(result, plan, placements):
    """Project a validated editor state back to the persisted result shape."""
    audit_placements(plan, placements)
    series = {item.id: item for item in plan.series}
    rows = indexed(result.get('patterns'), None)
    audit(set(series) == set(rows), 'Edited plan does not cover the saved result')
    projected = []
    for key, row in rows.items():
        current = series[key]
        old_occurrences = indexed(row.get('occurrences'), None)
        audit(set(old_occurrences) == {m.occurrence for m in current.members},
              'Edited plan does not cover the saved occurrence identities')
        occurrences = []
        for member in current.members:
            assignment = placements[member.occurrence]
            occurrences.append({**old_occurrences[member.occurrence],
                                **dated_json(current, member, assignment.start, assignment.end)})
        projected.append({**row, 'slot': slot_json(series_slot(current, placements)), 'occurrences': occurrences})
    return {**result, 'patterns': projected}
