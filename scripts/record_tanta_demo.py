"""Record the real local Tanta demo with English captions and Arabic UI."""

import argparse
import base64
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from html import escape
from pathlib import Path

import uvicorn
from playwright.sync_api import expect, sync_playwright

from timetabling.app import create_app
from timetabling.cli import Client

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples/tanta-demo"
CHROMIUM = os.environ.get("G6_CHROMIUM") or shutil.which("chromium")


@contextmanager
def running_app(folder):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        base = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(create_app(folder / "recording.sqlite"), log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                if not thread.is_alive():
                    raise RuntimeError("The local demo server failed to start.")
                time.sleep(.05)
            else:
                raise RuntimeError("The local demo server did not respond.")
            yield base
        finally:
            server.should_exit = True
            thread.join(10)


def button(page, name):
    return page.get_by_role("button", name=name, exact=True)


def pause(page, seconds=3):
    page.wait_for_timeout(round(seconds * 1000))


def cli(base, *args):
    raw = subprocess.check_output([sys.executable, "-m", "timetabling.cli", "--url", base, *args],
                                  cwd=ROOT, text=True, timeout=40)
    return json.loads(raw)


def card(page, eyebrow, title, description, content):
    page.set_content(f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>{escape(title)}</title>
    <style>
    * {{box-sizing:border-box}}
    body {{margin:0; background:#f3f6fb; color:#17243a; font:24px/1.46 system-ui,sans-serif}}
    main {{width:min(1080px,90vw); margin:0 auto; padding:96px 0 24px}}
    header {{border-top:3px solid #315df5; padding-top:25px}}
    small {{color:#315df5; font-weight:700; letter-spacing:.09em; text-transform:uppercase}}
    h1 {{font-size:62px; line-height:1.08; letter-spacing:-.045em; margin:16px 0 20px}}
    p {{color:#475672; max-width:880px}}
    pre {{margin-top:34px; overflow-wrap:anywhere; white-space:pre-wrap; word-break:break-word;
          padding:25px 35px; border-radius:12px; background:#17243a; color:#f4f7fe; font-size:21px}}
    .facts {{background:white; padding:24px 35px; border:1px solid #d9e1ee; border-radius:12px;
             margin-top:42px; display:grid; grid-template-columns:repeat(3,1fr); gap:25px}}
    .facts strong {{display:block; font-size:43px; line-height:1.2}}
    img {{display:block; width:970px; height:auto; margin:0 auto; border:1px solid #d9e1ee}}
    .paper {{padding-top:22px}}
    </style><main class="{'paper' if content.startswith('<img') else ''}"><header>
    <small>{escape(eyebrow)}</small><h1>{escape(title)}</h1><p>{escape(description)}</p></header>{content}</main></html>""")


def timestamp(seconds):
    millis = round(seconds * 1000)
    hours, remainder = divmod(millis, 3_600_000)
    mins, remainder = divmod(remainder, 60_000)
    secs, ms = divmod(remainder, 1000)
    return f"{hours:02}:{mins:02}:{secs:02},{ms:03}"


def captions(path, cues, end):
    lines = []
    for i, (start, caption) in enumerate(cues):
        finish = cues[i + 1][0] if i + 1 < len(cues) else end
        lines.append(f"{i + 1}\n{timestamp(start)} --> {timestamp(finish)}\n{caption}\n")
    path.write_text("\n".join(lines), encoding="utf-8")


def build_mode(page, mode):
    page.goto(page.url.split("#")[0] + "#generate")
    page.get_by_label("نوع الجدول").select_option(mode)
    button(page, "إنشاء الجدول").click()
    page.wait_for_url(re.compile(r"#review/"), timeout=40_000)
    expect(page.get_by_role("heading", name="راجع الجدول ثم حمّله")).to_be_visible()
    return page.url.split("#review/")[1]


def first_available_swap(page):
    for _ in range(12):
        node = page.locator(".graph-node.eligible").first
        if node.count():
            return node
        next_page = button(page, "البدائل التالية")
        if not next_page.count() or not next_page.is_enabled():
            break
        next_page.click()
    raise RuntimeError("No checked swap was available in the recorded timetable.")


def film(base, work, output):
    state = cli(base, "load-workspace", str(DEMO / "workspaces/first"))
    document_count = len(json.loads((DEMO / "sources.json").read_text(encoding="utf-8"))["documents"])
    with sync_playwright() as tools, tools.chromium.launch(executable_path=CHROMIUM) as browser:
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, accept_downloads=True,
                                      record_video_dir=work, record_video_size={"width": 1440, "height": 1000})
        page = context.new_page()
        page.set_default_timeout(12_000)
        video = page.video
        start = time.monotonic()
        cues = []

        def mark(text):
            cues.append((time.monotonic() - start, text))

        mark("A local demonstration built from published timetable details and synthetic registrations.")
        card(page, "Graduation Project G6", "College timetabling",
             "Tanta FCI schedules informed the example. The app generates its own timetable for the synthetic registrations.",
             f'<div class="facts"><div><strong>{document_count}</strong>public timetable PDFs</div>'
             f'<div><strong>{len(state["students"])}</strong>synthetic registrations</div><div><strong>4</strong>year groups</div></div>')
        pause(page, 4)
        mark("Load the same example in one CLI call. Commands return JSON for agent workflows.")
        card(page, "Automation", "Load the demo workspace",
             "The CLI sends the setup and four course-only CSVs to the same local API the browser uses.",
             f'<pre>$ python -m timetabling.cli load-workspace examples/tanta-demo/workspaces/first\n'
             f'  {len(state["setup"]["courses"])} courses · {len(state["students"])} registrations loaded\n\n'
             '$ python -m timetabling.cli schema\n  OpenAPI operations and typed request bodies</pre>')
        pause(page, 5)

        mark("Review student registrations by year. Each student record contains course references.")
        page.goto(base + "/#students")
        expect(page.get_by_role("heading", name="أضف الطلاب")).to_be_visible()
        pause(page, 3)
        page.get_by_role("button", name=re.compile("السنة الثالثة")).click()
        pause(page, 2)

        mark("Preview a year CSV. The app catches repeated imports before any registrations are added.")
        page.get_by_role("button", name=re.compile("السنة الأولى")).click()
        page.get_by_role("button", name=re.compile("رفع ملف")).click()
        dialog = page.get_by_role("dialog")
        dialog.locator('input[type="file"]').set_input_files(DEMO / "workspaces/first/students-year-1.csv")
        expect(dialog.get_by_text("سبق استيراد هذا الملف.", exact=False)).to_be_visible()
        pause(page, 4)
        button(dialog, "إلغاء").click()

        mark("Courses and instructor names come from public timetables. Availability and group sizes are modeled.")
        page.get_by_role("link", name="الإعدادات", exact=True).click()
        expect(page.get_by_role("heading", name="إعدادات الجدول")).to_be_visible()
        pause(page, 3.5)

        mark("Generate teaching for all four years together, using shared professors, rooms and registrations.")
        teaching = build_mode(page, "teaching")
        pause(page, 2.5)
        button(page, "السنة الرابعة").click()
        pause(page, 3)

        mark("Check swaps against every active date. The graph explains blocked alternatives and marks eligible ones.")
        button(page, "تعديل الجدول").click()
        button(page, "تبديل").click()
        expect(page.locator(".graph-node").first).to_be_visible()
        page.locator(".graph-panel").scroll_into_view_if_needed()
        pause(page, 4)
        swap = first_available_swap(page)
        swap.click()

        mark("Preview the before and after times and every affected date. Apply the whole change together.")
        expect(button(page, "تطبيق التعديل")).to_be_enabled()
        page.locator(".proposal-panel").scroll_into_view_if_needed()
        pause(page, 4)
        button(page, "تطبيق التعديل").click()
        expect(button(page, "تراجع")).to_be_enabled()
        pause(page, 2)

        mark("Undo restores the previous valid timetable. Pins keep chosen classes fixed during later edits.")
        button(page, "تراجع").click()
        expect(button(page, "إعادة")).to_be_enabled()
        button(page, "تثبيت الحصة").click()
        expect(page.get_by_text("هذه الحصة مثبتة.")).to_be_visible()
        pause(page, 3)
        button(page, "العودة للعرض").click()

        mark("Export a single year or the whole timetable as PDF, PNG or JPEG.")
        button(page, "تحميل الجدول").click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_label("السنوات المطلوبة").select_option("1")
        button(dialog, "إعداد الملف").click()
        expect(button(dialog, "تحميل الملف")).to_be_enabled(timeout=35_000)
        pause(page, 2)
        with page.expect_download() as downloaded:
            button(dialog, "تحميل الملف").click()
        pdf = work / "export.pdf"
        downloaded.value.save_as(pdf)
        button(dialog, "إغلاق").click()

        mark("This is the actual exported timetable page, rendered as an Arabic print grid.")
        subprocess.run(["pdftoppm", "-f", "1", "-l", "1", "-scale-to", "1300", "-singlefile", "-png",
                        str(pdf), str(work / "export")], check=True)
        image = base64.b64encode((work / "export.png").read_bytes()).decode("ascii")
        card(page, "Downloaded PDF", "Year 1 teaching timetable", "",
             f'<img alt="Downloaded timetable page" src="data:image/png;base64,{image}">')
        pause(page, 5)

        mark("Generate the dated exam timetable from the same workspace. The teaching result stays saved.")
        page.goto(base + "/?demo=exams#generate")
        exams = build_mode(page, "exams")
        pause(page, 4)
        result = Client(base).request("/api/results/" + exams)
        assert len(result["patterns"]) == len(state["setup"]["courses"])
        assert result["id"] != teaching

        mark("The repository includes the source inventory, all three demo workspaces and the automation instructions.")
        card(page, "Reproduce the demo", "Three demo workspaces",
             "Run the first, second or summer example in its own local database.",
             "<pre>$ python -m timetabling.cli generate first teaching\n"
             '$ python -m timetabling.cli result RESULT_ID\n'
             "$ python -m timetabling.cli export RESULT_ID pdf --year 1</pre>")
        pause(page, 4)
        end = time.monotonic() - start
        context.close()
        video.save_as(work / "capture.webm")
    captions(work / "captions.srt", cues, end)
    video_filter = ("pad=1440:1120:0:0:color=0x142039,"
                    "subtitles=captions.srt:force_style='FontName=DejaVu Sans,FontSize=9,MarginV=7,Outline=0,Shadow=0'")
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "warning", "-y", "-i", "capture.webm", "-vf",
                    video_filter, "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-an", str(output)], check=True, cwd=work)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEMO / "demo.mp4")
    args = parser.parse_args()
    if not (ROOT / "web/dist/index.html").is_file():
        parser.error("Build the browser app with npm run build --prefix web first.")
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="g6-recording-") as temporary:
        work = Path(temporary)
        with running_app(work) as base:
            film(base, work, output)


if __name__ == "__main__":
    main()
