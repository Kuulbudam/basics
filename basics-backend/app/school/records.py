"""The lighter school-office modules, all stored in `school_records` and
described here once. The frontend builds each module's list and form from
these definitions, so adding a field is a change to this file only.

Field types: text, longtext, number, money, date, time, select, student,
staff, class. A field's `col` stores it in a real column (title, student_id,
user_id, class_id, day, amount_kobo) so it can be filtered; everything else
lives in data_json.
"""

from __future__ import annotations

from datetime import date

from app.core.context import Ctx
from app.core.db import Conn, Database, dumps, iso, loads, new_id
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.services.auth import audit
from app.services.notifications import notify_many
from app.school import permissions as P
from app.school.core import kobo, naira, org_of, text


def F(key, label, type="text", col=None, required=False, options=None, list=True):
    return {"key": key, "label": label, "type": type, "col": col, "required": required,
            "options": options or [], "list": list}


WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

MODULES: dict[str, dict] = {
    "admissions": {
        "perm": "admissions", "label": "Admissions", "group": "People", "noun": "application",
        "statuses": ["Applied", "Exam booked", "Offered", "Accepted", "Enrolled", "Declined"],
        "fields": [F("name", "Applicant name", col="title", required=True), F("dob", "Date of birth", "date", list=False),
                   F("gender", "Gender", "select", options=["Female", "Male"]), F("class_applied", "Class applied for"),
                   F("guardian_name", "Parent or guardian"), F("guardian_phone", "Phone"),
                   F("guardian_email", "Email", list=False), F("previous_school", "Previous school", list=False),
                   F("exam_date", "Entrance exam date", "date", col="day"), F("exam_score", "Exam score", "number"),
                   F("notes", "Notes", "longtext", list=False)],
    },
    "leave": {
        "perm": "hr", "label": "Leave requests", "group": "People", "noun": "leave request", "own": True,
        "statuses": ["Pending", "Approved", "Rejected"], "approve": ["Approved", "Rejected"],
        "fields": [F("staff", "Staff member", "staff", col="user_id", required=True),
                   F("kind", "Type", "select", required=True, options=["Annual", "Sick", "Maternity", "Paternity", "Compassionate", "Study", "Other"]),
                   F("start", "From", "date", col="day", required=True), F("end", "To", "date", required=True),
                   F("reason", "Reason", "longtext", list=False)],
    },
    "inventory": {
        "perm": "inventory", "label": "Store and inventory", "group": "Campus", "noun": "item",
        "statuses": ["In stock", "Low", "Out of stock"], "auto_status": True,
        "fields": [F("name", "Item", col="title", required=True),
                   F("category", "Category", "select", options=["Uniforms", "Books", "Stationery", "Food", "Cleaning", "Lab", "ICT", "Furniture", "Other"]),
                   F("unit", "Unit"), F("quantity", "Quantity", "number", required=True),
                   F("reorder_level", "Reorder at", "number"), F("unit_price", "Unit price (₦)", "money", col="amount_kobo"),
                   F("location", "Location", list=False)],
    },
    "library": {
        "perm": "library", "label": "Library books", "group": "Campus", "noun": "book",
        "statuses": ["Available", "All on loan"], "auto_status": True,
        "fields": [F("title", "Title", col="title", required=True), F("author", "Author"), F("isbn", "ISBN", list=False),
                   F("category", "Subject"), F("copies", "Copies", "number", required=True),
                   F("available", "Available", "number"), F("shelf", "Shelf", list=False)],
    },
    "loans": {
        "perm": "library", "label": "Library loans", "group": "Campus", "noun": "loan",
        "statuses": ["On loan", "Returned"],
        "fields": [F("book", "Book", "record:library", col="title", required=True), F("student", "Borrower", "student", col="student_id", required=True),
                   F("due", "Due back", "date", col="day", required=True), F("returned_on", "Returned on", "date")],
    },
    "counselling": {
        "perm": "counselling", "label": "Counselling", "group": "Welfare", "noun": "case", "sensitive": True,
        "statuses": ["Open", "Closed"],
        "fields": [F("student", "Student", "student", col="student_id", required=True), F("title", "Concern", col="title", required=True),
                   F("notes", "Private notes", "longtext", list=False), F("referral", "Referred to", list=False),
                   F("follow_up", "Follow up on", "date", col="day")],
    },
    "health": {
        "perm": "health", "label": "Health records", "group": "Welfare", "noun": "health record", "sensitive": True,
        "statuses": ["Active", "Resolved"],
        "fields": [F("student", "Student", "student", col="student_id", required=True),
                   F("kind", "Type", "select", required=True, options=["Allergy", "Medication", "Chronic condition", "Sick bay visit", "Immunisation"]),
                   F("title", "Details", col="title", required=True), F("date", "Date", "date", col="day"),
                   F("notes", "Notes", "longtext", list=False), F("parent_informed", "Parent informed", "select", options=["Yes", "No"])],
    },
    "sen": {
        "perm": "sen", "label": "Special needs", "group": "Welfare", "noun": "learning plan", "sensitive": True,
        "statuses": ["Active", "Review due", "Closed"],
        "fields": [F("student", "Student", "student", col="student_id", required=True), F("need", "Need", col="title", required=True),
                   F("plan", "Support plan", "longtext", list=False), F("accommodations", "Accommodations (exams, seating)", "longtext", list=False),
                   F("review", "Review date", "date", col="day")],
    },
    "behaviour": {
        "perm": "discipline", "label": "Behaviour", "group": "Welfare", "noun": "behaviour record",
        "statuses": ["Open", "Resolved"],
        "fields": [F("student", "Student", "student", col="student_id", required=True),
                   F("kind", "Type", "select", required=True, options=["Commendation", "Minor incident", "Major incident", "Suspension"]),
                   F("title", "What happened", col="title", required=True), F("date", "Date", "date", col="day"),
                   F("action", "Action taken", "longtext", list=False), F("parent_notified", "Parent notified", "select", options=["Yes", "No"])],
    },
    "boarding": {
        "perm": "boarding", "label": "Hostel allocation", "group": "Campus", "noun": "allocation",
        "statuses": ["Active", "Ended"],
        "fields": [F("student", "Student", "student", col="student_id", required=True), F("hostel", "Hostel", col="title", required=True),
                   F("room", "Room"), F("bed", "Bed"), F("house_parent", "House parent", list=False)],
    },
    "exeat": {
        "perm": "boarding", "label": "Exeat requests", "group": "Campus", "noun": "exeat request",
        "statuses": ["Pending", "Approved", "Rejected", "Returned"], "approve": ["Approved", "Rejected"],
        "fields": [F("student", "Student", "student", col="student_id", required=True), F("reason", "Reason", col="title", required=True),
                   F("leave", "Leaving on", "date", col="day", required=True), F("return", "Returning on", "date", required=True),
                   F("collected_by", "Collected by")],
    },
    "transport": {
        "perm": "transport", "label": "Bus routes", "group": "Campus", "noun": "route",
        "statuses": ["Active", "Inactive"],
        "fields": [F("route", "Route", col="title", required=True), F("driver", "Driver"), F("driver_phone", "Driver phone"),
                   F("vehicle", "Vehicle"), F("stops", "Stops", "longtext", list=False), F("fee", "Fee per term (₦)", "money", col="amount_kobo")],
    },
    "riders": {
        "perm": "transport", "label": "Bus riders", "group": "Campus", "noun": "rider",
        "statuses": ["Active", "Ended"],
        "fields": [F("student", "Student", "student", col="student_id", required=True), F("route", "Route", "record:transport", col="title", required=True),
                   F("stop", "Stop")],
    },
    "gate": {
        "perm": "security", "label": "Visitor log", "group": "Campus", "noun": "visitor",
        "statuses": ["In", "Out"],
        "fields": [F("visitor", "Visitor", col="title", required=True), F("phone", "Phone"), F("purpose", "Purpose"),
                   F("host", "Visiting"), F("date", "Date", "date", col="day"), F("time_in", "In", "time"), F("time_out", "Out", "time")],
    },
    "pickup": {
        "perm": "security", "label": "Pick-up persons", "group": "Campus", "noun": "pick-up person",
        "statuses": ["Approved", "Revoked"],
        "fields": [F("student", "Student", "student", col="student_id", required=True), F("person", "Name", col="title", required=True),
                   F("relation", "Relation"), F("phone", "Phone"), F("id_number", "ID number", list=False)],
    },
    "maintenance": {
        "perm": "facilities", "label": "Maintenance", "group": "Campus", "noun": "maintenance request", "own": True,
        "statuses": ["Open", "In progress", "Done"],
        "fields": [F("title", "Problem", col="title", required=True), F("location", "Where"),
                   F("priority", "Priority", "select", options=["Low", "Medium", "High", "Urgent"]),
                   F("details", "Details", "longtext", list=False)],
    },
    "timetable": {
        "perm": "timetable", "label": "Timetable", "group": "Academics", "noun": "lesson slot",
        "statuses": ["Active"],
        "fields": [F("class", "Class", "class", col="class_id", required=True), F("weekday", "Day", "select", required=True, options=WEEKDAYS),
                   F("period", "Period", "number", required=True), F("start", "Starts", "time"), F("end", "Ends", "time"),
                   F("subject", "Subject", col="title", required=True), F("teacher", "Teacher", "staff", col="user_id"),
                   F("room", "Room")],
    },
}


