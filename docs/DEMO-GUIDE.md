# Demo Runbook

This runbook gives presenters three ways to show the application. Each runnable demo is local and uses isolated example data. The [Faculty User Guide](FACULTY-GUIDE.md) is the full feature catalogue for an operator; the [captioned walkthrough](../examples/tanta-demo/demo.mp4) is the recorded presentation.

## Pick the right demo

| Demo | Use it for | Command / link |
|---|---|---|
| Synthetic full app | First-time demo of setup, generation, review and edits using a small predictable dataset. | `python -m scripts.run_demo --workspace synthetic` |
| Tanta first, second or summer | Show recognizable public course/instructor labels and the full four-year workflow. | `python -m scripts.run_demo --workspace first` (also `second` or `summer`) |
| Constrained editing | Teach direct checks, broader rearrangement, pins, undo and redo in a compact fixture. | `python -m timetabling.editing_demo --port 8765` |
| Recorded walkthrough | Show the complete flow without relying on a live solver or network. | [demo.mp4](../examples/tanta-demo/demo.mp4) |

The Tanta sources are published timetable material, but the demonstration students, registrations, availability and generated times are synthetic. Treat every generated schedule as an example to review, not as an official university timetable.

## Prepare the full-app demo

Run these commands once after installing the project dependencies. Keep the terminal open while the server runs.

### Windows PowerShell

The current documented path uses 64-bit Python 3.13, Node.js 22.12 or later, and `uv`:

```powershell
uv sync --locked --python 3.13
npm ci --prefix web
npm run build --prefix web
uv run --locked playwright install chromium
uv run --locked python -c "from timetabling.solver_runtime import check_cp_sat_runtime; check_cp_sat_runtime(); print('OR-Tools is ready.')"
uv run --locked python -m scripts.run_demo --workspace synthetic
```

Use `--workspace first`, `second` or `summer` to load one of the Tanta examples. Open the URL printed by the command. Stop the demo with **Ctrl+C**.

**Windows status:** this setup is documented and the locked project dependencies include Windows x64 packages, but native Windows execution has not yet been verified. Record the Windows version, Python version, smoke-check result and demo outcome before presenting Windows support as confirmed.

For a teammate-by-teammate native Windows acceptance run, follow the [Windows Agent Runbook](WINDOWS-AGENT-RUNBOOK.md). It includes generation and PDF-export checks and a report template.

### NixOS

```sh
nix-shell --run 'uv run --locked python -m scripts.run_demo --workspace synthetic'
```

For Tanta, replace `synthetic` with `first`, `second` or `summer`. The project shell supplies the native libraries needed by OR-Tools.

### Other systems with project dependencies installed

Build the frontend, install Chromium once, and start the demo:

```sh
npm ci --prefix web
npm run build --prefix web
uv run --locked playwright install chromium
uv run --locked python -m scripts.run_demo --workspace synthetic
```

The demo launcher runs an OR-Tools smoke check before starting and creates a temporary database. If the default port is busy, pass `--port 0` to let the operating system choose an available port.

## Suggested 12-minute full-app presentation

### 0:00–1:00 — State the problem

Explain that one schedule must account for assigned instructors, rooms, calendars, course registrations and students taking courses across years. The app offers a locally saved timetable suggestion for one operator.

### 1:00–3:00 — Show the starting data

Open **Students (الطلاب)** and point out the four year filters. Explain that duplicate-looking rows are separate synthetic students. Open **Settings (الإعدادات)** and show courses, assigned professors, room types and term calendars. Do not imply that the synthetic availability is a college rule.

### 3:00–6:00 — Generate teaching

Open **Generate (إنشاء)**, select the first term and teaching, then start generation. While it runs, explain that generation is a background job. When it completes, point out the four-year result and the shared-resource / cross-year checks.

### 6:00–8:00 — Review the result

Open a year view, show the week filter if teaching is displayed, select a class and request a direct move or swap. Explain that a proposal is checked before it is applied. Use the editing demo below to show a deterministic blocked move and broader repair.

### 8:00–10:00 — Generate exams

Return to Generate, select exams and start a separate run. Explain that exams use dated assessment windows rather than recurring weekly patterns.

### 10:00–12:00 — Export and close

Download a PDF. Close by restating the limit: the generated times are synthetic, and any schedule must be checked by the person responsible for the college calendar and rules.

## 6-minute constrained-editing presentation

Start the separate interactive demo (on NixOS, wrap the command in `nix-shell --run`):

```sh
uv run --locked python -m timetabling.editing_demo --port 8765
```

Open **http://127.0.0.1:8765**.

1. Select **Programming 1** and ask for a swap with **Data Structures**. Point out the conflict with **Computational Mathematics**.
2. Ask for **اقتراح ترتيب أوسع** (broader arrangement). Read the entire before/after list; the search does not apply changes by itself.
3. Apply the proposal. Explain that all nine dated appointments change together.
4. Undo once and show that the complete operation is restored. Redo it if time allows.
5. Try the direct swap with **Databases** and point out that different durations and repetition counts can still be checked.

The fixture intentionally contains eight recurring patterns, 21 dated occurrences, odd/even academic weeks, a daylight-saving boundary, cross-year attendance, shared resources and a pin. It is a teaching fixture, not Tanta data.

## Before presenting

- Build `web/dist` before using `scripts.run_demo`; the launcher requires that file.
- Run the OR-Tools smoke check once on the presentation computer.
- Start the demo before the audience arrives and confirm the printed URL opens.
- Keep the recorded video available in case live generation is slow or a presentation machine is unavailable.
- Use the synthetic workspace for a short, predictable first walkthrough; use Tanta only when the public course labels add value.
- Stop the server when finished. The demo's temporary database is removed on shutdown; it does not replace or modify the normal saved workspace.

## Recovery notes

| Symptom | First step |
|---|---|
| `web/dist/index.html` is missing | Run `npm run build --prefix web`. |
| OR-Tools cannot load or fails its smoke check | Run the locked setup for the current OS, then rerun the smoke check. On NixOS, launch from `nix-shell`. On Windows, record the failure rather than claiming native support. |
| Port 8765 is occupied | Use `--port 0` and open the URL printed by the launcher. |
| Generation is slow or no schedule is found | Check the selected demo, keep the small synthetic example for live use, and switch to the recorded walkthrough if time is short. A failed bounded search is not proof that every possible timetable is impossible. |

For the code behind the demo, read the [guided code structure](CODE-STRUCTURE.md), especially Person-2 (generation), Person-3 (editing), and Person-5 (local runtime and export).
