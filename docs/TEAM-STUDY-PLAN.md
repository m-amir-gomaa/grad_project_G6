# Six-Person Code Study Plan

This plan is for Amir (Person-N) and five people who will study the project together. The Person labels divide the code for learning and prospective work. They do not rewrite project history or make the five participants authors of work they did not do.

## Credit and contribution record

Amir's existing contribution should remain described accurately: original idea formation, requirements and designs, and the implementation work completed to date with AI assistance. Do not add the five participants as past contributors or divide credit for that completed work. If the team completes real work together, record each person's actual contribution after it is delivered and reviewed. Follow the college's rules for acknowledging AI assistance and individual contributions.

A study session by itself is not a software contribution. A contribution record should point to evidence such as a merged commit, a reviewed bug fix, a meaningful documentation improvement, or a Windows run record that another person can reproduce. Use separate branches or pull requests where possible; do not rewrite old commit authorship to make the history appear different.

## Shared reading for everyone

Read these in order before splitting into code areas:

1. [README and setup](../README.md) — scope, install, demo commands and limits.
2. [Faculty User Guide](FACULTY-GUIDE.md) — the complete feature catalogue and operator workflow.
3. [Demo Runbook](DEMO-GUIDE.md) — what to show, what the fixtures mean and how to start the demos.
4. [Features](FEATURES.md) — implemented behavior and explicit limits.
5. [Technology](TECH-STACK.md) — why the app uses a local browser UI, Python API, SQLite, CP-SAT and Playwright.
6. [Scheduling Specification](SPECIFICATION.md) — the rules the generator must satisfy.
7. [Editing Contract](EDITING.md) — what direct edits and broader proposals must check.
8. [Student CSV format](STUDENT-CSV.md) — the registration input boundary.