def meta(db: Database, ctx: Ctx) -> list[dict]:
    with db.reader() as c:
        lv = P.levels(c, ctx)
    out = []
    for key, m in MODULES.items():
        level = lv.get(m["perm"], 0)
        if not level and not (m.get("own") and ctx.role in ("staff", "instructor", "admin")):
            continue
        out.append({"key": key, "label": m["label"], "group": m["group"], "noun": m["noun"], "statuses": m["statuses"],
                    "approve": m.get("approve", []), "fields": m["fields"], "sensitive": m.get("sensitive", False),
                    "level": P.LEVEL_NAMES[level], "own": bool(m.get("own")), "auto_status": bool(m.get("auto_status"))})
    return out


def _module(key: str) -> dict:
    if key not in MODULES:
        raise not_found("Unknown module.")
    return MODULES[key]


def _clean(c: Conn, ctx: Ctx, m: dict, data: dict, current: dict | None) -> tuple[dict, dict]:
    """Validate the posted fields; return (columns, data_json)."""
    cols = {"title": "", "student_id": None, "user_id": None, "class_id": None, "day": "", "amount_kobo": 0}
    extra: dict = {}
    old = loads((current or {}).get("data_json"), {}) if current else {}
    for f in m["fields"]:
        key, kind = f["key"], f["type"]
        raw = data.get(key, old.get(key, "")) if current else data.get(key, "")
        value = raw
        if kind in ("text", "select") or kind.startswith("record:"):
            value = text(raw, 160)
            if kind == "select" and value and value not in f["options"]:
                raise bad_request(f"{f['label']}: choose one of the options.")
        elif kind == "longtext":
            value = str(raw or "").strip()[:4000]
        elif kind == "number":
            if raw in ("", None):
                value = ""
            else:
                try:
                    value = float(raw)
                except (TypeError, ValueError) as exc:
                    raise bad_request(f"{f['label']} must be a number.") from exc
                value = int(value) if value.is_integer() else round(value, 2)
        elif kind == "money":
            value = naira(kobo(raw)) if raw not in ("", None) else ""
        elif kind == "date":
            value = text(raw, 10)
            if value:
                try:
                    date.fromisoformat(value)
                except ValueError as exc:
                    raise bad_request(f"{f['label']} must be a date.") from exc
        elif kind == "time":
            value = text(raw, 5)
        elif kind == "student":
            value = text(raw, 40) or None
            if value:
                if not c.one("SELECT id FROM users WHERE id = ? AND organization_id = ? AND role = 'student'", (value, ctx.org_id)):
                    raise bad_request("That student is not in this school.")
                P.check_student(c, ctx, m["perm"], value, P.EDIT) if not m.get("own") else None
        elif kind == "staff":
            value = text(raw, 40) or None
            if value and not c.one("SELECT id FROM users WHERE id = ? AND organization_id = ? AND role IN ('staff', 'instructor', 'admin')",
                                   (value, ctx.org_id)):
                raise bad_request("That staff member is not in this school.")
        elif kind == "class":
            value = text(raw, 40) or None
            if value and not c.one("SELECT id FROM school_classes WHERE id = ? AND organization_id = ?", (value, ctx.org_id)):
                raise bad_request("That class does not exist.")
        if f["required"] and value in ("", None):
            raise bad_request(f"Add {f['label'].lower()}.")
        if f["col"] == "amount_kobo":
            cols["amount_kobo"] = kobo(value) if value not in ("", None) else 0
        elif f["col"]:
            cols[f["col"]] = value if value is not None else (None if f["col"].endswith("_id") else "")
        extra[key] = value
    return cols, extra


