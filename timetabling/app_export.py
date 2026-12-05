"""Arabic print layouts rendered offline from an independently validated schedule."""

import base64
import os
import shutil
import zipfile
from collections import defaultdict
from datetime import date, timedelta
from html import escape
from itertools import groupby
from pathlib import Path

from .patterns import civil

TERMS = {"first": "الفصل الدراسي الأول", "second": "الفصل الدراسي الثاني", "summer": "الفصل الصيفي"}
DAYS = ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")
YEARS = ("الأول", "الثاني", "الثالث", "الرابع")
KINDS = {
    "lecture": "محاضرة", "section": "سكشن", "lab": "معمل", "midterm": "منتصف الفصل",
    "final": "نهائي", "practical": "عملي", "oral": "شفوي", "retake": "إعادة", "deferred": "مؤجل",
}
PAPER = """
@page { size: A4 landscape; margin: 0 }
* { box-sizing: border-box }
html { direction: rtl; background: white; color: #202939; font-family: G6, sans-serif }
body { margin: 0 }
.sheet { position: relative; width: 1122px; height: 792px; padding: 36px 42px;
         break-after: page; overflow: hidden; background: white }
.sheet:last-child { break-after: auto }
header { margin-bottom: 20px; padding-bottom: 12px; border-bottom: 2px solid #315df5 }
h1 { margin: 0 0 3px; font-size: 25px; line-height: 1.55; overflow-wrap: anywhere }
p { margin: 0; font-size: 13px; line-height: 1.6 }
table { width: 100%; table-layout: fixed; border-collapse: collapse; font-size: 13px }
th, td { padding: 8px; border: 1px solid #c9d2df; text-align: right;
         overflow-wrap: anywhere; vertical-align: top; line-height: 1.55 }
thead th { background: #eef2ff; color: #213985 }
tbody th { background: #f5f7fb }
.entry + .entry { margin-top: 6px; border-top: 1px solid #c9d2df; padding-top: 6px }
.entry { border-inline-start: 2px solid #c9d2df; padding-inline-start: 5px }
.entry.lecture { border-color: #315df5 }
.entry.section { border-color: #40825c }
.entry.lab { border-color: #8761ad }
small { font-size: 11px; color: #4c576b }
.notes { margin-top: 12px }
footer { position: absolute; inset-inline: 42px; bottom: 21px; color: #586476;
         font-size: 11px; border-top: 1px solid #c9d2df; padding-top: 8px }
html { print-color-adjust: exact; -webkit-print-color-adjust: exact }
"""


def bidi(value):
    return f'<bdi dir="ltr">{escape(str(value))}</bdi>'


def day_label(value):
    return DAYS[date.fromisoformat(value).weekday()] + " " + bidi(value)


def period(start, end, zone):
    left, right = civil(start, zone), civil(end, zone)
    return left.strftime("%H:%M"), right.strftime("%H:%M"), (right.date() - left.date()).days


def clock_label(pair, day=None):
    start, end, day_offset = pair
    if day_offset:
        extra = ((date.fromisoformat(day) + timedelta(days=day_offset)).isoformat()
                 if day else f"+{day_offset}")
        end += f" ({extra})"
    return bidi(start + "–" + end)


def chunks(values, limit):
    for index in range(0, len(values), limit):
        yield values[index:index + limit]


def grouped_table(headers, rows, fixed, group_columns=0, top=""):
    """Merge consecutive groups within the current physical page."""
    spans = {}
    for column in range(group_columns):
        start = 0
        for _, group in groupby(rows, lambda cells: tuple(cells[:column + 1])):
            count = len(list(group))
            spans[(start, column)] = count
            for index in range(start + 1, start + count):
                spans[(index, column)] = 0
            start += count
    head = "".join(f'<th scope="col">{label}</th>' for label in headers)
    body = []
    for index, row in enumerate(rows):
        cells = []
        for column, value in enumerate(row):
            span = spans.get((index, column), 1)
            if span:
                tag = "th" if column < fixed else "td"
                scope = ' scope="rowgroup"' if span > 1 else ' scope="row"' if tag == "th" else ""
                cells.append(f'<{tag}{scope} rowspan="{span}">{value}</{tag}>')
        body.append("<tr>" + "".join(cells) + "</tr>")
    return "<table><thead>" + top + "<tr>" + head + "</tr></thead><tbody>" + "".join(body) + "</tbody></table>"


