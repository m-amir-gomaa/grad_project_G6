#!/usr/bin/env python3
"""Index the public undergraduate timetable corpus and extract scheduling facts."""

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

from scan_faculty_pdfs import ROOT, fetch, normalized, safe_url, space_label

FACULTY = "https://ci.tanta.edu.eg/"
INDEXES = {
    "stu_study_tables.aspx": ("teaching", None),
    "stu-exam-tables.aspx": ("exams", None),
    "stu-study2-tables.aspx": ("teaching", None),
    "News_Details.aspx?id=104296": ("exams", "summer"),
    "News_Details.aspx?id=106538": ("teaching", "first"),
}
ARCHIVE = {
    "pdf1-study.aspx": "first", "pdf2-study.aspx": "second",
    "pdf3-study.aspx": "first", "pdf4-study.aspx": "first",
    "pdf-study1.aspx": "first", "pdf-study2.aspx": "first",
}
ARCHIVE_FILES = {"tu-study1.pdf", "tu-study2.pdf"}
CURRENT_PATH = re.compile(r"/(?:stu_tables|stu_exams|stu_exam_tables)/|/exam-table-practical2026\.pdf$")
CODE = re.compile(r"(?<![A-Z0-9])[A-Z]{2,6}[- ]?\d{2,4}[A-Z]?(?![A-Z0-9])")
DATE = re.compile(r"(?<!\d)(\d{1,4})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(\d{1,4})(?!\d)")
ACTIVITY = {"محاضرة": "lecture", "سكشن": "section", "معمل": "lab", "تطبيق": "section"}
SESSION = re.compile(r"^(محاضرة|سكشن|معمل|تطبيق)\s*[:：]\s*(.+)$")
STAFF = re.compile(r"^(?:(?:أ|م)\s*\.\s*){0,2}(?:د|م)\s*(?:[./:]\s*|\s+)([\u0621-\u064a ]{4,80})$")
SUFFIX = re.compile(r"^[()]?(محاضرة|سكشن|معمل|تطبيق)[()]?$")
FIELDS = ["source_id", "page", "method", "term", "category", "fact", "kind", "course", "code", "instructor", "date", "room"]


class DocumentLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        attr = {"a": "href", "iframe": "src", "embed": "src", "object": "data"}.get(tag)
        if attr and dict(attrs).get(attr):
            self.links.append(dict(attrs)[attr])


def term_of(url):
    path = unquote(urlsplit(url).path).lower()
    if "summer" in path or "الصيف" in path:
        return "summer"
    if re.search(r"2nd|second", path):
        return "second"
    if re.search(r"1st|first|practical2026|الميدترم", path):
        return "first"
    return ""


def scraping_links(relative):
    page = urljoin(FACULTY, relative)
    parser = DocumentLinks()
    parser.feed(fetch(page).decode("utf-8-sig", "replace"))
    return page, sorted({safe_url(urljoin(page, href)) for href in parser.links})


def public_document(url, relative):
    parts = urlsplit(url)
    path = unquote(parts.path).lower()
    if parts.scheme != "https" or not path.endswith(".pdf"):
        return False
    if parts.hostname == "ci.tanta.edu.eg":
        return bool(CURRENT_PATH.search(path)) or (
            relative in ARCHIVE and path.rsplit("/", 1)[-1] in ARCHIVE_FILES)
    return (parts.hostname == "view.tanta.edu.eg" and path.startswith("/op/pdf/")
            and relative in INDEXES and "News_Details" in relative)


def discover():
    earlier = json.loads((ROOT / "data/public/source_documents.json").read_text())["documents"]
    documents = {}
    pages = {}
    archive_seen = set()
    for relative, (category, term) in INDEXES.items():
        page, links = scraping_links(relative)
        archive_seen.update(urlsplit(url).path.lstrip("/") for url in links
                            if urlsplit(url).hostname == "ci.tanta.edu.eg")
        pages[page] = 0
        for url in links:
            if public_document(url, relative):
                add_document(documents, url, page, category, term)
                pages[page] += 1
    for relative, term in ARCHIVE.items():
        if relative in archive_seen:
            page, links = scraping_links(relative)
            pages[page] = 0
            for url in links:
                if public_document(url, relative):
                    add_document(documents, url, page, "teaching", term)
                    pages[page] += 1
    for row in earlier:
        url = safe_url(row["url"])
        if public_document(url, urlsplit(row["index_page"]).path.lstrip("/")):
            add_document(documents, url, row["index_page"],
                         "teaching" if row["category"] == "teaching" else "exams", None, historical=True)
    return [documents[key] for key in sorted(documents)], pages


