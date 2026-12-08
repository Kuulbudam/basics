"""Lesson notes (school) and personal notes (rogue learners), the exploded
view of each note, and the Basics Thread that runs the engine again on every
concept a learner opens."""

import logging
import os

from app.core.context import Ctx, require_role
from app.core.db import Conn, Database, dumps, iso, loads, new_id
from app.core.errors import AppError, bad_request, forbidden, not_found
from app.engine import EngineError, get_engine
from app.engine.engine import MAP_VERSION, fallback_sections
from app.engine.schemas import slug
from app.services import basics as basics_service
from app.services import jobs
from app.core import ratelimit
from app.services.engine_bridge import (
    hydrate_note, persist_note_map, persist_unit, preload_units, scope_for,
)
from app.services.notifications import notify_many

logger = logging.getLogger("basics.notes")

MIN_BODY = 40
# Concepts built before a lesson shows as "ready". 0: the lesson is ready as soon
# as it is mapped; every concept is then built in the background (main concept
# first) and saved for the whole class, and one a student taps first is built
# on the spot and saved for everyone else.
PREBUILD = max(0, int(os.getenv("BASICS_NOTE_PREBUILD", "0")))
RATE_LIMIT_RETRY = 45          # seconds before a note job tries again after "the AI is busy"
MAX_BODY = 60000
MAX_TITLE = 200


# ---------------------------------------------------------------- access

_SELECT = (
    "SELECT n.*, COALESCE(c.code, lc.code) AS course_code, COALESCE(c.title, lc.title) AS course_title, "
    "c.instructor_id AS course_instructor, "
    "u.name AS owner_name, COALESCE(np.done, 0) AS lesson_done FROM notes n "
    "LEFT JOIN courses c ON c.id = n.course_id "
    "LEFT JOIN learner_courses lc ON lc.id = n.learner_course_id AND lc.owner_id = n.owner_id "
    "JOIN users u ON u.id = n.owner_id "
    "LEFT JOIN note_progress np ON np.note_id = n.id AND np.user_id = ? "
)


def visible_note_rows(
    c: Conn, ctx: Ctx, course_id: str | None = None, note_id: str | None = None
) -> list[dict]:
    """Notes this person may open. The tenant check is part of the SQL."""

    if ctx.org_id is None:          # rogue: only their own notes
        sql, params = _SELECT + "WHERE n.organization_id IS NULL AND n.owner_id = ?", [ctx.user_id, ctx.user_id]
    elif ctx.role == "admin":
        sql, params = _SELECT + "WHERE n.organization_id = ?", [ctx.user_id, ctx.org_id]
    elif ctx.role == "instructor":
        sql = _SELECT + "WHERE n.organization_id = ? AND (n.owner_id = ? OR c.instructor_id = ?)"
        params = [ctx.user_id, ctx.org_id, ctx.user_id, ctx.user_id]
    else:                           # student: published notes of courses they are in, and kept earlier ones
        from app.services.courses import kept_course_ids

        kept = kept_course_ids(c, ctx.user_id)
        sql = (
            _SELECT + "WHERE n.organization_id = ? AND n.status = 'published' AND (n.course_id IN "
            "(SELECT course_id FROM enrollments WHERE user_id = ? AND ended_at IS NULL)"
            + (f" OR n.course_id IN ({','.join('?' * len(kept))})" if kept else "") + ")"
        )
        params = [ctx.user_id, ctx.org_id, ctx.user_id, *kept]

    if course_id:
        sql += " AND n.course_id = ?"
        params.append(course_id)

    if note_id:
        sql += " AND n.id = ?"
        params.append(note_id)

    return c.query(sql + " ORDER BY c.code, n.module, n.position, n.created_at", params)


def get_visible(c: Conn, ctx: Ctx, note_id: str) -> dict:
    rows = visible_note_rows(c, ctx, note_id=note_id)
    if rows:
        return rows[0]
    raise not_found("That note was not found.")