def entry(pattern, courses, staff, dates=()):
    text = f'{KINDS[pattern["kind"]]} · {escape(courses[pattern["course_id"]])}'
    professors = "، ".join(escape(staff[key]) for key in pattern["professor_ids"])
    group = f'المجموعة {pattern["group"]}'
    when = "<br><small>" + "، ".join(map(bidi, dates)) + "</small>" if dates else ""
    return (f'<div class="entry {pattern["kind"]}"><strong>{text}</strong><br>'
            f'<small>{professors} · {group}</small>{when}</div>')


def matrix(items, courses, staff, room_labels, room_view):
    cells = defaultdict(list)
    for day, pair, room, pattern, dates in items:
        key = (room, (day, pair)) if room_view else ((day, room), pair)
        cells[key].append(entry(pattern, courses, staff, dates))
    rows = sorted({row for row, _ in cells}, key=lambda row: room_labels[row] if room_view else
                  ((row[0] - 5) % 7, room_labels[row[1]]))
    columns = sorted({column for _, column in cells},
                     key=lambda col: ((col[0] - 5) % 7, col[1]) if room_view else col)
    for periods in chunks(columns, 5):
        selected = [row for row in rows if any((row, column) in cells for column in periods)]
        headers = ["المكان"] if room_view else ["اليوم", "المكان"]
        top = ""
        if room_view:
            top = "<tr><th></th>" + "".join(
                f'<th scope="colgroup" colspan="{len(list(group))}">{DAYS[day]}</th>'
                for day, group in groupby(periods, lambda item: item[0])
            ) + "</tr>"
        headers += [clock_label(column[1] if room_view else column) for column in periods]
        for batch in chunks(selected, 5):
            table_rows = []
            for row in batch:
                prefix = [escape(room_labels[row])] if room_view else [DAYS[row[0]], escape(room_labels[row[1]])]
                table_rows.append(prefix + ["".join(cells.get((row, column), ())) for column in periods])
            yield grouped_table(headers, table_rows, 1 if room_view else 2, 0 if room_view else 1, top)


def teaching(patterns, calendar, courses, staff, rooms, room_view):
    separate = any(pattern["week_pattern"] != "all" for pattern in patterns)
    zone = calendar["timezone"]
    for parity, label in ((1, "الأسابيع الفردية"), (0, "الأسابيع الزوجية")) if separate else ((None, "أسابيع التدريس"),):
        items = []
        for pattern in patterns:
            dated = [row for row in pattern["occurrences"] if parity is None or row["week"] % 2 == parity]
            for pair, occurrences in groupby(sorted(dated, key=lambda row: period(row["start"], row["end"], zone)),
                                            lambda row: period(row["start"], row["end"], zone)):
                dates = [row["date"] for row in occurrences]
                items.extend((pattern["slot"]["day"], pair, room, pattern, dates) for room in pattern["slot"]["rooms"])
        if items:
            for table in matrix(items, courses, staff, rooms, room_view):
                yield label, table


def assessments(patterns, zone, courses, staff, rooms, room_view, counts):
    written, practical = [], []
    for pattern in patterns:
        for row in pattern["occurrences"]:
            pair = period(row["start"], row["end"], zone)
            data = (row["date"], pair, pattern["course_id"], pattern, row["id"])
            (practical if pattern["kind"] in {"practical", "oral"} else written).append(data)
    for index, batch in enumerate(chunks(sorted(written, key=lambda row: row[:3]), 11)):
        rows = []
        headers = ["م", "اليوم", "المقرر", "كود المقرر", "التوقيت"]
        if room_view:
            headers += ["المكان", "المجموعة"]
        for number, (day, pair, course, pattern, occurrence) in enumerate(batch, 11 * index + 1):
            row = [str(number), day_label(day), escape(courses[course]) + "<br><small>" +
                   KINDS[pattern["kind"]] + "</small>", bidi(course), clock_label(pair, day)]
            if room_view:
                row += ["، ".join(f'{escape(rooms[key])} ({counts[occurrence][key]})'
                                  for key in pattern["slot"]["rooms"]),
                        str(pattern["group"])]
            rows.append(row)
        yield "الامتحانات التحريرية", grouped_table(headers, rows, 0)
    if practical:
        rows_by_period = defaultdict(list)
        for day, pair, course, pattern, _ in practical:
            for room in pattern["slot"]["rooms"]:
                rows_by_period[((day, course, room), pair)].append(entry(pattern, courses, staff))
        keys = sorted({key for key, _ in rows_by_period})
        for periods in chunks(sorted({pair for _, pair in rows_by_period}), 5):
            active = [key for key in keys if any((key, pair) in rows_by_period for pair in periods)]
            for batch in chunks(active, 7):
                table = [
                    [day_label(day), escape(courses[course]), escape(rooms[room])] +
                    ["".join(rows_by_period.get(((day, course, room), pair), ())) for pair in periods]
                    for day, course, room in batch
                ]
                yield "الامتحانات العملية والشفوية", grouped_table(
                    ["اليوم", "المقرر", "المكان"] + list(map(clock_label, periods)), table, 3, 2
                )