def add_document(documents, url, page, category, term, historical=False):
    if url not in documents:
        documents[url] = {
            "source_id": hashlib.sha256(url.encode()).hexdigest()[:16],
            "url": url,
            "filename": unquote(urlsplit(url).path.rsplit("/", 1)[-1]),
            "category": category, "term": term or term_of(url),
            "discovery": "historical_index" if historical else "public_index",
            "index_pages": [],
        }
    parents = documents[url]["index_pages"]
    if page not in parents:
        parents.append(page)


def arabic_label(value):
    # Poppler encodes some ligatures in visual order in otherwise logical text.
    text = normalized(value).replace("اال", "الا").replace("األ", "الأ").replace("اإل", "الإ")
    return re.sub(r"\(\)([0-9]+)", r"(\1)", text)


def cells(line):
    return [(round((m.start() + m.end()) / 2), arabic_label(m[0]))
            for m in re.finditer(r"\S(?:.*?\S)?(?=\s{3,}|\s*$)", line)]


def course_label(value):
    return (2 <= len(value) <= 96 and len(re.findall(r"[\u0621-\u064a]", value)) >= 3
            and not re.search(r"جدول|الطلاب|الطالب|رقم الجلوس|تصحيح|التوقيع|التوقيت|مواعيد", value)
            and not re.search(r"[^\w\s()\-،/&.]", value))


def parse_dates(value):
    for match in DATE.finditer(normalized(value)):
        left, month, right = match.groups()
        try:
            if len(left) == 4 and 2000 <= int(left) <= 2100:
                yield date(int(left), int(month), int(right)).isoformat()
            elif len(right) == 4 and 2000 <= int(right) <= 2100:
                yield date(int(right), int(month), int(left)).isoformat()
        except ValueError:
            continue


def examination_rows(lines, term):
    for raw, row in lines:
        found_date = next(parse_dates(raw), "")
        if term == "summer":
            if found_date:
                yield {"fact": "assessment_date", "date": found_date}
            for _, text in row:
                course = text.lstrip("• ").strip()
                if text.startswith("•") and course_label(course):
                    yield {"fact": "assessment", "course": course}
        if not found_date:
            continue
        for index, (_, text) in enumerate(row):
            code = CODE.fullmatch(text)
            if not code:
                continue
            # In RTL tables, the course name is the adjacent field, opposite the time.
            for neighbor in (index + 1, index - 1):
                if 0 <= neighbor < len(row) and course_label(row[neighbor][1]):
                    yield {"fact": "assessment", "course": row[neighbor][1],
                           "code": re.sub(r"[ -]", "", code[0]), "date": found_date}
                    break


def teaching_rows(lines):
    for i, (_, row) in enumerate(lines):
        for center, text in row:
            prefixed, suffix = SESSION.match(text), SUFFIX.match(text)
            if prefixed:
                activity, course = prefixed.groups()
            elif suffix and i:
                activity = suffix[1]
                previous = sorted(lines[i - 1][1], key=lambda part: abs(part[0] - center))
                course = next((name for x, name in previous if abs(x - center) <= 11 and
                               course_label(name) and not STAFF.fullmatch(name)), "")
            else:
                continue
            if not course_label(course):
                continue
            staff = ""
            for _, following in lines[i + 1:i + (5 if suffix else 4)]:
                near = next((part for x, part in sorted(following, key=lambda item: abs(item[0] - center))
                             if abs(x - center) <= 12 and STAFF.fullmatch(part)), "")
                if near:
                    staff = near
                    break
            yield {"fact": "teaching", "kind": ACTIVITY[activity], "course": course, "instructor": staff}


def extract_page(page, category, term, practical=False):
    lines = [(line, cells(line)) for line in page.splitlines() if line.strip()]
    observations = list(teaching_rows(lines) if category == "teaching" else examination_rows(lines, term))
    if category == "exams" and not observations:
        # Merged PDF table cells and scanned rows sometimes lose adjacency.
        # Preserve discrete facts without pairing a code with a date or title.
        for line, _ in lines:
            observations.extend({"fact": "assessment_date", "date": value} for value in parse_dates(line))
            if not practical:
                observations.extend({"fact": "published_code", "code": re.sub(r"[ -]", "", match[0])}
                                    for match in CODE.finditer(normalized(line)))
    if category == "teaching" or practical:
        for _, row in lines:
            for _, text in row:
                label = space_label(text, in_location_column=True)
                if label and label[2] not in {"unconfirmed", "virtual"}:
                    observations.append({"fact": "location", "kind": label[2], "room": label[1]})
    return observations