def _can_edit(ctx: Ctx, row: dict) -> bool:
    if ctx.role == "admin":
        return True
    if ctx.role == "instructor":
        return row["owner_id"] == ctx.user_id or row["course_instructor"] == ctx.user_id
    if ctx.role == "rogue":
        return row["owner_id"] == ctx.user_id
    return False


def get_editable(c: Conn, ctx: Ctx, note_id: str) -> dict:
    row = get_visible(c, ctx, note_id)
    if not _can_edit(ctx, row):
        raise forbidden("You cannot change that note.")
    return row


# ---------------------------------------------------------------- shapes

def summary(row: dict) -> dict:
    return {
        "id": row["id"], "title": row["title"], "subject": row["subject"],
        "module": row["module"], "position": row["position"], "kind": row["kind"],
        "status": row["status"], "course_id": row["course_id"],
        "learner_course_id": row.get("learner_course_id"), "created_at": row.get("created_at"),
        "course_code": row.get("course_code") or "", "course_title": row.get("course_title") or "",
        "owner_name": row.get("owner_name") or "", "basics_status": row["basics_status"],
        "basics_error": row.get("basics_error"), "updated_at": row["updated_at"],
        "concept_count": len((loads(row["map_json"], None) or {}).get("nodes", [])),
        "lesson_done": bool(row.get("lesson_done")),
    }


def list_notes(db: Database, ctx: Ctx, course_id: str | None = None) -> list[dict]:
    with db.reader() as c:
        return [summary(r) for r in visible_note_rows(c, ctx, course_id)]


# ---------------------------------------------------------------- create / edit

def _check_course(c: Conn, ctx: Ctx, course_id: str | None) -> None:
    if ctx.role == "rogue":
        return
    if not course_id:
        raise bad_request("Choose the course this lesson belongs to.")
    course = c.one(
        "SELECT id, instructor_id FROM courses WHERE id = ? AND organization_id = ?",
        (course_id, ctx.org_id),
    )
    if course is None:
        raise not_found("Course not found.")
    if ctx.role == "instructor" and course["instructor_id"] != ctx.user_id:
        raise forbidden("You can only add lessons to your own courses.")


def create_note(
    db: Database,
    ctx: Ctx,
    *,
    title: str,
    body: str,
    course_id: str | None = None,
    learner_course_id: str | None = None,
    subject: str = "",
    module: str = "",
    status: str = "draft",
    meta: dict | None = None,
    generate: bool = False,
) -> dict:
    require_role(ctx, "instructor", "admin", "rogue")
    title, body = (title or "").strip(), (body or "").strip()

    if not title:
        raise bad_request("Add a title.")
    if len(title) > MAX_TITLE:
        raise bad_request(f"Keep the title under {MAX_TITLE} characters.")
    if len(body) < MIN_BODY:
        raise bad_request(f"Write a little more (at least {MIN_BODY} characters).")
    if len(body) > MAX_BODY:
        raise bad_request(f"That note is too long ({MAX_BODY:,} characters at most). Split it into two lessons.")
    if ctx.role == "rogue":
        _check_rogue_quota(db, ctx)
    if status not in ("draft", "published"):
        raise bad_request("Status must be draft or published.")

    note_id = new_id()

    with db.tx() as c:
        _check_course(c, ctx, course_id)
        own_course = None
        if ctx.role == "rogue" and learner_course_id:
            from app.services import learner

            own_course = learner.check_note_course(c, ctx, learner_course_id)
        position = c.scalar(
            "SELECT COALESCE(MAX(position), 0) + 1 FROM notes WHERE course_id = ?", (course_id,)
        ) if course_id else 0
        c.execute(
            "INSERT INTO notes (id, organization_id, owner_id, course_id, learner_course_id, kind, title, subject, "
            "module, position, body, status, meta_json, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (note_id, ctx.org_id, ctx.user_id, None if ctx.role == "rogue" else course_id, own_course,
             "personal" if ctx.role == "rogue" else "lesson", title, (subject or "").strip(),
             (module or "").strip(), position, body,
             "published" if ctx.role == "rogue" else status, dumps(meta or {}), iso(), iso()),
        )

    if generate:
        generate_basics(db, ctx, note_id)

    return get_note(db, ctx, note_id)


