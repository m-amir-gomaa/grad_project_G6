"""Joint CP-SAT placement and membership over exact local-minute ranges."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from time import monotonic

from .generation_domains import bookings_by_resource, choices_for
from .generation_inputs import GenerationError, MAX_JOINT_ROOMS
from .patterns import Slot
from .solver_runtime import load_cp_model


@dataclass(frozen=True)
class Solution:
    slots: dict[tuple[str, str, int, int], Slot]
    groups: dict[tuple[str, str, int], frozenset[str]]
    status: str


def solve(inputs, deadline):
    try:
        cp_model = load_cp_model()
    except RuntimeError as exc:
        raise GenerationError('failed', None, str(exc)) from exc

    def checkpoint():
        if monotonic() >= deadline:
            raise GenerationError('unknown', None, 'The time limit expired before finding a schedule')

    def domain(ranges):
        return cp_model.Domain.from_intervals([(row.start, row.end - 1) for row in ranges])

    model = cp_model.CpModel()
    bookings = bookings_by_resource(inputs.reservations)
    resource_intervals = defaultdict(list)
    active_groups, counted_groups, repeats = {}, [], {}
    room_capacities = {room.id: room.capacity for room in inputs.rooms}

    for requirement in inputs.requirements:
        checkpoint()
        key = requirement.key
        label = '/'.join(key)
        options = tuple(choices_for(inputs, requirement, bookings, checkpoint))
        if not options:
            raise GenerationError('infeasible', None,
                                  f'No open time and eligible room match {label} and its assigned professors')
        possible_rooms = sorted({room for option in options for room in option.by_room})
        waiting = sorted(requirement.students)
        capacities = {room: min(len(waiting), room_capacities[room]) for room in possible_rooms}
        memberships = {student: [] for student in waiting}
        previous_active = previous_size = None
        for group in range(1, requirement.max_groups + 1):
            checkpoint()
            group_key = (*key, group)
            name = f'{label}/{group}'
            active = model.new_bool_var(name)
            if group <= requirement.min_groups:
                model.add(active == 1)
            if previous_active is not None:
                model.add(active <= previous_active)
            previous_active = active
            if requirement.grouped and requirement.max_groups > 1:
                members = {s: model.new_bool_var(f'{name}:{s}') for s in waiting}
                size = sum(members.values())
                model.add(size >= active)
                capacity = max(capacities.values())
                model.add(size <= capacity * active)
                if previous_size is not None:
                    model.add(size <= previous_size)
                previous_size = size
                for student, present in members.items():
                    memberships[student].append(present)
                counted_groups.append(active)
            else:
                members = dict.fromkeys(waiting, active)
                size = len(waiting) * active
            active_groups[group_key] = active, members
            last_order = None
            for repeat in range(1, requirement.frequency + 1):
                checkpoint()
                prefix = f'{name}/{repeat}'
                start = model.new_int_var(0, 1439, f'{prefix}:local')
                dates = [model.new_bool_var(f'{prefix}:date:{i}') for i in range(len(options))]
                model.add(sum(dates) == active)
                room_vars = {r: model.new_bool_var(f'{prefix}:room:{r}') for r in possible_rooms}
                room_limit = 1 if requirement.grouped else MAX_JOINT_ROOMS
                model.add(sum(room_vars.values()) >= active)
                model.add(sum(room_vars.values()) <= room_limit * active)
                seats = sum(capacities[r] * use for r, use in room_vars.items())
                model.add(seats >= size)
                if not requirement.grouped:
                    for room, chosen in room_vars.items():
                        model.add(seats - capacities[room] < len(waiting)).only_enforce_if(chosen)

                for choice, option in zip(dates, options, strict=True):
                    model.add_linear_expression_in_domain(start, domain(option.starts)).only_enforce_if(choice)
                    for room, chosen in room_vars.items():
                        ranges = option.by_room.get(room)
                        if ranges:
                            model.add_linear_expression_in_domain(start, domain(ranges)).only_enforce_if(choice, chosen)
                        else:
                            model.add_bool_or(~choice, ~chosen)
                order = start + 1440 * sum(index * choice for index, choice in enumerate(dates))
                if last_order is not None:
                    model.add(order > last_order).only_enforce_if(active)
                last_order = order

                for copy, origins in enumerate(zip(*(option.origins for option in options), strict=True)):
                    checkpoint()
                    utc_start = model.new_int_var(min(origins), max(origins) + 1439, f'{prefix}:utc:{copy}')
                    for choice, origin in zip(dates, origins, strict=True):
                        model.add(utc_start == start + origin).only_enforce_if(choice)
                    default = model.new_optional_fixed_size_interval_var(
                        utc_start, requirement.duration, active, f'{prefix}:event:{copy}')
                    for professor in requirement.professor_ids:
                        resource_intervals['professor', professor].append(default)
                    for room, chosen in room_vars.items():
                        meeting = model.new_optional_fixed_size_interval_var(
                            utc_start, requirement.duration, chosen, f'{prefix}:{room}:{copy}')
                        resource_intervals['room', room].append(meeting)
                    for student, attending in members.items():
                        meeting = default
                        if attending is not active:
                            meeting = model.new_optional_fixed_size_interval_var(
                                utc_start, requirement.duration, attending, f'{prefix}:{student}:{copy}')
                        resource_intervals['student', student].append(meeting)
                repeats[*group_key, repeat] = start, dates, options, room_vars

        for options_for_student in memberships.values():
            if options_for_student:
                model.add_exactly_one(options_for_student)

    for resource, intervals in sorted(resource_intervals.items()):
        checkpoint()
        # Immutable reservations for one resource may already overlap. Their union
        # blocks exactly the same minutes without making the model inconsistent.
        if resource[0] == 'student':
            intervals.extend(model.new_fixed_size_interval_var(w.start, w.end - w.start, 'reserved')
                             for w in bookings.get(resource, ()))
        if len(intervals) > 1:
            model.add_no_overlap(intervals)
    if counted_groups:
        model.minimize(sum(counted_groups))
    solver = cp_model.CpSolver()
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise GenerationError('unknown', None, 'The time limit expired before finding a schedule')
    solver.parameters.max_time_in_seconds = remaining
    solver.parameters.num_search_workers = 1
    result = solver.solve(model)
    if result == cp_model.INFEASIBLE:
        raise GenerationError('infeasible', None, 'No schedule satisfies these inputs within the modeled group and room bounds')
    if result == cp_model.UNKNOWN:
        raise GenerationError('unknown', None, 'The time limit expired before finding a schedule')
    if result not in (cp_model.FEASIBLE, cp_model.OPTIMAL):
        raise GenerationError('failed', None, f'Solver failed with status {solver.status_name(result)}')

    groups = {key: frozenset(s for s, present in members.items() if solver.boolean_value(present))
              for key, (active, members) in active_groups.items() if solver.boolean_value(active)}
    slots = {}
    for key, (start, dates, options, room_vars) in repeats.items():
        if key[:-1] in groups:
            day = next(option.day for chosen, option in zip(dates, options, strict=True)
                       if solver.boolean_value(chosen))
            rooms = tuple(room for room, chosen in room_vars.items() if solver.boolean_value(chosen))
            slots[key] = Slot(day, solver.value(start), rooms)
    return Solution(slots, groups, solver.status_name(result).lower())