def run(command, **kwargs):
    return subprocess.run(command, capture_output=True, check=True, timeout=60, **kwargs).stdout


def ocr(document, page, segmentation):
    image = run(["pdftoppm", "-f", str(page), "-l", str(page), "-singlefile", "-r", "230", "-gray", "-png", str(document)])
    output = run(["tesseract", "stdin", "stdout", "-l", "ara+eng", "--psm", segmentation,
                  "-c", "preserve_interword_spaces=1"], input=image, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    return output.decode("utf-8", "replace")


def collect(info, cache, refresh=False):
    document = cache / (info["source_id"] + ".pdf")
    observations = []
    info = {**info, "pages": 0, "ocr_pages": 0, "facts": 0, "status": "unavailable"}
    try:
        if refresh or not document.exists():
            data = fetch(info["url"])
            if not data.startswith(b"%PDF-") or len(data) > 30 * 1024 * 1024:
                raise ValueError("attachment is not a PDF within the size limit")
            document.write_bytes(data)
        data = document.read_bytes()
        info["sha256"] = hashlib.sha256(data).hexdigest()
        info["bytes"] = len(data)
        embedded = run(["pdftotext", "-layout", str(document), "-"]).decode("utf-8", "replace")
        pages = embedded.split("\f")
        if pages[-1] == "":
            pages.pop()
        info["pages"] = len(pages)
        info["status"] = "extracted"
        practical = "practical" in info["filename"].casefold()
        def extract(page):
            return extract_page(page, info["category"], info["term"], practical)

        for number, page in enumerate(pages, 1):
            content = extract(page)
            method = "embedded_text"
            if len(normalized(page)) < 110:
                try:
                    content = extract(ocr(document, number, "6"))
                    if not content:
                        content = extract(ocr(document, number, "11"))
                    method = "ocr_candidate"
                    info["ocr_pages"] += 1
                except (OSError, subprocess.SubprocessError):
                    info["status"] = "partial"
            for item in content:
                observations.append({"source_id": info["source_id"], "page": number, "method": method,
                                     "term": info["term"], "category": info["category"], **item})
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        info["status"] = "unavailable"
        info["error"] = type(exc).__name__
    if observations:
        observations = [json.loads(item) for item in sorted({json.dumps(row, ensure_ascii=False, sort_keys=True)
                                                             for row in observations})]
    info["facts"] = len(observations)
    if info["status"] == "extracted" and not observations:
        info["status"] = "no_structured_rows"
    return info, observations


def include_reviewed_rows(results):
    reviewed = defaultdict(list)
    path = ROOT / "examples/tanta-demo/reviewed-observations.csv"
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            reviewed[row["source_id"], row.pop("source_sha256")].append(row)
    for document, rows in results:
        known = reviewed.get((document["source_id"], document.get("sha256")), ())
        if not known:
            continue
        if document["status"] == "no_structured_rows":
            document["status"] = "visually_reviewed"
        document["reviewed_facts"] = len(known)
        document["facts"] += len(known)
        rows.extend(known)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "examples/tanta-demo")
    parser.add_argument("--cache", type=Path, default=ROOT / "data/public/pdf-cache")
    parser.add_argument("--refresh", action="store_true", help="Redownload PDFs even when cached")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    args.cache.mkdir(parents=True, exist_ok=True)
    documents, pages = discover()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda row: collect(row, args.cache, args.refresh), documents))
    include_reviewed_rows(results)
    inventory = [item for item, _ in results]
    manifest = {"indexed_on": date.today().isoformat(), "index_pages": pages, "documents": inventory}
    (args.output / "sources.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                            encoding="utf-8")
    with (args.output / "observations.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        for _, rows in results:
            writer.writerows(rows)
    print(json.dumps({"documents": len(inventory), "pages": sum(row["pages"] for row in inventory),
                      "statuses": dict(Counter(row["status"] for row in inventory)),
                      "facts": sum(row["facts"] for row in inventory)}))


if __name__ == "__main__":
    main()
