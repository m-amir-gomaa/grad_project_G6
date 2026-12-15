"""Compare, preview and commit whole-pattern operations over saved snapshots."""

from dataclasses import asdict

from .app_store import (
    AppError, advance_timeline, check_current, dumps, find_result, loads, public_result, reservations, workspace,
)
from .editing import Move, RejectedEdit, Request
from .patterns import Intent, PatternEditor, Proposal, Slot, series_slot

MESSAGES = {
    "calendar": "الوقت خارج أيام وساعات التقويم",
    "weekly_target": "الوقت أو اليوم غير متوافق مع النمط",
    "professor_availability": "المحاضر غير متاح",
    "professor_overlap": "تعارض في مواعيد المحاضر",
    "student_overlap": "تعارض في مواعيد طالب مشترك",
    "room_overlap": "المكان محجوز في هذا الوقت",
    "room_availability": "المكان غير متاح",
    "room_closure": "المكان مغلق في هذا الوقت",
    "room_group": "المكان غير مناسب لهذا النشاط",
    "room_type": "نوع المكان غير مناسب لهذا النشاط",
    "capacity": "السعة غير كافية",
    "locked": "النشاط مثبت",
}
SEARCH_MESSAGES = {
    "UNKNOWN": "انتهت مهلة البحث قبل العثور على ترتيب.",
    "INFEASIBLE": "لم يُعثر على ترتيب ضمن البدائل المتاحة والأنشطة المثبتة.",
    "INVALID_REQUEST": "الوقت أو اليوم غير متوافق مع النمط.",
    "MODEL_INVALID": "تعذر التحقق من الترتيب المقترح.",
}


def load_edit(db, result_id, revision=None):
    row = find_result(db, result_id)
    check_current(db, row, revision)
    return row, reservations(db, row["term"], row["mode"])


def materialize(row, bookings, schedule=None, *, include_domains=False):
    from .generation import rebuild

    snapshot = loads(row["snapshot"])
    schedule = loads(row["schedule"]) if schedule is None else schedule
    plan, placements = rebuild(snapshot["setup"], snapshot["students"], row["term"], row["mode"],
                               schedule, bookings, include_domains=include_domains)
    return snapshot, schedule, plan, placements


def editor_for(snapshot_plan, pins):
    editor = PatternEditor(snapshot_plan[2], snapshot_plan[3])
    if pins:
        editor.set_series_locked(pins, True, 0, 0)
    return editor


def intent_from(payload):
    raw = payload.get("target")
    target = Slot(raw["day"], raw["minute"], tuple(raw["rooms"])) if raw else None
    return Intent(payload["kind"], payload["selected"], other=payload.get("other"),
                  target=target, mode=payload["mode"])


def describe(violations, record):
    snapshot, schedule, _, _ = record
    setup = snapshot["setup"]
    resources = {item["id"]: item["name"] for item in setup["rooms"] + setup["professors"]}
    courses = {course["id"]: course["name"] for course in setup["courses"]}
    events = {
        row["id"]: f'{courses[item["course_id"]]} · {row["date"]}'
        for item in schedule["patterns"] for row in item["occurrences"]
    }
    messages = []
    for violation in violations:
        text = MESSAGES.get(violation.code, "تعذر التحقق من صلاحية الموعد")
        resource = resources.get(violation.resource)
        if resource and violation.code != "student_overlap":
            text += " · " + resource
        affected = [events[key] if key in events else "جدول آخر محفوظ" for key in violation.occurrences]
        if affected:
            text += " · " + " / ".join(affected)
        messages.append(text)
    return list(dict.fromkeys(messages))


def partners(row, bookings, selected, mode):
    record = materialize(row, bookings)
    pins = loads(row["pins"])
    editor = editor_for(record, pins)
    _, data = editor.inspect_patterns(selected, mode, limit=40)
    results = []
    for target in data["targets"]:
        key = target["occurrence"]
        status = target["status"]
        if key in pins or selected in pins:
            status = "pinned"
        elif status == "valid":
            status = "eligible"
        results.append({"id": key, "status": status, "reasons": describe(target["reasons"], record)})
    return {"revision": row["revision"], "partners": results}


