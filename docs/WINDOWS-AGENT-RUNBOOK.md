# Native Windows Runbook for a Local Agent

Use this procedure on **each teammate's own Windows machine** to check out, start and exercise the G6 app. Run it with a local coding agent on that machine, or with access the teammate and project owner have explicitly arranged. Do not try to reach or control another person's computer from this session.

The repo currently documents Windows 11 x64 as the expected setup, but native Windows execution is not yet verified. A successful report from one computer is evidence for that computer's recorded versions; repeat the run on each machine before claiming that the project was checked across the team.

## Agent task and boundaries

Copy this task to the agent running locally:

> Validate this project on this Windows machine using the synthetic demo only. Use the locked project dependencies and do not edit application code, dependency lockfiles, or Git history. Do not use real student records. Do not request or read credentials. Do not elevate privileges, install system-wide software, stop processes you did not start, or commit/push changes. Run the preflight, locked setup, OR-Tools smoke check, synthetic demo, one teaching generation, one exam generation, and PDF export below. Report each result separately and preserve useful error text without secrets. If a prerequisite is missing, a system-level change is needed, or a step fails, stop at that boundary and report it rather than changing the machine or substituting another solver.

## Requirements

- Windows 11, 64-bit x86 (`x64`), tested in **PowerShell**, not WSL.
- 64-bit Python 3.13.
- Node.js 22.12 or later and npm.
- `uv` and Git.
- Internet access for the first dependency and Chromium downloads.

