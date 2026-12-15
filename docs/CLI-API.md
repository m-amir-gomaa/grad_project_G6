# CLI and local API

Start the application server with a database for this session. Omit `--database` to use the normal workspace. The same server handles CLI and browser actions. On NixOS, run the app inside `nix-shell` to make the native OR-Tools libraries available.

```sh
uv run --locked python -m timetabling.app --database data/private/tanta-first.sqlite
```

In another terminal, run the example below. Use a fresh database for `load-workspace`.

```sh
g6() { uv run --locked python -m timetabling.cli "$@"; }

g6 load-workspace examples/tanta-demo/workspaces/first
g6 generate first teaching
g6 state
g6 result RESULT_ID
g6 export RESULT_ID pdf --directory /tmp/g6-exports
```

Copy `result_id` from the successful generation response. Omit `--year` for all four years or supply `--year 1` through `--year 4`. Use `png` or `jpeg` for images and `--view rooms` for the room layout. Multi-page image exports arrive as ZIP files. The CLI preserves existing files in the output directory.

| Command | Use |
| --- | --- |
| `state`, `schema`, `result ID` | Read the workspace, API schema or one saved result |
| `load-workspace DIR` | Load `setup.json` and one or more `students-year-N.csv` files as a single transaction in a fresh database |
| `setup FILE`, `add-student YEAR COURSE...`, `remove-student ID` | Maintain the saved setup and course-only registrations |
| `csv YEAR FILE` | Preview import errors and duplicate status. Add `--commit` to save or `--confirm-duplicate` to allow a repeat |
| `generate TERM MODE`, `export ID FORMAT` | Start work and wait. Add `--no-wait` to receive the queued job immediately |
| `job ID`, `wait ID`, `cancel ID`, `download ID` | Poll, wait, cancel or retrieve the attachment from a completed export |
| `partners ID PATTERN`, `preview ID INTENT.json`, `apply ID PROPOSAL --revision N` | Check whole-pattern alternatives, preview an edit, then apply its server-held proposal |
| `pin ID PATTERN`, `unpin ID PATTERN`, `undo ID`, `redo ID` | Change the current result through the same revision checks as the UI |

Use `--url http://127.0.0.1:OTHER_PORT` before the command for a different local server. Successful responses and job statuses are JSON on stdout. Request errors are JSON on stderr with exit code 1. Argument errors use exit code 2. A failed, interrupted, cancelled or unresolved job uses exit code 3 and leaves its details on stdout. CSV preview returns validation errors in its response. A polling timeout includes the job ID and leaves the server job running.

## Direct HTTP access

GET `http://127.0.0.1:8765/openapi.json` for request models and routes, or run `g6 schema`. Use the loopback server address and `Content-Type: application/json` on JSON mutations. The application uses input revisions for setup, registrations and generation. Result edits and export use the saved result's revision. On HTTP 409, reread the relevant state and recalculate the operation.

To import a workspace, POST `/api/workspace/import` with `revision`, the object from `setup.json`, and `registration_csv` mapping each year to its UTF-8 CSV contents. Every supplied course needs a unique reference. An error in any file rolls back the whole import.

An edit intent for `g6 preview` looks like this:

```json
{
  "kind": "move",
  "selected": "PATTERN_ID",
  "target": {"day": 0, "minute": 630, "rooms": ["hall-1"]},
  "mode": "time_only"
}
```

Use Monday = 0 through Sunday = 6 for teaching, or an ISO date for a dated exam. The example requests 10:30. Pass `--broader` to request a broader proposal when the direct check fails. Apply uses the returned `proposal_id` and `revision` after the changes have been reviewed.