def document(snapshot, result, term, mode, options, counts):
    setup = snapshot["setup"]
    calendar = setup["calendars"][term]
    courses = {course["id"]: course["name"] for course in setup["courses"]}
    staff = {professor["id"]: professor["name"] for professor in setup["professors"]}
    rooms = {room["id"]: room["name"] for room in setup["rooms"]}
    title = escape(options.get("title") or setup["title"] or "الجدول الدراسي")
    years = (options["year"],) if options.get("year") else (1, 2, 3, 4)
    room_view = options.get("view") == "rooms"
    sheets = []
    for year in years:
        patterns = [pattern for pattern in result["patterns"] if year in pattern["years"]]
        if mode == "teaching":
            tables = list(teaching(patterns, calendar, courses, staff, rooms, room_view))
        else:
            tables = list(assessments(patterns, calendar["timezone"], courses, staff, rooms, room_view, counts))
        if not tables:
            tables = [("التدريس" if mode == "teaching" else "الامتحانات", "<p>لا توجد أنشطة مجدولة.</p>")]
        notes = ""
        if mode == "teaching" and calendar["closed_dates"]:
            dates = ", ".join(calendar["closed_dates"])
            notes = '<p class="notes">الأيام المستثناة من التقويم · ' + bidi(dates) + "</p>"
        for label, table in tables:
            context = f'{TERMS[term]} · المستوى {YEARS[year - 1]} · {label}'
            sheets.append((year, f"<header><h1>{title}</h1><p>{context}</p></header>{table}{notes}"))
    font_path = Path(__file__).resolve().parents[1] / "web/src/fonts/NotoSansArabic.woff"
    font = base64.b64encode(font_path.read_bytes()).decode("ascii")
    font_css = f"@font-face {{ font-family: G6; src: url(data:font/woff;base64,{font}); font-weight: 100 900 }}"
    pages = "".join(f'<article class="sheet" data-year="{year}"><div class="sheet-content">{content}</div>'
                    f'<footer><bdi>{i} / {len(sheets)}</bdi></footer></article>'
                    for i, (year, content) in enumerate(sheets, 1))
    return f'<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><title>{title}</title><style>{font_css}{PAPER}</style><body>{pages}</body></html>'


def render(snapshot, result, term, mode, options, output, counts):
    from playwright.sync_api import sync_playwright

    kind = options["format"]
    executable = os.environ.get("G6_CHROMIUM") or shutil.which("chromium")
    with sync_playwright() as playwright, playwright.chromium.launch(executable_path=executable) as browser:
        page = browser.new_page(viewport={"width": 1122, "height": 792}, device_scale_factor=1.5)
        page.route("**/*", lambda route: route.abort())
        page.set_content(document(snapshot, result, term, mode, options, counts))
        page.evaluate("document.fonts.ready")
        pages = page.locator(".sheet").all()
        if not page.evaluate("document.fonts.check('14px G6', 'جدول')"):
            raise ValueError("The bundled Arabic font did not load.")
        fit = """(sheet) => {
            const content = sheet.querySelector(".sheet-content");
            const bottom = sheet.querySelector("footer").getBoundingClientRect().top - 8;
            for (const zoom of [1, 0.92, 0.84, 0.76]) {
                content.style.zoom = zoom;
                if (content.getBoundingClientRect().bottom <= bottom) return true;
            }
            return false;
        }"""
        if not all(sheet.evaluate(fit) for sheet in pages):
            raise ValueError("A timetable page contains too much text. Shorten very long labels and try again.")
        if kind == "pdf":
            page.pdf(path=output, print_background=True, prefer_css_page_size=True)
            return "pdf"
        if len(pages) == 1:
            pages[0].screenshot(path=output, type=kind)
            return kind
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as bundle:
            for index, sheet in enumerate(pages, 1):
                name = f'year-{sheet.get_attribute("data-year")}-page-{index:03}.{kind}'
                bundle.writestr(name, sheet.screenshot(type=kind))
        return "zip"
