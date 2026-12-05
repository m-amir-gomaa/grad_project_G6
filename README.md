# College Timetabling — Graduation Project G6

A local Arabic-language app for setting a college timetable. Enter students’ registered courses, generate a joint schedule for all four years, then review, edit and download it. The setup covers courses, fixed professors, halls and labs, working hours, teaching weeks and assessment windows for first, second and summer terms.

## Run locally

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Node.js 22.12 or later. From the repository root, run:

```sh
uv sync --locked
npm ci --prefix web
npm run build --prefix web
uv run --locked playwright install chromium
uv run --locked python -m timetabling.app
```

Open **http://127.0.0.1:8765**. On NixOS, enter `nix-shell` first and skip the Playwright browser installation. The shell supplies Chromium and the native libraries required by OR-Tools. The server uses a system `chromium` if available, otherwise it uses the Playwright-installed browser. Set `G6_CHROMIUM` to choose a particular Chromium executable.

Start in **Settings** to enter real scheduling inputs. For a walkthrough, load the synthetic example on the empty Students page. It includes 16 registrations across four years, a student taking a course from another year, a shared professor and lab, and odd/even groups. Generate teaching and examination schedules separately. The year tabs filter the joint result.

## Review and export

- Select a class to check a move or time-only/time-and-room swap. The app checks every active date, the entered calendar, shared resources, and student attendance across years. If a direct edit is blocked, ask for a broader proposal and review its additional changes before applying it.
- Pin whole patterns and undo or redo each applied operation. Editing inputs marks older schedules as out of date. Regenerate before downloading.
- Export one year or all four as PDF, PNG, or JPEG. The selected layout uses the saved placements and their Arabic timetable labels. Multi-page image exports download as a ZIP. Teaching and exam schedules in separate saved scopes act as bookings for each other.

The app stores its setup, student lists, schedules, and job history in `data/private/app.sqlite`. Use `--database /path/to/app.sqlite` and `--port 8765` to choose another local workspace. Shut down the server before copying the database and its matching `.artifacts` directory for backup.

## CLI and public-timetable demo

The JSON CLI drives the same local API as the browser. It can load a workspace, generate schedules, check and apply edits, and download validated files. [CLI commands and API guide](docs/CLI-API.md).

The Tanta FCI demo includes an inventory of official timetable sources, extracted scheduling facts, and first-term, second-term and summer workspaces with public course and instructor details and synthetic student registrations. [Explore the demo files](examples/tanta-demo/README.md) · [Watch the walkthrough](examples/tanta-demo/demo.mp4).

## Checks and references

```sh
uv run --locked python -m unittest discover -s tests -v
npm run build --prefix web
```

The synthetic demonstration and regression fixtures exercise the local workflow. Solver runtime for a complete faculty dataset remains unmeasured. Generation uses one-minute precision and models up to 16 groups per component and three rooms per joint session. Broader edits search up to 20 choices per pattern, including its current placement, plus the explicitly requested target.

[Features](docs/FEATURES.md) · [Student CSV](docs/STUDENT-CSV.md) · [Scheduling specification](docs/SPECIFICATION.md) · [Editing contract](docs/EDITING.md) · [Timetable layouts](docs/TIMETABLE-FORMAT.md) · [Technology](docs/TECH-STACK.md) · [FigCraft design](design/README.md) · [Source research and pilot](research/README.md)