MAX_ROGUE_NOTES = 500


def _check_rogue_quota(db: Database, ctx: Ctx) -> None:
    count = db.scalar("SELECT COUNT(*) FROM notes WHERE owner_id = ? AND organization_id IS NULL", (ctx.user_id,)) or 0
    if count >= MAX_ROGUE_NOTES:
        raise bad_request(f"You have reached the limit of {MAX_ROGUE_NOTES} notes. Delete some old ones first.")


def update_note(
    db: Database,
    ctx: Ctx,
    note_id: str,
    *,
    title: str | None = None,
    body: str | None = None,
    subject: str | None = None,
    module: str | None = None,
    status: str | None = None,
    meta: dict | None = None,
    learner_course_id: str | None = None,
) -> dict:
    notify_students = False

    with db.tx() as c:
        row = get_editable(c, ctx, note_id)
        fields, params = [], []

        def setf(name, value):
            fields.append(f"{name} = ?")
            params.append(value)

        if title is not None:
            if not title.strip():
                raise bad_request("Add a title.")
            if len(title.strip()) > MAX_TITLE:
                raise bad_request(f"Keep the title under {MAX_TITLE} characters.")
            setf("title", title.strip())
        if subject is not None:
            setf("subject", subject.strip())
        if module is not None:
            setf("module", module.strip())
        if meta is not None:
            setf("meta_json", dumps({**loads(row["meta_json"], {}), **meta}))
        if learner_course_id is not None and ctx.role == "rogue":
            # "" files the note as unsorted; an id moves it into that course
            from app.services import learner

            setf("learner_course_id", learner.check_note_course(c, ctx, learner_course_id or None))
        if status is not None and ctx.role != "rogue":
            if status not in ("draft", "published"):
                raise bad_request("Status must be draft or published.")
            setf("status", status)
            notify_students = status == "published" and row["status"] != "published"

        if body is not None and body.strip() != row["body"]:
            if len(body.strip()) < MIN_BODY:
                raise bad_request(f"Write a little more (at least {MIN_BODY} characters).")
            if len(body.strip()) > MAX_BODY:
                raise bad_request(f"That note is too long ({MAX_BODY:,} characters at most).")
            if row["basics_status"] == "processing":
                raise AppError(409, "The Basics are being built from this note. Wait until they finish, then edit.")
            setf("body", body.strip())
            # The text changed, so the old exploded view and units no longer match it.
            setf("map_json", None)
            setf("engine_note_id", None)
            setf("basics_status", "none")
            setf("basics_error", None)
            c.execute("DELETE FROM basics_units WHERE note_id = ?", (note_id,))

        if fields:
            setf("updated_at", iso())
            c.execute(f"UPDATE notes SET {', '.join(fields)} WHERE id = ?", [*params, note_id])

        if notify_students and row["course_id"]:
            ids = [r["user_id"] for r in c.query(
                "SELECT user_id FROM enrollments WHERE course_id = ? AND ended_at IS NULL", (row["course_id"],))]
            notify_many(
                c, org_id=ctx.org_id, user_ids=ids, kind="lesson",
                title=f"New lesson note: {title or row['title']}",
                body="Key concepts are highlighted for your Basics.",
            )

    return get_note(db, ctx, note_id)


def delete_note(db: Database, ctx: Ctx, note_id: str) -> None:
    with db.tx() as c:
        get_editable(c, ctx, note_id)
        c.execute("DELETE FROM notes WHERE id = ?", (note_id,))


# ---------------------------------------------------------------- Basics generation