Then watch the [captioned Tanta walkthrough](../examples/tanta-demo/demo.mp4), run the [synthetic full-app demo](DEMO-GUIDE.md#prepare-the-full-app-demo), and run the [constrained-editing demo](DEMO-GUIDE.md#6-minute-constrained-editing-presentation). The CLI guide is useful for anyone who wants to inspect the same workflow without clicking through the browser: [CLI and API](CLI-API.md).

## Study assignments

Each person gets a primary code area, an exercise, a unique resource list and a real deliverable. Read the listed external resources selectively; the goal is to explain the code path, not finish every reference book.

### Person-N — Amir: architecture and integration

**Code:** `README.md`, `docs/SPECIFICATION.md`, `docs/TECH-STACK.md`, `timetabling/app.py`, `web/src/main.tsx`.

**Focus:** Explain the original goal, the app boundaries, the user journey and how the five study areas meet. Keep the original project and contribution record accurate. Lead the opening demo and collect questions without claiming new work for a teammate before it is done.

**Unique resources:**

- [The Python Tutorial](https://docs.python.org/3/tutorial/) — use the sections that match Python syntax found in the code.
- [GitHub pull requests](https://docs.github.com/en/pull-requests/reference/pull-requests) — use review and discussion to record future work transparently.

**Study deliverable:** A short system diagram and a verified contribution ledger that names only actual completed work. The code diagram in [Code Structure](CODE-STRUCTURE.md) is a starting point.

### Person-1 — Setup, registrations and storage

**Main app code:** `timetabling/app_inputs.py`, `timetabling/app_store.py`, and `docs/STUDENT-CSV.md`. The app's SQLite schema is defined in `app_store.py`.

**Focus:** Follow data validation, CSV preview/import, database transactions and revision checks. Explain how registrations refer to course IDs and why duplicate rows cannot simply be removed.

**Unique resources:**

- [Python `sqlite3`](https://docs.python.org/3/library/sqlite3.html) — connections, transactions and parameterized SQL.
- [Python `csv`](https://docs.python.org/3/library/csv.html) — reading structured CSV without splitting rows by hand.

**Study deliverable:** Trace one import end-to-end and deliver either a reviewed improvement to the import/storage behavior or a documented edge case with a reproducible example.

For an optional comparison, read `timetabling/records.py`, `timetabling/registry.py` and `timetabling/schema.sql` as part of the separate research foundation. That registry schema is not the local app database schema; see [Code Structure](CODE-STRUCTURE.md#separate-research-foundation).

### Person-2 — Scheduling and solver

**Main app code:** `timetabling/generation_inputs.py`, `timetabling/generation_domains.py`, `timetabling/generation_solver.py`, `timetabling/generation.py`, `timetabling/solver_runtime.py`.

**Focus:** Translate the specification into variables, candidate domains, constraints, solver statuses and a separately checked result. Be able to explain why `UNKNOWN` differs from `INFEASIBLE`.

**Unique resources:**

- [OR-Tools CP-SAT Solver](https://developers.google.com/optimization/cp/cp_solver) — integer variables, constraints and result statuses.
- [Constraint Programming](https://developers.google.com/optimization/cp) — why constraint programming fits scheduling problems.

**Study deliverable:** Annotate one complete course requirement from input through candidate placements, solver variables, result assembly and audit; or submit a reviewed, narrowly scoped correction discovered while tracing it.

For an optional comparison, Person-2 can read `timetabling/solver.py` and `timetabling/demo.py` as the earlier research solver. Do not describe that prototype as the generation engine called by the full app.

### Person-3 — Editing and recurring patterns

**Code:** `timetabling/editing.py`, `timetabling/patterns.py`, `timetabling/app_edit.py`, `web/src/editor.tsx`, `web/src/graph.tsx`.

**Focus:** Explain interval conflict checks, weekly recurrence, dated exams, preview/apply, pins, revision guards and undo/redo. Make clear that a green graph edge validates one exact direct choice, not every combination of choices.

**Unique resources:**

- [Python `zoneinfo`](https://docs.python.org/3/library/zoneinfo.html) — time-zone handling relevant to dated occurrences and daylight-saving transitions.
- [WCAG: Dragging Movements](https://www.w3.org/WAI/WCAG22/Understanding/dragging-movements.html) — understand why an interface needs alternatives to drag-only interactions.

**Study deliverable:** Reproduce the blocked swap and broader proposal in the editing demo, then write a short before/after explanation or deliver a reviewed improvement to an edit edge case.

### Person-4 — React and TypeScript interface

**Code:** `web/src/main.tsx`, `web/src/model.ts`, `web/src/setup.tsx`, `web/src/students.tsx`, `web/src/generate.tsx`, `web/src/review.tsx`, `web/src/review-data.ts`, `web/src/timetable.tsx`, `web/src/ui.tsx`, `web/src/style.css`.

**Focus:** Trace typed data from the local API into screen state, forms, job polling and result rendering. Explain which file owns a screen and which shared components or API helpers it uses.

**Unique resources:**

- [React Quick Start](https://react.dev/learn) — components, props, state, events and rendering.
- [TypeScript Handbook](https://www.typescriptlang.org/docs/handbook/intro) — types, narrowing and modules used by the screens.
- [Vite Guide](https://vite.dev/guide/) — frontend development and production build.

**Study deliverable:** Present the Generate-to-Review interaction with a file-by-file trace and deliver a reviewed usability, accessibility or error-message improvement.

### Person-5 — API operations, worker, CLI and export

**Main app code:** API/job portions of `timetabling/app.py`, `timetabling/app_jobs.py`, `timetabling/app_worker.py`, `timetabling/app_export.py`, `timetabling/cli.py`, `scripts/run_demo.py`, `scripts/record_tanta_demo.py`.

**Focus:** Explain how the loopback API serves the UI, how long-running work is supervised, how CLI commands use the API, and how a saved result becomes a PDF or image. Also own the group's reproducible demo preparation.

**Unique resources:**

- [FastAPI First Steps](https://fastapi.tiangolo.com/tutorial/first-steps/) — routes, request handling and generated API documentation.
- [Python `subprocess`](https://docs.python.org/3/library/subprocess.html) — process ownership, return codes and cancellation.
- [Playwright for Python](https://playwright.dev/python/docs/intro) — browser installation and Python automation basics.

**Study deliverable:** Prepare a clean-machine demo checklist and run record using the [Windows Agent Runbook](WINDOWS-AGENT-RUNBOOK.md). If a Windows 11 x64 machine is available, verify the documented install, OR-Tools smoke check, both generation modes and PDF export there, recording exact versions and results. If not, document the unverified step and improve the reproducibility of the setup instructions.

`timetabling/demo.py` belongs to the separate research foundation, not the full-app demo launcher.

## Suggested three-session agenda

### Session 1 — User workflow and boundaries (75–90 minutes)

1. Amir introduces the project and accurately explains what is and is not implemented.
2. Person-5 starts the synthetic demo; the group follows the [12-minute presentation](DEMO-GUIDE.md#suggested-12-minute-full-app-presentation).
3. Everyone sketches the request path from browser to saved schedule and names one question for their code area.
4. Agree which demo machine and OS version will be used for the next session.

### Session 2 — Six code walkthroughs (90–120 minutes)

Each person has 8–10 minutes to show a real code path, not just a file list. Use each trace exercise in [Code Structure](CODE-STRUCTURE.md). The rest of the group asks: What enters this module? What does it return or save? Which rule does it enforce? What can fail?

### Session 3 — Evidence of real work (90–120 minutes)

1. Run the constrained-editing demo and ask Person-3 to explain every proposed change.
2. Have each teammate choose one meaningful improvement or reproducible issue from their assigned area.
3. Keep the change small, review it together, and run only the relevant checks for that change.
4. Record the result after it is merged or otherwise accepted. Update acknowledgements and credits to match the evidence and the institution's rules.

## Shared vocabulary

| Word | Plain meaning in this project |
|---|---|
| API | The local set of JSON routes the browser and CLI call. |
| Revision | A number that lets the app reject a change based on outdated data. |
| Variable | A choice the solver needs to make, such as the start minute or room. |
| Boolean | A yes/no value. The solver uses these to represent choices such as whether a room or group is selected. |
| Candidate domain | Times or rooms still allowed after availability and calendar filtering. |
| Constraint | A rule that a schedule must satisfy, such as no student overlap. |
| Solver status | What OR-Tools can prove within the configured search: a valid answer, a proof of infeasibility, or no conclusion before a limit. |
| Pattern | A recurring class series or one dated exam appointment. |
| Proposal | A checked preview; it does not change the saved timetable until applied. |
