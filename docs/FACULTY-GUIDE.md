# Faculty User Guide

This guide is for the person who enters the college's timetable information and prepares schedules. No programming is needed. The app's buttons are in Arabic; the Arabic labels below are the words to look for.

## What the app does

The app uses course registrations, assigned professors, rooms, calendars, and availability to prepare a timetable suggestion. It checks the four year groups together, including students registered for a course outside their own year. The setter reviews the result, makes any needed changes, then downloads the current timetable.

The app runs on one computer and saves data locally. It has no student accounts, cloud service, official university connection, approval step, or publishing feature. Student names and national IDs are not collected. The Tanta sample data and demo video are demonstrations; their student registrations and generated times are synthetic.

## Start the app

See the [Windows setup](../README.md#windows) in the main README. Once the server is running, open **http://127.0.0.1:8765** in a browser on the same computer.

To try the app with demonstration data first, run one of these from the project folder. For presenter timing and recovery steps, see the [Demo Runbook](DEMO-GUIDE.md).

```powershell
uv run --locked python -m scripts.run_demo --workspace synthetic
uv run --locked python -m scripts.run_demo --workspace first
```

The first command uses a small synthetic college example. The second uses the Tanta first-term example. Use `second` or `summer` to try those periods. The demo database is temporary and is removed when the demo server stops. Use the [captioned walkthrough](../examples/tanta-demo/demo.mp4) if you want to see the screens before opening the app.

## The normal task

The main path is **Settings (الإعدادات) → Students (الطلاب) → Generate (إنشاء) → Review (مراجعة), edit and download**. Set up the timetable before adding students. Then check the inputs before generating.

### 1. Set up courses, people, places and dates

Open **Settings (الإعدادات)**. Its four tabs are **Courses (المواد)**, **Professors (المدرسون)**, **Rooms (القاعات)**, and **Days and hours (الأيام والساعات)**.

| Tab | Enter this information |
|---|---|
| Courses (المواد) | A course name and each required part: lecture, section, lab, or assessment. The app creates a short reference such as `C001`; students' CSV files use this reference. |
| Professors (المدرسون) | Each professor's name and the days and hours that person can teach. |
| Rooms (القاعات) | Each hall or lab, its type, seating capacity, and available days and hours. Building and floor labels are optional. |
| Days and hours (الأيام والساعات) | For each term, its start and end dates, permitted days and hours, teaching weeks, closed dates, and any assessment periods. |

For every course part, enter:

- **Duration (المدة بالدقائق):** how many minutes one meeting takes.
- **Frequency (مرات في الأسبوع / عدد مرات الامتحان):** for teaching, how many meetings are required in each active teaching week; for an exam, how many appointments are required in its selected assessment period.
- **Assigned professors (المدرسون المعيّنون):** the professor or professors who must teach that part. The scheduler cannot replace them.
- **Place type (نوع المكان):** hall or lab.
- **Week pattern (نمط الأسابيع):** every week, odd academic weeks, or even academic weeks. The week numbers are the numbers entered in the term calendar.
- **Assessment period (فترة الامتحان):** for an exam, choose the matching date window from the calendar.

Teaching weeks are entered by their Monday date and academic week number. The button to fill weeks from the term dates is a starting point: check the dates and numbers against the college calendar, then add holidays and closures. Do not assume that an empty date, room or professor is available.

### 2. Enter student registrations

On **Students (الطلاب)**, choose the year, then add records one at a time or import that year's CSV file. Each record needs only the student's registered course references. The selected year is already known from the screen.

The CSV has one column called `courses`. Separate multiple course references with `|`:

```csv
courses
C001|C002
C001
C001|C002
```

Each row is one student. Two identical rows are two separate students; do not remove one. Download the CSV template from the screen. Preview the file before importing it. An invalid row stops the import, and the screen reports its row number. Import adds records; it does not replace the existing list. If the same file is selected again, check the duplicate warning before confirming.

The app keeps one current registration list for each year, not a different list for each term. Check that the current registrations match the term you are about to schedule. If registrations change, edit the list and generate a fresh timetable.

### 3. Generate a timetable

Open **Generate (إنشاء)**, choose the first, second, or summer term, then choose teaching or exams. One run checks all four years together. A year tab later filters what you see; it does not create a separate schedule for that year.

The app checks entered course requirements, professor availability, room type and capacity, room and staff availability, student attendance conflicts across years, and calendar dates. Teaching uses the entered weekly patterns. Exams use their entered dates and assessment periods.

Generation may take time. You can cancel a running job. If the app says it could not find a schedule, inspect the dates, availability, assigned professors, capacities and student registrations. A failed or timed-out search does not always prove that no possible college timetable exists; the app searches within its configured limits.

### 4. Review and change the result

On **Review**, choose a year to focus the display. For teaching, the week filter can show all weeks, odd weeks or even weeks. These are views of the same joint schedule.

Select a class to open its controls:

- **Move (نقل):** request a different day, time or eligible room for that class.
- **Swap (تبديل):** check a swap with another class. Choose whether to exchange times only or times and rooms.
- **Pin (تثبيت الحصة):** keep the whole recurring class pattern fixed during later edits. Choose unpin to release it.
- **Undo and redo (تراجع / إعادة):** reverse or restore one complete applied change.

A teaching change applies to the whole recurring pattern and all its active weeks. The app keeps that class's duration, assigned professor and students. It checks every active date and the other year groups. An exam is a dated appointment, not a weekly class.

If a direct move or swap conflicts with another class, the app shows the reason. You can ask for **Suggest a broader arrangement (اقتراح ترتيب أوسع)**. This keeps the requested change and may move additional classes. Review every listed before-and-after change. Search alone does not change the timetable; choose **Apply all changes (تطبيق كل التغييرات)** to accept, or cancel to leave the schedule as it is. Pinned classes stay fixed.

The alternatives graph checks options for the currently selected class and swap style. Green means that particular option passed its current check; red means it is blocked; grey can mean pinned, unchanged, or not checked. A green option does not guarantee that combining it with another option will work. Recheck after any edit.

### 5. Download the timetable

Choose **Download timetable (تحميل الجدول)**. Select one year or all four, a PDF, PNG or JPG file, and either the year view or room view. A title is optional. A multi-page image is downloaded as a ZIP file. The export contains timetable content only, not student registration lists or app controls.

If setup or student information changes after generation, the saved result is marked out of date. Generate again before editing or downloading it. The app also checks saved teaching and exam schedules against each other when their dates overlap.

## Feature catalogue

| Feature | What it does |
|---|---|
| Three terms | Keeps first-, second- and summer-term calendars and assessment periods. |
| Course parts | Schedules lectures, sections, labs, midterms, finals, practical, oral, retake and deferred assessments when entered. Each part has its own duration, frequency, place type and assigned professor. |
| Odd/even weeks | Uses the academic week numbers in the saved calendar, including entered holidays and closures. |
| Grouping | Can split an enrolled class into groups to fit entered room capacity. Students in a group attend that group's complete recurring meetings. |
| Joint scheduling | Checks all four year groups together, including shared professors, shared rooms and cross-year course registrations. |
| Conflict checks | Checks every active date for room, professor, student, timing and capacity conflicts before accepting a result or edit. |
| Checked edits | Previews a move or swap before applying it. A direct edit leaves other classes in place; a broader proposal shows any additional changes. |
| Pins and history | Keeps selected patterns fixed and supports checked undo/redo of whole edits. |
| Exports | Produces PDF, PNG or JPG timetables by year or room view; supports one year or all four. |
| Local CLI | Offers JSON commands for loading a workspace, generating, inspecting, editing and exporting. It is optional; see the [CLI guide](CLI-API.md). |

## If something goes wrong

- **A result is out of date:** regenerate after changing students, courses, professor assignments, rooms or calendars.
- **No schedule is found:** verify every input and check that the requested number of meetings can fit into the entered dates and hours. Reduce the request only if the academic requirements allow it.
- **A room or professor is unavailable:** correct the saved availability or choose another eligible resource in Settings, then regenerate.
- **The solver will not load:** use the Windows steps in the [main README](../README.md) and run its OR-Tools smoke check. On NixOS, start the server from `nix-shell`.
- **You need to preserve the saved work:** stop the server before copying `data/private/app.sqlite` and its matching `.artifacts` directory. Keep both together.

## Scope and limits

This is a local timetable setting tool for one operator. It does not enroll students, publish approved schedules, connect to a college registry, or infer missing academic rules from old timetables. The generator has configured limits of up to 16 groups per course part and three rooms for a joint session. Broader editing searches a bounded set of choices. Performance on a complete faculty dataset has not been measured, so try representative real-sized inputs before relying on it for a full faculty timetable.

For the detailed rules and engineering limits, see [Features](FEATURES.md), [Scheduling specification](SPECIFICATION.md), and [Editing contract](EDITING.md).