def _auto_status(key: str, extra: dict, status: str) -> str:
    if key == "inventory":
        qty = float(extra.get("quantity") or 0)
        low = float(extra.get("reorder_level") or 0)
        return "Out of stock" if qty <= 0 else "Low" if low and qty <= low else "In stock"
    if key == "library":
        return "All on loan" if float(extra.get("available") or 0) <= 0 else "Available"
    return status


def _out(c: Conn, m: dict, row: dict, names: dict) -> dict:
    data = loads(row["data_json"], {})
    out = {"id": row["id"], "status": row["status"], "created_at": row["created_at"], "updated_at": row["updated_at"],
           "created_by": names.get(row["created_by"], ""), "created_by_id": row["created_by"], "data": data, "labels": {}}
    for f in m["fields"]:
        v = data.get(f["key"])
        if f["type"] in ("student", "staff") and v:
            out["labels"][f["key"]] = names.get(v, "")
        elif f["type"] == "class" and v:
            out["labels"][f["key"]] = names.get("class:" + v, "")
    return out


def _names(c: Conn, org_id: str) -> dict:
    names = {r["id"]: r["name"] for r in c.query("SELECT id, name FROM users WHERE organization_id = ?", (org_id,))}
    names.update({"class:" + r["id"]: r["name"] for r in c.query("SELECT id, name FROM school_classes WHERE organization_id = ?", (org_id,))})
    return names


