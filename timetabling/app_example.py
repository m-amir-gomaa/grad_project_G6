"""Synthetic example with all four years, joint resources and a cross-year registration."""


def example():
    hours = [{"weekday": day, "start": "09:00", "end": "15:00"} for day in (5, 6, 0, 1, 2)]
    professors = [
        {"id": key, "name": name, "availability": hours}
        for key, name in (("p1", "د. هالة"), ("p2", "د. كريم"), ("p3", "د. سلمى"))
    ]
    rooms = [
        {"id": key, "name": name, "kind": kind, "capacity": capacity,
         "building": "المبنى أ", "floor": "", "availability": hours}
        for key, name, kind, capacity in (
            ("h1", "مدرج ١", "hall", 36), ("h2", "قاعة ٢", "hall", 16), ("l1", "معمل الحاسب", "lab", 3)
        )
    ]
    courses = []
    for number, (name, professor) in enumerate(
        (("أساسيات البرمجة", "p1"), ("هياكل البيانات", "p2"),
         ("قواعد البيانات", "p1"), ("هندسة البرمجيات", "p3")), 1
    ):
        base = {"frequency": 1, "professor_ids": [professor], "week_pattern": "all"}
        courses.append({"id": f"C{number:03}", "name": name, "components": [
            {**base, "id": f"c{number}-lecture", "kind": "lecture", "duration": 75, "room_kind": "hall"},
            {**base, "id": f"c{number}-lab", "kind": "lab", "duration": 60, "room_kind": "lab",
             "week_pattern": "odd" if number in (1, 3) else "even"},
            {**base, "id": f"c{number}-final", "kind": "final", "duration": 90, "room_kind": "hall",
             "window_id": "exam"},
        ]})
    calendars = {}
    for term, start, end, weeks, exams in (
        ("first", "2026-10-03", "2026-11-11", ("10-05", "10-12", "10-19"), ("11-07", "11-11")),
        ("second", "2026-02-07", "2026-03-11", ("02-09", "02-16", "02-23"), ("03-07", "03-11")),
        ("summer", "2026-07-04", "2026-08-05", ("07-06", "07-13", "07-20"), ("08-01", "08-05")),
    ):
        calendars[term] = {
            "start_date": start, "end_date": end, "timezone": "Africa/Cairo", "hours": hours,
            "weeks": [{"monday": "2026-" + value, "number": i} for i, value in enumerate(weeks, 1)],
            "closed_dates": [],
            "windows": [{"id": "exam", "name": "الامتحانات النهائية",
                         "start_date": "2026-" + exams[0], "end_date": "2026-" + exams[1]}],
        }
    registrations = [
        (year, [f"C{year:03}", "C003"] if (year, index) == (1, 0) else [f"C{year:03}"])
        for year in range(1, 5) for index in range(4)
    ]
    return {"title": "جدول تجريبي", "courses": courses, "professors": professors,
            "rooms": rooms, "calendars": calendars}, registrations