def preview(row, bookings, payload, broader):
    record = materialize(row, bookings, include_domains=broader)
    editor = editor_for(record, loads(row["pins"]))
    revision = editor.state().revision
    intent = intent_from(payload)
    requested = {intent.selected, intent.other}
    status = "VALID"
    if broader:
        result = editor.propose(intent, revision, 0, seconds=5.0)
        status, preview = result.status, result.preview
    else:
        preview = editor.preview_intent(intent, revision, 0)
        if preview.violations:
            status = "BLOCKED"
    valid = preview is not None and preview.valid
    response = {"revision": row["revision"], "valid": valid, "status": status, "reasons": [], "changes": [],
                "affected_dates": 0}
    if not valid:
        response["reasons"] = describe(preview.violations, record) if preview else [
            (result.detail if broader and result.detail else None)
            or SEARCH_MESSAGES.get(status, "تعذر حساب ترتيب لهذا الموعد.")
        ]
        return response, None
    changed = set(preview.changed)
    placements = dict(preview.placements)
    for series in editor.plan.series:
        count = sum(member.occurrence in changed for member in series.members)
        if count:
            response["changes"].append({
                "id": series.id, "before": asdict(series_slot(series, record[3])),
                "after": asdict(series_slot(series, placements)),
                "affected_dates": count, "requested": series.id in requested,
            })
            response["affected_dates"] += count
    return response, {"intent": payload, "request": asdict(preview.request)} if changed else None


def apply(db, row, bookings, proposal_id):
    from .generation import project_result

    proposal = db.execute(
        "SELECT body FROM proposals WHERE id = ? AND result_id = ? AND revision = ?",
        (proposal_id, row["id"], row["revision"]),
    ).fetchone()
    if proposal is None:
        raise AppError("This preview expired. Calculate the edit again.", 409)
    record = materialize(row, bookings)
    editor = editor_for(record, loads(row["pins"]))
    data = loads(proposal["body"])
    request = Request(**{**data["request"], "moves": tuple(Move(**move) for move in data["request"]["moves"])})
    new = editor.apply_proposal(Proposal("FEASIBLE", editor.state().revision, 0,
                                       intent_from(data["intent"]), request=request))
    schedule = project_result(record[1], editor.plan, dict(new.placements))
    materialize(row, bookings, schedule)
    undo = loads(row["undo"]) + [record[1]]
    return save_edit(db, row, schedule, undo, [])


def history(db, row, bookings, direction):
    before, after = loads(row["undo"]), loads(row["redo"])
    source, destination = (before, after) if direction == "undo" else (after, before)
    if not source:
        raise AppError("There is no change to " + direction + ".", 409)
    current = loads(row["schedule"])
    target = source.pop()
    current_slots = {pattern["id"]: pattern["slot"] for pattern in current["patterns"]}
    locked = set(loads(row["pins"]))
    if any(p["id"] in locked and p["slot"] != current_slots.get(p["id"]) for p in target["patterns"]):
        raise AppError("A pinned class would move. Unpin it before using this history step.", 409)
    materialize(row, bookings, target)
    destination.append(current)
    return save_edit(db, row, target, before, after)


def save_edit(db, row, result, undo, redo):
    db.execute("UPDATE results SET schedule = ?, undo = ?, redo = ?, revision = revision + 1 WHERE id = ?",
               (dumps(result), dumps(undo), dumps(redo), row["id"]))
    advance_timeline(db, excluding=row["id"])
    db.execute("DELETE FROM proposals WHERE result_id = ?", (row["id"],))
    return public_result(find_result(db, row["id"]), workspace(db)["revision"])


def pin(db, row, selected, pinned):
    saved = loads(row["schedule"])
    if not any(item["id"] == selected for item in saved["patterns"]):
        raise AppError("Choose a class in the current timetable.", 404)
    pins = set(loads(row["pins"]))
    original = pins.copy()
    if pinned:
        pins.add(selected)
    else:
        pins.discard(selected)
    if pins != original:
        db.execute("UPDATE results SET pins = ?, revision = revision + 1 WHERE id = ?",
                   (dumps(sorted(pins)), row["id"]))
        db.execute("DELETE FROM proposals WHERE result_id = ?", (row["id"],))
    return public_result(find_result(db, row["id"]), workspace(db)["revision"])


def edit_error(error):
    if isinstance(error, RejectedEdit):
        return AppError("The changed schedule failed validation. Recalculate the edit.", 409)
    return AppError(str(error), 400)