Official installation references: [Python for Windows](https://www.python.org/downloads/windows/), [Node.js downloads](https://nodejs.org/en/download/), [uv installation](https://docs.astral.sh/uv/getting-started/installation/), [OR-Tools installation](https://developers.google.com/optimization/install), and [Playwright Python installation and supported systems](https://playwright.dev/python/docs/intro). If a required system tool is missing, ask the teammate to install it through the team's normal process; the agent must not elevate or run a downloaded install script.

Use a clean working copy at the current team-approved commit. If using an existing checkout, record its commit and inspect status before running commands. Do not reuse another person's saved database.

## 1. Record the starting machine and checkout

Open PowerShell in the repository root. Record the Windows edition, build and architecture, PowerShell version, and project commit:

```powershell
Get-ComputerInfo | Select-Object WindowsProductName, WindowsVersion, OsBuildNumber, OsArchitecture
$PSVersionTable.PSVersion
git rev-parse HEAD
git status --short --branch
```

The expected working tree is clean. If it is not clean, do not discard or overwrite changes; report them and use a separate clean checkout.

Confirm the tools are available:

```powershell
python --version
uv --version
node --version
npm --version
git --version
```

If `python` does not resolve to Python 3.13, or Python is not 64-bit, stop and report the version issue before dependency setup.

## 2. Install only the locked project dependencies

From the repository root, run each command and check `$LASTEXITCODE` before continuing:

```powershell
uv sync --locked --python 3.13
if ($LASTEXITCODE -ne 0) { throw "Locked Python dependency setup failed." }

npm ci --prefix web
if ($LASTEXITCODE -ne 0) { throw "Locked frontend dependency setup failed." }

npm run build --prefix web
if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." }

uv run --locked playwright install chromium
if ($LASTEXITCODE -ne 0) { throw "Playwright Chromium installation failed." }
```

Do not run `uv lock`, `uv add`, `pip install ortools`, `npm install`, or upgrade packages to work around a failure. Those actions change or bypass the reviewed dependency lock. Record the failing command and its error instead.

## 3. Check the Python and OR-Tools runtime

First confirm that the project environment is using 64-bit x64 Python 3.13 and the locked OR-Tools package:

```powershell
uv run --locked python -c "import platform, struct, sys, ortools; print('Python:', sys.version); print('Architecture:', platform.machine(), struct.calcsize('P') * 8, 'bit'); print('OR-Tools:', ortools.__version__); assert sys.version_info[:2] == (3, 13); assert platform.machine().lower() in ('amd64', 'x86_64'); assert struct.calcsize('P') * 8 == 64"
if ($LASTEXITCODE -ne 0) { throw "Project Python or architecture check failed." }
```

Then run the project's actual solver smoke check:

```powershell
uv run --locked python -c "from timetabling.solver_runtime import check_cp_sat_runtime; check_cp_sat_runtime(); print('OR-Tools CP-SAT smoke check: PASS')"
if ($LASTEXITCODE -ne 0) { throw "OR-Tools could not solve the runtime smoke model." }
```

Do not call the solver “working” based only on `import ortools`; the smoke check must complete.

## 4. Start a clean synthetic demo

Use a terminal the agent owns and keep it open. This demo creates a temporary database and uses no real faculty or student data:

```powershell
uv run --locked python -m scripts.run_demo --workspace synthetic --port 8765
```

Expected startup output reports **4 courses** and **16 synthetic registrations**, then gives a local URL. If port 8765 is occupied, do not stop the other process. Choose another unused port, for example `8766`, and use that port in every command below.

## 5. Check the local app and generate schedules

Open a **second PowerShell window** in the same repository. Set `$G6Url` to the exact URL printed by the demo:

```powershell
$G6Url = "http://127.0.0.1:8765"
$PageResponse = Invoke-WebRequest -Uri $G6Url -TimeoutSec 10 -UseBasicParsing
$State = Invoke-RestMethod -Uri "$G6Url/api/state" -TimeoutSec 10
[pscustomobject]@{
    PageStatus = $PageResponse.StatusCode
    Courses = $State.setup.courses.Count
    Students = $State.students.Count
    Revision = $State.revision
}
if ($PageResponse.StatusCode -ne 200) { throw "The app page did not return HTTP 200." }
if ($State.setup.courses.Count -ne 4 -or $State.students.Count -ne 16) { throw "The synthetic demo state does not match the expected fixture." }
```

Expected results: page status `200`, 4 courses, 16 students. If the teammate or local agent can inspect the browser, open `$G6Url/#students`, confirm the Arabic interface renders, and record that browser check separately from the HTTP check.

Now exercise CP-SAT through the same local API used by the browser. Each command waits for its job to finish and prints a JSON result:

```powershell
$TeachingRaw = uv run --locked python -m timetabling.cli --url $G6Url generate first teaching
if ($LASTEXITCODE -ne 0) { throw "Teaching generation failed." }
$Teaching = ConvertFrom-Json -InputObject ($TeachingRaw -join [Environment]::NewLine)
$Teaching | Format-List
if ($Teaching.status -ne "complete") { throw "Teaching generation did not complete successfully." }
$TeachingResultId = $Teaching.result_id
if (-not $TeachingResultId) { throw "Teaching result ID is missing." }

$ExamRaw = uv run --locked python -m timetabling.cli --url $G6Url generate first exams
if ($LASTEXITCODE -ne 0) { throw "Exam generation failed." }
$Exam = ConvertFrom-Json -InputObject ($ExamRaw -join [Environment]::NewLine)
$Exam | Format-List
if ($Exam.status -ne "complete") { throw "Exam generation did not complete successfully." }
$ExamResultId = $Exam.result_id
if (-not $ExamResultId) { throw "Exam result ID is missing." }
```

The CLI returns formatted multi-line JSON; the commands above join its output before parsing. If parsing fails, preserve the raw output and report the failure. Do not mark a run successful unless the job status is `complete` and a result ID is present.

## 6. Verify PDF export

Export the teaching result to a unique directory under the current user's temporary folder:

```powershell
$ExportDirectory = Join-Path $env:TEMP ("g6-windows-demo-" + [guid]::NewGuid().ToString("N"))
$ExportRaw = uv run --locked python -m timetabling.cli --url $G6Url export $TeachingResultId pdf --directory $ExportDirectory
if ($LASTEXITCODE -ne 0) { throw "PDF export failed." }
$Export = ConvertFrom-Json -InputObject ($ExportRaw -join [Environment]::NewLine)
$Export | Format-List
if (-not (Test-Path -LiteralPath $Export.file -PathType Leaf)) { throw "Exported PDF was not found." }
$PdfFile = Get-Item -LiteralPath $Export.file
if ($PdfFile.Length -le 0) { throw "Exported PDF is empty." }
$PdfFile | Select-Object FullName, Length
```

Keep the returned PDF path in the report. The file contains synthetic timetable output only.

## 7. Stop only the demo started for this run

Return to the first PowerShell window and press **Ctrl+C**. Do not use `Stop-Process` against a PID found by searching for Python or uv. The demo's temporary database is removed when its process shuts down. If this agent created the export directory and has finished recording its result, it may remove only that exact directory it created; otherwise leave it for the teammate.

Finally, record:

```powershell
git status --short --branch
```

The validation should not modify tracked source files or lockfiles. Report any status changes instead of reverting them.

## Report template

Complete one report for **each** Windows machine:

```text
Machine label (use the teammate's chosen alias, not personal account details):
Windows edition/build/architecture:
PowerShell version:
Project commit:
Python version/architecture:
uv version:
Node/npm versions:
uv sync --locked: PASS / FAIL
npm ci: PASS / FAIL
frontend build: PASS / FAIL
Playwright Chromium install: PASS / FAIL
OR-Tools CP-SAT smoke check: PASS / FAIL
Demo API: HTTP status, course count, student count
Browser opened and checked: YES / NO / unavailable
Teaching generation: status and result ID
Exam generation: status and result ID
PDF export: PASS / FAIL, output path and byte size
Git status after run:
First failing command and concise error, if any:
```

## How to classify the result

- **Environment installed:** locked dependency sync, frontend install/build and Chromium install passed.
- **Solver runtime verified:** the CP-SAT smoke model solved.
- **Application started:** the synthetic demo returned HTTP 200 and the expected sample counts.
- **Generation verified:** both teaching and exam jobs returned `complete` with result IDs.
- **Export verified:** the generated PDF exists and has nonzero size.
- **Browser verified:** a person or local browser agent opened the UI and checked it rendered. API success alone is not browser verification.
- **Windows checked:** use this only when the report records the native Windows OS/build and all required stages passed on that machine. One successful machine does not establish that every teammate's machine passed.

Do not use **complete**, **Windows-supported**, or **full-faculty-ready** as a conclusion from the smoke check alone. Full-faculty performance remains unmeasured.
