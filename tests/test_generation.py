"""Generation regressions using the public adapter and the existing editor."""
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import date
import json
import unittest

from timetabling import editing, patterns
from timetabling.generation import GenerationError, generate, project_result, rebuild


def hours(days=(0,), start='09:00', end='12:00'):
    return [{'weekday': day, 'start': start, 'end': end} for day in days]


def room(key, kind='hall', capacity=20, availability=None):
    return {'id': key, 'name': key, 'kind': kind, 'capacity': capacity, 'building': '', 'floor': '',
            'availability': hours() if availability is None else availability}


def professor(key, availability=None):
    return {'id': key, 'name': key, 'availability': hours() if availability is None else availability}


def component(key, kind='lecture', staff='p1', duration=37, frequency=1, kind_of_room='hall',
              parity='all', window=None):
    data = {'id': key, 'kind': kind, 'duration': duration, 'frequency': frequency,
            'professor_ids': [staff], 'room_kind': kind_of_room, 'week_pattern': parity}
    if window:
        data['window_id'] = window
    return data


def course(key, *components):
    return {'id': key, 'name': key, 'components': list(components)}


def student(key, year, *courses):
    return {'id': key, 'year': year, 'courses': list(courses)}


def calendar(start='2027-04-26', end='2027-05-16', working=None, weeks=None, closed=(), windows=()):
    return {'start_date': start, 'end_date': end, 'timezone': 'Africa/Cairo',
            'hours': hours() if working is None else working,
            'weeks': [{'monday': monday, 'number': n} for monday, n in (
                [('2027-04-26', 5), ('2027-05-03', 6), ('2027-05-10', 7)] if weeks is None else weeks)],
            'closed_dates': list(closed), 'windows': list(windows)}


def setup(courses, rooms, professors, term='first', term_calendar=None):
    return {'title': 'جدول تجريبي', 'courses': courses, 'rooms': rooms, 'professors': professors,
            'calendars': {term: calendar() if term_calendar is None else term_calendar}}


def utc(day, minute):
    return patterns.local_minute(date.fromisoformat(day), minute, 'Africa/Cairo')


