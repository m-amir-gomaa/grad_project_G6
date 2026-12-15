# Code Structure: A Guided Tour

This guide follows the timetable from a professor's first click to a saved or downloaded result. It is written for readers who are new to this project. The feature descriptions for day-to-day users are in the [Faculty User Guide](FACULTY-GUIDE.md); this document explains which code carries out those steps.

## First, how the pieces fit together

The browser and Python server run on the same computer. The browser sends JSON requests to the local API. Short requests are handled by the API; longer generation and export jobs run in an owned worker process. SQLite stores the setup, registrations, jobs, schedules, revisions and edit history.

```mermaid
flowchart LR
  U[Professor in browser] --> W[React screens<br/>web/src]
  W -->|JSON over loopback| A[FastAPI routes<br/>timetabling/app.py]
  A --> I[Input checks<br/>app_inputs.py]
  A --> D[(App SQLite<br/>SCHEMA in app_store.py)]
  A --> J[Job manager<br/>app_jobs.py]
  J --> X[Worker process<br/>app_worker.py]
  X --> G[Generation pipeline<br/>generation.py]
  G --> N[Requirements and time domains<br/>generation_inputs.py + generation_domains.py]
  N --> S[OR-Tools CP-SAT<br/>generation_solver.py]
  S --> Q[Assemble and independently audit<br/>generation.py + editing.py]
  Q --> D
  D --> W
  W --> R[Review and edit screens]
  R -->|Preview, apply, undo, redo| A
  X --> E[HTML timetable + Playwright<br/>app_export.py]
  E --> D
```

## Follow one generation request

1. **The page collects a choice.** `web/src/generate.tsx` gathers the term and whether the request is for teaching or examinations. `web/src/model.ts` defines the JSON types and sends the request. `web/src/main.tsx` tracks the current page, state and job status.
2. **The API checks the request.** `timetabling/app.py` owns routes such as `POST /api/jobs/generate`, checks the revision and applies request validation. `timetabling/app_inputs.py` checks and normalizes setup and student-import data.
3. **The job manager keeps long work out of the web request.** `timetabling/app_jobs.py` records a job and starts the owned worker process. `timetabling/app_worker.py` dispatches generation or export work. The browser polls the job route and can request cancellation.
4. **The generation pipeline builds a clean problem.** `timetabling/generation_inputs.py` turns courses, components, students, calendars, availability and existing bookings into scheduling requirements. `timetabling/generation_domains.py` narrows each requirement to candidate times and eligible rooms.
5. **CP-SAT searches for a joint assignment.** A solver variable is a choice it has to make; a Boolean variable is a yes/no choice. `timetabling/generation_solver.py` creates variables for local start times, dates, rooms, groups and student membership. Constraints rule out conflicts and enforce capacities, assigned staff, frequency and calendar rules. `timetabling/solver_runtime.py` loads OR-Tools and runs a small model as a runtime check.
6. **The result is checked before it is saved.** `timetabling/generation.py` turns the solution into recurring patterns or dated appointments, then rebuilds and audits it against the inputs and the editing validator. The independent checks are important: a solver response is not treated as sufficient proof that the application result is valid.
7. **The screen shows the saved result.** `timetabling/app_store.py` persists the result using the local app schema defined in that module. `web/src/review.tsx` and `web/src/timetable.tsx` display it; `web/src/review-data.ts` prepares review data.

## The code areas

### Person-N — Project map and integration

**Start with:** `README.md`, `docs/SPECIFICATION.md`, `docs/TECH-STACK.md`, `timetabling/app.py`, and `web/src/main.tsx`.

The project starts from one local workflow: enter rules and registrations, prepare a joint schedule, review it, edit it safely and export it. Person-N is the original project owner and integrator. This area is about explaining how the pieces connect and preserving an accurate record of who did what; it is not a claim that the other study participants created earlier work.

### Person-1 — Setup, registrations and saved data

**Main app files:** `timetabling/app_inputs.py`, `timetabling/app_store.py`, and `docs/STUDENT-CSV.md`.

This is the path from a form or CSV to checked, saved information. Validation catches malformed fields and unknown course references before records are accepted. The local application's SQLite schema is defined inside `app_store.py`; its transactions and revisions keep related changes together and let it reject stale requests. `generation_inputs.py` is the next boundary: it reads this saved information into a solver-ready snapshot.

**Trace exercise:** Follow one student CSV row from preview, through validation, to a saved registration. Explain why two identical rows still represent two students.

### Person-2 — Schedule generation and OR-Tools

**Main app files:** `timetabling/generation_inputs.py`, `timetabling/generation_domains.py`, `timetabling/generation_solver.py`, `timetabling/generation.py`, `timetabling/solver_runtime.py`, and `tests/test_generation.py`.

The solver does not guess a timetable from course names. The input reader expands each requirement into its active dates and constraints. Domain code removes times or rooms that do not fit. CP-SAT chooses among the remaining possibilities while enforcing the constraints. The generation layer converts the assignment back into project records and audits it.