def _map(row: dict) -> tuple[str, dict, dict]:
    """Ask the engine for the exploded view. Slow (AI): call with no transaction open."""
    engine = get_engine()
    scope = scope_for(row["organization_id"], row["owner_id"])
    try:
        engine_note_id, topic_map = engine.map_note(
            note_text=row["body"],
            subject=row["subject"] or row.get("course_title") or "General",
            title=row["title"],
            scope=scope,
        )
    except EngineError as exc:
        raise basics_service.engine_error(exc) from exc
    map_dict = topic_map.model_dump()
    map_dict["version"] = MAP_VERSION
    return engine_note_id, map_dict, engine.get_note(engine_note_id)


def map_is_partial(map_dict: dict | None, body: str) -> bool:
    """True for a note mapped by an older engine: a long note was only read at
    its start, and no note had AI-written modules. Rebuilding reads it again."""
    if not map_dict:
        return False
    return map_dict.get("version", 1) < MAP_VERSION


def map_sections(map_dict: dict | None, body: str) -> list[dict]:
    """The note's modules; notes mapped before modules existed get them cut by rule."""
    if not map_dict:
        return []
    if map_dict.get("sections"):
        return map_dict["sections"]
    anchor = map_dict.get("anchor")
    names = [n["name"] for n in map_dict.get("nodes", []) if n.get("id") != anchor]
    return [s.model_dump() for s in fallback_sections(body or "", names)]


def ensure_mapped(db: Database, row: dict, upgrade: bool = False) -> dict:
    """The note's exploded view, mapping it with the AI first if needed.
    With upgrade, a long note mapped the old way (start only) is read again."""
    with db.reader() as c:
        fresh = c.one("SELECT * FROM notes WHERE id = ?", (row["id"],))
        if fresh is None:
            raise not_found("That note was not found.")
        if fresh["engine_note_id"] and fresh["map_json"] and hydrate_note(c, fresh["engine_note_id"]):
            current = loads(fresh["map_json"], {})
            if not (upgrade and map_is_partial(current, fresh["body"])):
                return current

    merged = {**row, **fresh}
    body_at_start = fresh["body"]
    engine_note_id, map_dict, record = _map(merged)

    with db.tx() as c:
        current = c.one("SELECT body FROM notes WHERE id = ?", (row["id"],))
        if current is None or current["body"] != body_at_start:
            raise AppError(409, "The note changed while it was being read. Try again.")
        persist_note_map(c, engine_note_id, merged["organization_id"], merged["owner_id"], record)
        c.execute(
            "UPDATE notes SET engine_note_id = ?, map_json = ?, updated_at = ? WHERE id = ?",
            (engine_note_id, dumps(map_dict), iso(), row["id"]),
        )
    return map_dict


def generate_basics(db: Database, ctx: Ctx, note_id: str) -> dict:
    """Start building the exploded view and every concept's Basics in the background."""
    with db.tx() as c:
        get_editable(c, ctx, note_id)

    ratelimit.spend_ai(db, ctx.org_id, ctx.user_id, 1)

    with db.tx() as c:
        c.execute(
            "UPDATE notes SET basics_status = 'processing', basics_error = NULL, updated_at = ? WHERE id = ?",
            (iso(), note_id),
        )

    jobs.enqueue(db, "note_basics", note_id, org_id=ctx.org_id, max_attempts=12)
    return get_note(db, ctx, note_id)