def list_records(db: Database, ctx: Ctx, key: str, *, status: str = "", student_id: str = "", q: str = "") -> dict:
    org_id = org_of(ctx)
    m = _module(key)
    with db.reader() as c:
        level = P.levels(c, ctx).get(m["perm"], 0)
        if not level and not m.get("own"):
            raise forbidden(f"Your role cannot see {m['label'].lower()}.")
        sql, params = "SELECT * FROM school_records WHERE organization_id = ? AND module = ?", [org_id, key]
        if not level:          # own requests only
            sql += " AND (created_by = ? OR user_id = ?)"
            params += [ctx.user_id, ctx.user_id]
        if status:
            sql += " AND status = ?"
            params.append(status)
        if student_id:
            sql += " AND student_id = ?"
            params.append(student_id)
        if q:
            sql += " AND (title LIKE ? OR data_json LIKE ?)"
            params += [f"%{q[:60]}%"] * 2
        rows = c.query(sql + " ORDER BY updated_at DESC LIMIT 1000", tuple(params))
        allowed = P.students_in_scope(c, ctx, m["perm"]) if level else None
        names = _names(c, org_id)
    items = [_out(c, m, r, names) for r in rows if allowed is None or not r["student_id"] or r["student_id"] in allowed]
    return {"module": key, "level": P.LEVEL_NAMES[level], "items": items}


def _load(c: Conn, ctx: Ctx, key: str, record_id: str) -> dict:
    row = c.one("SELECT * FROM school_records WHERE id = ? AND organization_id = ? AND module = ?", (record_id, ctx.org_id, key))
    if not row:
        raise not_found("That record was not found.")
    return row


def _may_edit(c: Conn, ctx: Ctx, m: dict, row: dict | None) -> None:
    if P.has(c, ctx, m["perm"], P.EDIT):
        if row and row["student_id"]:
            P.check_student(c, ctx, m["perm"], row["student_id"], P.EDIT)
        return
    if m.get("own") and (row is None or row["created_by"] == ctx.user_id):
        return
    raise forbidden(f"Your role cannot change {m['label'].lower()}.")


def _check_timetable(c: Conn, ctx: Ctx, cols: dict, extra: dict, record_id: str | None) -> None:
    for row in c.query("SELECT id, class_id, user_id, data_json FROM school_records WHERE organization_id = ? AND module = 'timetable'",
                       (ctx.org_id,)):
        if row["id"] == record_id:
            continue
        d = loads(row["data_json"], {})
        if d.get("weekday") != extra.get("weekday") or str(d.get("period")) != str(extra.get("period")):
            continue
        if row["class_id"] == cols["class_id"]:
            raise conflict("That class already has a lesson in this period.")
        if cols["user_id"] and row["user_id"] == cols["user_id"]:
            raise conflict("That teacher is already teaching another class in this period.")