**Trace exercise:** Pick one requirement and explain how its duration, professors, student group, calendar, room type and room capacity restrict its possible placements. Explain the difference between `FEASIBLE`, `OPTIMAL`, `INFEASIBLE` and `UNKNOWN` before describing a solver outcome.

### Separate research foundation

Some neighboring modules belong to a separate research prototype, not the browser application's live generation path: `timetabling/registry.py`, `timetabling/schema.sql`, `timetabling/records.py`, `timetabling/availability.py`, `timetabling/solver.py`, and `timetabling/demo.py`, with checks in `tests/test_foundation.py`. That prototype explores public-space evidence, pseudonymous attendance, and scheduling against approved room versions. Its SQLite schema is `timetabling/schema.sql`; it is separate from the local app schema inside `app_store.py`. See [Architecture and Algorithms](../research/ARCHITECTURE-AND-ALGORITHMS.md) and [Foundation Verification](../research/VERIFICATION.md) before presenting any of its outputs as product features.

### Person-3 — Checked edits and recurring patterns

**Files:** `timetabling/editing.py`, `timetabling/patterns.py`, `timetabling/app_edit.py`, `web/src/editor.tsx`, `web/src/graph.tsx`, `tests/test_editing.py`, and `tests/test_patterns.py`.

`editing.py` checks candidate placements against time, room, professor and student constraints. `patterns.py` represents a weekly class as one recurring series across its active academic weeks, or an exam as a dated appointment. A direct change is checked without changing other classes. A broader proposal can move extra patterns, but it is previewed before application. Revision checks, pins and saved history protect the final change.

**Trace exercise:** In the editing demo, explain why one direct swap is blocked, what extra pattern the broader proposal moves, and how one Undo restores the whole operation.

### Person-4 — Browser interface

**Files:** `web/src/main.tsx`, `web/src/model.ts`, `web/src/setup.tsx`, `web/src/students.tsx`, `web/src/generate.tsx`, `web/src/review.tsx`, `web/src/review-data.ts`, `web/src/editor.tsx`, `web/src/graph.tsx`, `web/src/timetable.tsx`, `web/src/ui.tsx`, and `web/src/style.css`.

The browser is a React and TypeScript application built by Vite. `main.tsx` selects the screen, loads shared state and watches long-running jobs. `model.ts` defines the browser-side data shapes and API helper. Screen files present setup, students, generation and review. Small reusable controls live in `ui.tsx`; `style.css` holds the screen styling.

**Trace exercise:** Click Generate, then find the button handler, API call, job polling and transition to the Review screen. Match each step to the file that owns it.

### Person-5 — Local API, worker, CLI and export

**Main app files:** API/job portions of `timetabling/app.py`, `timetabling/app_jobs.py`, `timetabling/app_worker.py`, `timetabling/app_export.py`, `timetabling/cli.py`, `scripts/run_demo.py`, `scripts/record_tanta_demo.py`, and `tests/test_application.py`.

The API serves the built browser app and local JSON routes. The job manager owns generation and export processes. Export code creates an escaped HTML timetable and asks Playwright/Chromium to render a PDF or image. The command-line client calls the same local API as the browser, so it is another client, not a second implementation of the scheduling rules. `scripts/run_demo.py` seeds isolated temporary data for the full app. `timetabling/demo.py` is a separate runner for the research foundation described above.

**Trace exercise:** Start a demo, identify the local URL and temporary database, then explain how the browser and CLI reach the same API and how an export becomes a downloadable file.

## Other useful folders

| Folder | What it contains |
|---|---|
| `docs/` | User guide, feature list, specification, editing contract, formats and developer notes. |
| `design/` | Visual design tokens and design references used by the interface. |
| `examples/` | Synthetic and Tanta demo workspaces, recorded walkthrough and constrained-editing demo. |
| `research/` | Source research for the public timetable sample and pilot. |
| `tests/` | Regression checks grouped by application, the separate research foundation, generation, editing and patterns. |
| `web/` | React/TypeScript source and frontend package lock. `web/dist/` is generated by the frontend build. |

## A sensible reading order

1. Read [the faculty workflow](FACULTY-GUIDE.md) and [the demo runbook](DEMO-GUIDE.md).
2. Run the synthetic demo and watch the [captioned Tanta walkthrough](../examples/tanta-demo/demo.mp4).
3. Read the section for your Person label and follow the trace exercise in the source.
4. Read the relevant contract: [scheduling specification](SPECIFICATION.md), [editing contract](EDITING.md), [CSV format](STUDENT-CSV.md), or [CLI/API guide](CLI-API.md).
5. Only after understanding the data flow, choose a small real improvement and review it with the team.

## Scope to keep in mind

This is a local, single-operator application. Its public Tanta examples use observed course and instructor labels but synthetic student registrations, availability, and generated timetable placements. Performance on a complete faculty dataset has not been measured. Native Windows execution is also not yet verified; see the [demo runbook](DEMO-GUIDE.md) for the current setup path and verification status.