class GenerationTests(unittest.TestCase):
    def assert_editor_valid(self, data, students, result, term='first', mode='teaching', reservations=()):
        plan, placements = rebuild(data, students, term, mode, result, reservations)
        self.assertEqual(editing.validate(plan.base, placements), ())
        self.assertEqual(patterns.pattern_errors(plan, placements), ())
        self.assertTrue(patterns.PatternEditor(plan, placements).state().valid)
        self.assertEqual(project_result(result, plan, placements), result)
        return plan, placements

    def test_odd_academic_weeks_dst_closures_and_exact_minute_move(self):
        available = hours((0, 1))
        data = setup([course('C001', component('lecture', parity='odd', frequency=2))],
                     [room('hall', availability=hours((0, 1), '09:00', '10:00')
                          + hours((0, 1), '10:00', '12:00'))],
                     [professor('p1', available)],
                     term_calendar=calendar(working=available, closed=['2027-05-11']))
        students = [student('s1', 1, 'C001'), student('s2', 4, 'C001')]
        result = generate(data, students, 'first', 'teaching')
        self.assertEqual(result, generate(data, list(reversed(students)), 'first', 'teaching'))
        self.assertEqual(len(result['patterns']), 2)
        for row in result['patterns']:
            self.assertEqual(row['years'], [1, 4])
            self.assertEqual(row['slot']['day'], 0)
            self.assertEqual([o['week'] for o in row['occurrences']], [5, 7])
            self.assertEqual([o['date'] for o in row['occurrences']], ['2027-04-26', '2027-05-10'])
            self.assertEqual(row['occurrences'][1]['start'] - row['occurrences'][0]['start'], 14 * 1440 - 60)
            self.assertTrue(all(o['end'] - o['start'] == 37 for o in row['occurrences']))

        plan, places = self.assert_editor_valid(data, students, json.loads(json.dumps(result)))
        editor = patterns.PatternEditor(plan, places)
        left, right = result['patterns']
        # Position the other repetition away from the test's exact-minute target.
        safe = next(t for t in range(540, 684) if abs(t - left['slot']['minute']) >= 37 and abs(t - 607) >= 37)
        editor.commit_intent(patterns.Intent('move', right['id'], target=patterns.Slot(0, safe, ('hall',))), 0, 0)
        move = patterns.Intent('move', left['id'], target=patterns.Slot(0, 607, ('hall',)))
        changed = editor.commit_intent(move, 1, 0)
        projected = project_result(result, plan, dict(changed.placements))
        self.assertEqual(projected['patterns'][0]['slot']['minute'], 607)
        self.assertEqual(projected['patterns'][0]['occurrences'][0]['start'], utc('2027-04-26', 607))
        self.assertEqual(projected['patterns'][0]['occurrences'][1]['start'], utc('2027-05-10', 607))
        self.assert_editor_valid(data, students, projected)
        blocked = editor.preview_intent(
            patterns.Intent('move', left['id'], target=patterns.Slot(1, 607, ('hall',))), 2, 0)
        self.assertFalse(blocked.valid)
        self.assertIn('calendar', {violation.code for violation in blocked.violations})
        self.assertTrue(all(o.starts is None for o in plan.base.occurrences))
        self.assertTrue(all(choices and len(choices) <= result['statistics']['max_broader_slots_per_pattern']
                            for _, choices in plan.domains))

    def test_joint_fixed_staff_and_cross_year_membership_at_every_repetition(self):
        early, late = hours((0, 1), '09:00', '09:43'), hours((0, 1), '10:00', '10:43')
        working = early + late
        data = setup([
            course('C001', component('lab', 'lab', 'lab-teacher', 43, 2, 'lab')),
            course('C002', component('lecture', staff='late-teacher', duration=43, frequency=2)),
            course('C003', component('lecture', staff='early-teacher', duration=43, frequency=2)),
        ], [room('lab', 'lab', 2, working), room('hall', availability=working)],
            [professor('lab-teacher', working), professor('late-teacher', late),
             professor('early-teacher', early)], term_calendar=calendar(working=working))
        students = [student('s1', 1, 'C001', 'C002'), student('s2', 2, 'C001', 'C003'),
                    student('s3', 3, 'C001', 'C003'), student('s4', 4, 'C001', 'C002')]
        result = generate(data, students, 'first', 'teaching')
        labs = defaultdict(list)
        for pattern in result['patterns']:
            if pattern['course_id'] == 'C001':
                labs[pattern['group']].append(pattern)
        self.assertEqual(len(labs), 2)
        self.assertEqual({tuple(rows[0]['student_ids']) for rows in labs.values()}, {('s1', 's4'), ('s2', 's3')})
        for rows in labs.values():
            members = rows[0]['student_ids']
            self.assertEqual([row['student_ids'] for row in rows], [members, members])
            self.assertEqual({row['slot']['day'] for row in rows}, {0, 1})
            self.assertEqual({row['slot']['minute'] for row in rows}, {540 if members[0] == 's1' else 600})
            self.assertEqual({tuple(row['professor_ids']) for row in rows}, {('lab-teacher',)})
        self.assert_editor_valid(data, students, result)

        def change_one_repetition(saved):
            row = next(item for item in saved['patterns'] if item['course_id'] == 'C001')
            row['student_ids'], row['years'] = ['s1', 's2'], [1, 2]

        def wrong_group(saved):
            saved['patterns'][0]['group'] = 3

        def wrong_professor(saved):
            saved['patterns'][0]['professor_ids'] = ['early-teacher']

        def drop_repetition(saved):
            saved['patterns'].pop(0)

        def wrong_occurrence(saved):
            saved['patterns'][0]['occurrences'][0]['end'] += 1

        for corrupt in (change_one_repetition, wrong_group, wrong_professor, drop_repetition, wrong_occurrence):
            with self.subTest(corruption=corrupt.__name__):
                copy = deepcopy(result)
                corrupt(copy)
                with self.assertRaises(GenerationError) as exc:
                    rebuild(data, students, 'first', 'teaching', copy)
                self.assertEqual(exc.exception.status, 'invalid')

    def test_exams_use_dated_windows_and_cover_every_students_required_sittings(self):
        exam_days = (0, 1, 2)
        working = hours(exam_days)
        windows = [{'id': 'assess', 'name': 'الاختبارات', 'start_date': '2027-05-03', 'end_date': '2027-05-05'}]
        for term in ('second', 'summer'):
            with self.subTest(term=term):
                data = setup([
                    course('C001', component('practical', 'practical', 'p1', 31, 2, 'lab', window='assess'),
                           component('final', 'final', 'p2', 47, 2, window='assess')),
                ], [room('lab', 'lab', 2, working), room('hall-a', capacity=2, availability=working),
                    room('hall-b', capacity=2, availability=working)],
                    [professor('p1', working), professor('p2', working)], term=term,
                    term_calendar=calendar(working=working, weeks=[], closed=['2027-05-04'], windows=windows))
                students = [student(f's{i}', i, 'C001') for i in (1, 2, 3)]
                reservation = {'id': 'saved', 'start': utc('2027-05-03', 540), 'end': utc('2027-05-03', 560),
                               'rooms': ['hall-a', 'retired-room'], 'professors': ['former-staff'],
                               'students': ['s1', 'former-student']}
                result = generate(data, students, term, 'exams', [reservation])
                attendance = Counter()
                for row in result['patterns']:
                    self.assertIn(row['slot']['day'], {'2027-05-03', '2027-05-05'})
                    occurrence, = row['occurrences']
                    self.assertIsNone(occurrence['week'])
                    self.assertEqual(occurrence['date'], row['slot']['day'])
                    self.assertEqual(occurrence['end'] - occurrence['start'], row['duration'])
                    if row['kind'] == 'final':
                        self.assertEqual(row['slot']['rooms'], ['hall-a', 'hall-b'])
                    for student_id in row['student_ids']:
                        attendance[row['kind'], student_id] += 1
                self.assertEqual(attendance, {(kind, s['id']): 2 for kind in ('final', 'practical') for s in students})

                plan, places = self.assert_editor_valid(data, students, result, term, 'exams', [reservation])
                selected = result['patterns'][0]
                editor = patterns.PatternEditor(plan, places)
                new_day = '2027-05-03' if selected['slot']['day'] == '2027-05-05' else '2027-05-05'
                for minute in range(561, 674):
                    move = patterns.Intent('move', selected['id'],
                                          target=patterns.Slot(new_day, minute, tuple(selected['slot']['rooms'])))
                    preview = editor.preview_intent(move, 0, 0)
                    if preview.valid:
                        break
                self.assertTrue(preview.valid)
                projected = project_result(result, plan, dict(preview.placements))
                new = projected['patterns'][0]
                self.assertEqual(new['occurrences'][0]['id'], selected['occurrences'][0]['id'])
                self.assertEqual(new['occurrences'][0]['date'], new_day)
                self.assert_editor_valid(data, students, projected, term, 'exams', [reservation])

    def test_saved_reservations_reject_otherwise_plausible_assignments(self):
        exact_opening = hours(end='09:37')
        data = setup([course('C001', component('lecture'))], [room('hall', availability=exact_opening)],
                     [professor('p1', exact_opening)], term_calendar=calendar(working=exact_opening))
        students = [student('s1', 3, 'C001')]
        result = generate(data, students, 'first', 'teaching')
        start = utc('2027-05-03', 540)
        for field, key in [('rooms', 'hall'), ('professors', 'p1'), ('students', 's1')]:
            with self.subTest(resource=field):
                booked = {'id': result['patterns'][0]['occurrences'][1]['id'],
                          'start': start + 36, 'end': start + 39, field: [key]}
                with self.assertRaisesRegex(GenerationError, 'overlap'):
                    rebuild(data, students, 'first', 'teaching', result, [booked])
                with self.assertRaises(GenerationError) as exc:
                    generate(data, students, 'first', 'teaching', [booked])
                self.assertEqual(exc.exception.status, 'infeasible')
                booked['start'] = start + 37
                self.assert_editor_valid(data, students, result, reservations=[booked])

    def test_invalid_inputs_and_bounded_timeout_have_distinct_statuses(self):
        data = setup([course('C001', component('lecture'))], [room('hall')], [professor('p1')])
        students = [student('s1', 2, 'C001')]
        with self.assertRaises(GenerationError) as exc:
            generate(data, [], 'first', 'teaching')
        self.assertEqual((exc.exception.status, exc.exception.field), ('invalid', 'students'))
        with self.assertRaises(GenerationError) as exc:
            generate(data, students, 'first', 'teaching', seconds=1e-15)
        self.assertEqual(exc.exception.status, 'unknown')


if __name__ == '__main__':
    unittest.main()