def save_record(db: Database, ctx: Ctx, key: str, record_id: str | None, data: dict) -> dict:
    org_id = org_of(ctx)
    m = _module(key)
    with db.tx() as c:
        row = _load(c, ctx, key, record_id) if record_id else None
        _may_edit(c, ctx, m, row)
        if key == "leave" and not P.has(c, ctx, "hr", P.EDIT):
            data = {**data, "staff": ctx.user_id}           # you can only ask for your own leave
        cols, extra = _clean(c, ctx, m, data, row)
        if key == "timetable":
            _check_timetable(c, ctx, cols, extra, record_id)
        if key == "library" and not record_id and extra.get("available") in ("", None):
            extra["available"] = extra.get("copies") or 0
        status = data.get("status") if data.get("status") in m["statuses"] else (row["status"] if row else m["statuses"][0])
        if not row and status in m.get("approve", []):
            status = m["statuses"][0]
        if m.get("auto_status"):
            status = _auto_status(key, extra, status)
        if key == "loans" and not row:
            _lend(c, ctx, extra.get("book"), -1)
        if row:
            c.execute("UPDATE school_records SET title = ?, status = ?, student_id = ?, user_id = ?, class_id = ?, day = ?, "
                      "amount_kobo = ?, data_json = ?, updated_at = ? WHERE id = ?",
                      (cols["title"], status, cols["student_id"], cols["user_id"], cols["class_id"], cols["day"],
                       cols["amount_kobo"], dumps(extra), iso(), record_id))
        else:
            record_id = new_id()
            c.execute("INSERT INTO school_records (id, organization_id, module, title, status, student_id, user_id, class_id, day, "
                      "amount_kobo, data_json, created_by, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (record_id, org_id, key, cols["title"], status, cols["student_id"], cols["user_id"], cols["class_id"],
                       cols["day"], cols["amount_kobo"], dumps(extra), ctx.user_id, iso(), iso()))
        audit(c, org_id, ctx.user_id, f"{key}_saved", cols["title"] or m["noun"])
    return get_record(db, ctx, key, record_id)


def _lend(c: Conn, ctx: Ctx, book_id: str | None, change: int) -> None:
    if not book_id:
        return
    book = c.one("SELECT * FROM school_records WHERE id = ? AND organization_id = ? AND module = 'library'", (book_id, ctx.org_id))
    if not book:
        raise bad_request("Choose a book from the library list.")
    d = loads(book["data_json"], {})
    available = int(float(d.get("available") or 0)) + change
    if available < 0:
        raise conflict("Every copy of that book is on loan.")
    d["available"] = min(available, int(float(d.get("copies") or available)))
    c.execute("UPDATE school_records SET data_json = ?, status = ?, updated_at = ? WHERE id = ?",
              (dumps(d), _auto_status("library", d, book["status"]), iso(), book_id))


def get_record(db: Database, ctx: Ctx, key: str, record_id: str) -> dict:
    m = _module(key)
    with db.reader() as c:
        row = _load(c, ctx, key, record_id)
        level = P.levels(c, ctx).get(m["perm"], 0)
        if not level and not (m.get("own") and (row["created_by"] == ctx.user_id or row["user_id"] == ctx.user_id)):
            raise forbidden("You cannot see that record.")
        if level and row["student_id"]:
            P.check_student(c, ctx, m["perm"], row["student_id"])
        return _out(c, m, row, _names(c, ctx.org_id))