def run_note_job(db: Database, note_id: str) -> None:
    """Background job: map the note and build a Basics unit for every concept."""
    with db.reader() as c:
        row = c.one(
            "SELECT n.*, c.title AS course_title FROM notes n LEFT JOIN courses c ON c.id = n.course_id "
            "WHERE n.id = ?", (note_id,))
    if row is None or row["basics_status"] != "processing":
        return

    try:
        map_dict = ensure_mapped(db, row, upgrade=True)
        engine = get_engine()
        engine_note_id = _engine_id(db, note_id)
        # The main concept first, then the rest in the order of the map. Only the
        # first PREBUILD are built now; the lesson is ready after that and the rest
        # are built in the background (or on the spot when a learner taps one).
        nodes = sorted(map_dict["nodes"], key=lambda n: n["id"] != map_dict.get("anchor"))
        requests = [engine.note_request(note_id=engine_note_id, concept=n["name"]) for n in nodes[:PREBUILD]]

        # Units built before (by any server process) come from the database, not the AI.
        with db.reader() as c:
            preload_units(c, [engine.unit_id_for(r) for r in requests])

        units = engine.build_units(requests) if requests else []
    except EngineError as exc:
        if getattr(exc, "transient", False):
            raise jobs.RetryLater(str(exc), delay=RATE_LIMIT_RETRY) from exc
        raise
    except AppError as exc:
        if exc.status in (429, 502, 503):
            raise jobs.RetryLater(exc.detail, delay=RATE_LIMIT_RETRY) from exc
        raise

    with db.tx() as c:
        owner = row["owner_id"] if row["organization_id"] is None else None
        for unit in units:
            persist_unit(c, unit, org_id=row["organization_id"], owner_id=owner, note_id=note_id)
        c.execute(
            "UPDATE notes SET basics_status = 'ready', basics_error = NULL, updated_at = ? WHERE id = ?",
            (iso(), note_id),
        )
    ratelimit_record(db, row, len(units))

    if len(map_dict["nodes"]) > len(units):
        jobs.enqueue(db, "note_warm", note_id, org_id=row["organization_id"], max_attempts=30)


def run_warm_job(db: Database, note_id: str) -> None:
    """Background job: build the concepts not built yet, one at a time, so a
    learner who taps them later gets them at once. Stops quietly when the note
    changes or is deleted; a rate limit pauses it and it resumes later."""
    with db.reader() as c:
        row = c.one("SELECT * FROM notes WHERE id = ?", (note_id,))
    if row is None or row["basics_status"] != "ready" or not row["map_json"] or not row["engine_note_id"]:
        return

    map_dict = loads(row["map_json"], {})
    engine = get_engine()
    with db.reader() as c:
        if not hydrate_note(c, row["engine_note_id"]):
            return
        built = {slug(u["concept"]) for u in c.query("SELECT concept FROM basics_units WHERE note_id = ?", (note_id,))}

    owner = row["owner_id"] if row["organization_id"] is None else None
    made = 0
    anchor = map_dict.get("anchor")
    for node in sorted(map_dict.get("nodes", []), key=lambda n: n.get("id") != anchor):
        if slug(node["name"]) in built:
            continue
        try:
            request = engine.note_request(note_id=row["engine_note_id"], concept=node["name"])
            with db.reader() as c:
                preload_units(c, [engine.unit_id_for(request)])
            unit = engine.build_unit(request)
        except EngineError as exc:
            if getattr(exc, "transient", False):
                ratelimit_record(db, row, made)
                raise jobs.RetryLater(str(exc), delay=RATE_LIMIT_RETRY) from exc
            logger.warning("could not prebuild %r for note %s: %s", node["name"], note_id, exc)
            continue
        with db.tx() as c:
            current = c.one("SELECT engine_note_id FROM notes WHERE id = ?", (note_id,))
            if current is None or current["engine_note_id"] != row["engine_note_id"]:
                return          # the note was edited or deleted meanwhile
            persist_unit(c, unit, org_id=row["organization_id"], owner_id=owner, note_id=note_id)
        made += 1
    ratelimit_record(db, row, made)


def fail_warm_job(db: Database, note_id: str, message: str) -> None:
    """Prebuilding is only a speed-up: concepts are still built when tapped."""
    logger.info("prebuilding for note %s stopped: %s", note_id, message)


def ratelimit_record(db: Database, row: dict, units: int) -> None:
    try:
        ratelimit.record_ai(db, row["organization_id"], row["owner_id"], units)
    except Exception:  # accounting must never break the work itself
        logger.exception("could not record AI usage")


