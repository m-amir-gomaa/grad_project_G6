# Tanta FCI timetable demo

[Watch the complete captioned walkthrough](demo.mp4). It shows CLI loading, student and CSV review, Arabic settings, joint teaching generation, checked timetable editing, PDF download and the dated exam schedule.

## Start the live demo

From the repository root, start a clean app with the first-term data already loaded:

```sh
nix-shell --run 'uv run --locked python -m scripts.run_demo --workspace first'
```

Open the URL printed by the command. Use `--workspace second` or `--workspace summer` to load the other published periods. Each run uses a temporary database, so the examples start clean and are removed when the server stops. On systems without NixOS, run the same `uv run --locked python -m scripts.run_demo ...` command directly.

## Use a demo workspace

| Workspace | Publication period | Inputs |
| --- | --- | --- |
| [First term](workspaces/first) | First-term teaching and midterm exams, 2026–2027 | Twelve courses and four year CSVs |
| [Second term](workspaces/second) | Second-term midterm exams, 2025–2026 | Twelve published course codes and four year CSVs |
| [Summer term](workspaces/summer) | Summer teaching and exams, 2025–2026 | Twelve courses and four year CSVs |

Each workspace has 48 synthetic students split across four years, including four cross-year registrations. Start a separate local database for each workspace. Run `load-workspace` with the chosen directory, then `generate TERM teaching` and `generate TERM exams`. [CLI and local API guide](../../docs/CLI-API.md).

## Source coverage

The December 2026 snapshot covers 88 public PDFs and 157 pages. It contains 1,271 scheduling observations across the full source inventory.

- [sources.json](sources.json) lists the public timetable PDFs, discovery pages, hashes, page counts, and extraction outcomes. The crawl covers PDFs from the official undergraduate teaching and exam indexes, their available teaching archive PDFs, the two relevant faculty announcements, and previously catalogued timetable links. [Teaching index](https://ci.tanta.edu.eg/stu_study_tables.aspx) · [Examination index](https://ci.tanta.edu.eg/stu-exam-tables.aspx) · [Teaching archive](https://ci.tanta.edu.eg/stu-study2-tables.aspx) · [Summer exams](https://ci.tanta.edu.eg/News_Details.aspx?id=104296) · [Old-regulation teaching announcement](https://ci.tanta.edu.eg/News_Details.aspx?id=106538).
- [observations.csv](observations.csv) holds text-derived facts and explicitly marked OCR candidates. Two scanned exam sheets were visually reviewed. Their transcribed rows are preserved in [reviewed-observations.csv](reviewed-observations.csv) and included in the combined observations. A standalone code or date is stored separately when the PDF does not support a reliable row association. `no_structured_rows` identifies a PDF that was inventoried and inspected without a usable structured fact.
- [selection.csv](selection.csv) lists the reviewed demo course and instructor labels with their source IDs and page references. The second-term course labels and codes come from exam timetables, and their instructor assignment is modeled. Full instructor names in the first-term sample use the shorter timetable labels and matching names on the summer sheets. Rooms use observed public labels.
- The runnable datasets model the teaching weeks, availability, room capacities, sections, and student registrations. Generated times and rooms are suggestions from those synthetic inputs. Student rosters, seat numbers, individual academic information, and original faculty PDFs are outside the demo dataset.

## Reproduce

From the repository root, run the following. The scraper uses Poppler and Tesseract with Arabic and English data, and caches its copies of timetable PDFs in the ignored PDF cache.

```sh
python3 scripts/scrape_tanta_schedules.py
python3 scripts/build_tanta_demo.py
```

The video uses the built frontend, Chromium, the Playwright recording helper, Poppler and an FFmpeg build with libass and libx264. Run the recorder from the repository root:

```sh
npm run build --prefix web
uv run --locked playwright install ffmpeg
uv run --locked python -m scripts.record_tanta_demo
```

On NixOS, the default `PLAYWRIGHT_BROWSERS_PATH` may point into the read-only Nix store. Use a writable cache for the FFmpeg install and recording command:

```sh
nix-shell --run 'npm run build --prefix web'
nix-shell --run 'PLAYWRIGHT_BROWSERS_PATH=/tmp/g6-playwright-browsers uv run --locked playwright install ffmpeg'
nix-shell --run 'PLAYWRIGHT_BROWSERS_PATH=/tmp/g6-playwright-browsers uv run --locked python -m scripts.record_tanta_demo'
```

The recorder opens its own temporary loopback server and database. The temporary Playwright cache path can be removed after recording.