def set_status(db: Database, ctx: Ctx, key: str, record_id: str, status: str) -> dict:
    org_id = org_of(ctx)
    m = _module(key)
    if status not in m["statuses"]:
        raise bad_request("That status does not exist here.")
    with db.tx() as c:
        row = _load(c, ctx, key, record_id)
        if status in m.get("approve", []):
            P.need(c, ctx, m["perm"], P.APPROVE)
            if row["created_by"] == ctx.user_id and ctx.role != "admin" and key == "leave":
                raise forbidden("Someone else must decide your own leave request.")
        else:
            _may_edit(c, ctx, m, row)
        if key == "loans" and status == "Returned" and row["status"] != "Returned":
            d = loads(row["data_json"], {})
            _lend(c, ctx, d.get("book"), +1)
            d["returned_on"] = iso()[:10]
            c.execute("UPDATE school_records SET data_json = ? WHERE id = ?", (dumps(d), record_id))
        c.execute("UPDATE school_records SET status = ?, decided_by = ?, updated_at = ? WHERE id = ?",
                  (status, ctx.user_id, iso(), record_id))
        who = row["user_id"] or row["created_by"]
        if status in m.get("approve", []) and who and who != ctx.user_id:
            notify_many(c, org_id=org_id, user_ids=[who], title=f"{m['noun'].capitalize()} {status.lower()}",
                        body=row["title"] or m["label"], kind="success" if status == "Approved" else "warning")
        if key == "exeat" and status in ("Approved", "Rejected") and row["student_id"]:
            parents = [r["parent_id"] for r in c.query("SELECT parent_id FROM guardians WHERE student_id = ?", (row["student_id"],))]
            notify_many(c, org_id=org_id, user_ids=parents, title=f"Exeat {status.lower()}", body=row["title"], kind="info")
        audit(c, org_id, ctx.user_id, f"{key}_status", f"{row['title']}: {row['status']} -> {status}")
    return get_record(db, ctx, key, record_id)


def delete_record(db: Database, ctx: Ctx, key: str, record_id: str) -> None:
    org_id = org_of(ctx)
    m = _module(key)
    with db.tx() as c:
        row = _load(c, ctx, key, record_id)
        if not (P.has(c, ctx, m["perm"], P.APPROVE) or (m.get("own") and row["created_by"] == ctx.user_id
                                                         and row["status"] == m["statuses"][0])):
            raise forbidden("Only someone who can approve this module can delete records.")
        if key == "loans" and row["status"] != "Returned":
            _lend(c, ctx, loads(row["data_json"], {}).get("book"), +1)
        c.execute("DELETE FROM school_records WHERE id = ?", (record_id,))
        audit(c, org_id, ctx.user_id, f"{key}_deleted", row["title"])


def move_stock(db: Database, ctx: Ctx, record_id: str, change, note: str = "") -> dict:
    """Stock in (+) or out (-) for a store item, with a running history."""
    org_id = org_of(ctx)
    try:
        change = float(change)
    except (TypeError, ValueError) as exc:
        raise bad_request("Enter how many came in (+) or went out (-).") from exc
    if not change:
        raise bad_request("Enter a number other than zero.")
    with db.tx() as c:
        P.need(c, ctx, "inventory", P.EDIT)
        row = _load(c, ctx, "inventory", record_id)
        d = loads(row["data_json"], {})
        qty = float(d.get("quantity") or 0) + change
        if qty < 0:
            raise conflict("There is not that much in stock.")
        d["quantity"] = int(qty) if qty.is_integer() else round(qty, 2)
        moves = d.get("moves") or []
        moves.insert(0, {"at": iso(), "change": change, "note": text(note, 120), "by": ctx.name})
        d["moves"] = moves[:50]
        c.execute("UPDATE school_records SET data_json = ?, status = ?, updated_at = ? WHERE id = ?",
                  (dumps(d), _auto_status("inventory", d, row["status"]), iso(), record_id))
        audit(c, org_id, ctx.user_id, "stock_moved", f"{row['title']}: {change:+g} {note}")
    return get_record(db, ctx, "inventory", record_id)


def reorder_list(c: Conn, org_id: str) -> list[dict]:
    """Store items at or under their reorder level, with a days-left estimate from recent use."""
    out = []
    for row in c.query("SELECT * FROM school_records WHERE organization_id = ? AND module = 'inventory' AND status IN ('Low', 'Out of stock')",
                       (org_id,)):
        d = loads(row["data_json"], {})
        used = sum(-m["change"] for m in d.get("moves", []) if m["change"] < 0 and m["at"] >= iso_days_ago(30))
        per_day = used / 30 if used else 0
        out.append({"id": row["id"], "name": row["title"], "quantity": d.get("quantity", 0),
                    "reorder_level": d.get("reorder_level", 0),
                    "days_left": round(float(d.get("quantity") or 0) / per_day) if per_day else None})
    return out


def iso_days_ago(days: int) -> str:
    from datetime import datetime, timedelta, timezone
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