def fail_note_job(db: Database, note_id: str, message: str) -> None:
    db.execute(
        "UPDATE notes SET basics_status = 'failed', basics_error = ?, updated_at = ? WHERE id = ?",
        (_public_error(message), iso(), note_id),
    )


def _public_error(message: str) -> str:
    """What the screen shows when generation fails: no internal details."""
    text = str(message or "")
    if "AI server" in text or "reach" in text or "HTTP" in text:
        return "The AI service could not be reached. Use Rebuild to try again."
    return text[:300] or "Something went wrong. Use Rebuild to try again."


def _engine_id(db: Database, note_id: str) -> str:
    return db.scalar("SELECT engine_note_id FROM notes WHERE id = ?", (note_id,))


# ---------------------------------------------------------------- the Basics Thread

def open_thread(
    db: Database, ctx: Ctx, note_id: str, concept: str, trail: list[str] | None = None
) -> dict:
    """A learner clicked a concept: run the engine again for it (or reuse a unit
    another learner already caused to be built)."""
    concept = (concept or "").strip()

    if not concept:
        raise bad_request("Choose a concept.")
    if len(concept) > 120:
        raise bad_request("That concept name is too long.")
    trail = [str(t)[:120] for t in (trail or [])][:12]

    with db.reader() as c:
        row = get_visible(c, ctx, note_id)

    if not row["engine_note_id"] or not row["map_json"]:
        ratelimit.spend_ai(db, ctx.org_id, ctx.user_id, 1)
    ensure_mapped(db, row)
    engine = get_engine()
    engine_note_id = _engine_id(db, note_id)

    try:
        request = engine.note_request(note_id=engine_note_id, concept=concept, trail=trail)
    except EngineError as exc:
        raise basics_service.engine_error(exc) from exc

    unit_id = engine.unit_id_for(request)
    with db.reader() as c:
        known = preload_units(c, [unit_id])

    if not known:
        ratelimit.spend_ai(db, ctx.org_id, ctx.user_id, 1)

    try:
        unit = engine.build_unit(request)
    except EngineError as exc:
        raise basics_service.engine_error(exc) from exc

    with db.tx() as c:
        persist_unit(
            c, unit, org_id=row["organization_id"], note_id=note_id,
            owner_id=row["owner_id"] if row["organization_id"] is None else None,
        )
    with db.reader() as c:
        return basics_service.unit_payload(c, ctx, unit.unit_id)


# ---------------------------------------------------------------- detail

def get_note(db: Database, ctx: Ctx, note_id: str) -> dict:
    with db.reader() as c:
        row = get_visible(c, ctx, note_id)
        out = summary(row)
        out["body"] = row["body"]
        out["meta"] = loads(row["meta_json"], {})
        out["map"] = loads(row["map_json"], None)
        out["can_edit"] = _can_edit(ctx, row)
        out["map_partial"] = map_is_partial(out["map"], row["body"])
        if out["map"]:
            out["map"]["sections"] = map_sections(out["map"], row["body"])

        units = c.query("SELECT unit_id, concept FROM basics_units WHERE note_id = ?", (note_id,))
        by_slug = {slug(u["concept"]): u["unit_id"] for u in units}
        prog = basics_service.progress_for(c, ctx.user_id, list(by_slug.values()))
        concepts = []

        for node in (out["map"] or {}).get("nodes", []):
            uid = by_slug.get(slug(node["name"]))
            concepts.append({
                "id": slug(node["name"]), "name": node["name"], "unit_id": uid,
                "summary": node.get("summary", ""), "parent": node.get("parent"),
                "is_anchor": node["id"] == out["map"]["anchor"],
                **(prog.get(uid) if uid else {"phases_done": 0, "mastered": False, "best_score": None, "attempts": 0}),
            })
        out["concepts"] = concepts

        done = c.one("SELECT done FROM note_progress WHERE note_id = ? AND user_id = ?", (note_id, ctx.user_id))
        out["lesson_done"] = bool(done and done["done"])

        out["comments"] = _comments(c, ctx, note_id) if row["kind"] == "lesson" else []

        if row["course_id"]:
            siblings = c.query(
                "SELECT n.id, n.title, n.module, n.status, COALESCE(p.done, 0) AS done FROM notes n "
                "LEFT JOIN note_progress p ON p.note_id = n.id AND p.user_id = ? "
                "WHERE n.course_id = ? AND n.organization_id = ? "
                + ("AND n.status = 'published' " if ctx.role == "student" else "")
                + "ORDER BY n.module, n.position, n.created_at",
                (ctx.user_id, row["course_id"], ctx.org_id),
            )
            out["timeline"] = [
                {"id": s["id"], "title": s["title"], "module": s["module"], "done": bool(s["done"]),
                 "current": s["id"] == note_id, "status": s["status"]}
                for s in siblings
            ]
        else:
            out["timeline"] = []

        return out


# ---------------------------------------------------------------- lesson progress and discussion

def set_lesson_done(db: Database, ctx: Ctx, note_id: str, done: bool) -> bool:
    require_role(ctx, "student", "rogue")
    with db.tx() as c:
        get_visible(c, ctx, note_id)
        c.execute(
            "INSERT INTO note_progress (note_id, user_id, done, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (note_id, user_id) DO UPDATE SET done = excluded.done, updated_at = excluded.updated_at",
            (note_id, ctx.user_id, 1 if done else 0, iso()),
        )
    return done


def _initials(name: str) -> str:
    parts = [p for p in (name or "").split() if p]
    return ("".join(p[0] for p in parts[:2]) or "?").upper()


def _comments(c: Conn, ctx: Ctx, note_id: str) -> list[dict]:
    rows = c.query(
        "SELECT cm.id, cm.body, cm.created_at, u.name, "
        "(SELECT COUNT(*) FROM note_comment_likes l WHERE l.comment_id = cm.id) AS likes, "
        "(SELECT COUNT(*) FROM note_comment_likes l WHERE l.comment_id = cm.id AND l.user_id = ?) AS liked "
        "FROM note_comments cm JOIN users u ON u.id = cm.user_id WHERE cm.note_id = ? "
        "ORDER BY cm.created_at DESC",
        (ctx.user_id, note_id),
    )
    return [
        {"id": r["id"], "author": r["name"], "initials": _initials(r["name"]), "body": r["body"],
         "likes": r["likes"], "liked": bool(r["liked"]), "created_at": r["created_at"]}
        for r in rows
    ]


def add_comment(db: Database, ctx: Ctx, note_id: str, body: str) -> list[dict]:
    body = (body or "").strip()
    if not body:
        raise bad_request("Write a comment first.")
    if len(body) > 2000:
        raise bad_request("That comment is too long.")

    with db.tx() as c:
        row = get_visible(c, ctx, note_id)
        if row["kind"] != "lesson":
            raise forbidden("Comments are only available on course lessons.")
        c.execute(
            "INSERT INTO note_comments (id, note_id, user_id, body, created_at) VALUES (?, ?, ?, ?, ?)",
            (new_id(), note_id, ctx.user_id, body, iso()),
        )
        return _comments(c, ctx, note_id)


def toggle_like(db: Database, ctx: Ctx, note_id: str, comment_id: str) -> list[dict]:
    with db.tx() as c:
        get_visible(c, ctx, note_id)
        if c.one("SELECT id FROM note_comments WHERE id = ? AND note_id = ?", (comment_id, note_id)) is None:
            raise not_found("Comment not found.")
        if c.one("SELECT 1 AS x FROM note_comment_likes WHERE comment_id = ? AND user_id = ?",
                 (comment_id, ctx.user_id)):
            c.execute("DELETE FROM note_comment_likes WHERE comment_id = ? AND user_id = ?",
                      (comment_id, ctx.user_id))
        else:
            c.execute("INSERT INTO note_comment_likes (comment_id, user_id) VALUES (?, ?)",
                      (comment_id, ctx.user_id))
        return _comments(c, ctx, note_id)
