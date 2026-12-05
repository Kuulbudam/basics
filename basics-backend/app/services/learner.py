"""A rogue learner's own space: their courses, and the test scripts they upload.

Rogue learners have no school, so the school tables (courses, tests,
submissions) are not theirs to use. Everything here is owned by one person:
every query filters by owner_id in the same SQL statement as the id, the same
tenancy rule the rest of the app follows.

  * Courses group the learner's notes and scripts ("PHY 101 Mechanics").
  * A script is photos (or a PDF) of a test the learner wrote. Each page is
    transcribed, diagnosed step by step, and every concept behind a wrong step
    (plus the concept each question tests) becomes a unit in a test Basics."""

import logging
from pathlib import Path

from app.core import ratelimit
from app.core.context import Ctx, require_role
from app.core.db import Conn, Database, dumps, iso, loads, new_id
from app.core.errors import AppError, bad_request, not_found
from app.engine import EngineError, get_engine
from app.engine.schemas import slug
from app.schemas.reasoning import StudentAttempt, StudentWorkStep
from app.services import jobs, storage
from app.services.diagnostic import diagnose_question
from app.services.engine_bridge import persist_unit, scope_for
from app.services.notifications import notify
from app.services.scripts import transcribe_bytes
from app.services.transcription_parser import parse_transcription

logger = logging.getLogger("basics.learner")

MAX_COURSES = 60
MAX_CODE = 20
MAX_TITLE = 120
MAX_SCRIPT_TITLE = 160
MAX_PAGES = 20
MAX_GUIDE_PAGES = 10
MAX_SCRIPTS_PER_DAY = 25
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def _rogue(ctx: Ctx) -> None:
    require_role(ctx, "rogue")


# ---------------------------------------------------------------- courses

def _course_out(row: dict) -> dict:
    return {
        "id": row["id"], "code": row["code"], "title": row["title"],
        "note_count": row.get("note_count") or 0, "script_count": row.get("script_count") or 0,
        "created_at": row["created_at"], "updated_at": row["updated_at"],
    }


_COURSE_SELECT = (
    "SELECT lc.*, "
    "(SELECT COUNT(*) FROM notes n WHERE n.learner_course_id = lc.id AND n.owner_id = lc.owner_id) AS note_count, "
    "(SELECT COUNT(*) FROM learner_scripts s WHERE s.learner_course_id = lc.id AND s.owner_id = lc.owner_id) AS script_count "
    "FROM learner_courses lc "
)


def list_courses(db: Database, ctx: Ctx) -> list[dict]:
    _rogue(ctx)
    rows = db.query(_COURSE_SELECT + "WHERE lc.owner_id = ? ORDER BY lc.created_at", (ctx.user_id,))
    return [_course_out(r) for r in rows]


def own_course(c: Conn, ctx: Ctx, course_id: str) -> dict:
    row = c.one("SELECT * FROM learner_courses WHERE id = ? AND owner_id = ?", (course_id, ctx.user_id))
    if row is None:
        raise not_found("That course was not found.")
    return row


def _clean_course(code: str | None, title: str | None) -> tuple[str, str]:
    code = " ".join((code or "").split()).upper()
    title = " ".join((title or "").split())
    if not title:
        raise bad_request("Add the course name.")
    if len(title) > MAX_TITLE:
        raise bad_request(f"Keep the course name under {MAX_TITLE} characters.")
    if len(code) > MAX_CODE:
        raise bad_request(f"Keep the course code under {MAX_CODE} characters.")
    return code, title


def create_course(db: Database, ctx: Ctx, *, code: str = "", title: str) -> dict:
    _rogue(ctx)
    code, title = _clean_course(code, title)
    course_id = new_id()
    with db.tx() as c:
        count = c.scalar("SELECT COUNT(*) FROM learner_courses WHERE owner_id = ?", (ctx.user_id,)) or 0
        if count >= MAX_COURSES:
            raise bad_request(f"You can keep up to {MAX_COURSES} courses. Remove one you no longer study first.")
        if code and c.one("SELECT id FROM learner_courses WHERE owner_id = ? AND code = ?", (ctx.user_id, code)):
            raise AppError(409, f"You already have a course with the code {code}.")
        c.execute(
            "INSERT INTO learner_courses (id, owner_id, code, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (course_id, ctx.user_id, code, title, iso(), iso()))
        return _course_out(c.one(_COURSE_SELECT + "WHERE lc.id = ?", (course_id,)))


def update_course(db: Database, ctx: Ctx, course_id: str, *, code: str | None = None, title: str | None = None) -> dict:
    _rogue(ctx)
    with db.tx() as c:
        row = own_course(c, ctx, course_id)
        new_code, new_title = _clean_course(row["code"] if code is None else code, row["title"] if title is None else title)
        if new_code and new_code != row["code"] and c.one(
                "SELECT id FROM learner_courses WHERE owner_id = ? AND code = ? AND id <> ?",
                (ctx.user_id, new_code, course_id)):
            raise AppError(409, f"You already have a course with the code {new_code}.")
        c.execute("UPDATE learner_courses SET code = ?, title = ?, updated_at = ? WHERE id = ? AND owner_id = ?",
                  (new_code, new_title, iso(), course_id, ctx.user_id))
        return _course_out(c.one(_COURSE_SELECT + "WHERE lc.id = ?", (course_id,)))


def delete_course(db: Database, ctx: Ctx, course_id: str) -> None:
    """The course goes; its notes and scripts stay and become unsorted."""
    _rogue(ctx)
    with db.tx() as c:
        own_course(c, ctx, course_id)
        c.execute("UPDATE notes SET learner_course_id = NULL WHERE learner_course_id = ? AND owner_id = ?",
                  (course_id, ctx.user_id))
        c.execute("UPDATE learner_scripts SET learner_course_id = NULL WHERE learner_course_id = ? AND owner_id = ?",
                  (course_id, ctx.user_id))
        c.execute("DELETE FROM learner_courses WHERE id = ? AND owner_id = ?", (course_id, ctx.user_id))


def check_note_course(c: Conn, ctx: Ctx, course_id: str | None) -> str | None:
    """Used by notes: a rogue learner may file a note under one of their own courses."""
    if not course_id:
        return None
    return own_course(c, ctx, course_id)["id"]


# ---------------------------------------------------------------- scripts

_SCRIPT_SELECT = (
    "SELECT s.*, lc.code AS course_code, lc.title AS course_title, "
    "(SELECT COUNT(*) FROM learner_script_units u WHERE u.script_id = s.id) AS concept_count "
    "FROM learner_scripts s LEFT JOIN learner_courses lc ON lc.id = s.learner_course_id "
)


def _script_out(row: dict, full: bool = False) -> dict:
    report = loads(row.get("diagnosis_json"), {}) or {}
    out = {
        "id": row["id"], "title": row["title"], "status": row["status"],
        "course_id": row["learner_course_id"], "course_code": row.get("course_code") or "",
        "course_title": row.get("course_title") or "", "pages": row["page_count"],
        "guide_pages": row["guide_count"], "concept_count": row.get("concept_count") or 0,
        "missed_count": report.get("missed", 0), "error": row["error"],
        "created_at": row["created_at"], "updated_at": row["updated_at"],
    }
    if full:
        out["transcription"] = row["transcription"]
        out["questions"] = report.get("questions", [])
    return out


def list_scripts(db: Database, ctx: Ctx, course_id: str | None = None) -> list[dict]:
    _rogue(ctx)
    sql, params = _SCRIPT_SELECT + "WHERE s.owner_id = ?", [ctx.user_id]
    if course_id:
        sql += " AND s.learner_course_id = ?"
        params.append(course_id)
    return [_script_out(r) for r in db.query(sql + " ORDER BY s.created_at DESC", params)]


def _own_script(c: Conn, ctx: Ctx, script_id: str) -> dict:
    row = c.one(_SCRIPT_SELECT + "WHERE s.id = ? AND s.owner_id = ?", (script_id, ctx.user_id))
    if row is None:
        raise not_found("That script was not found.")
    return row


def get_script(db: Database, ctx: Ctx, script_id: str) -> dict:
    _rogue(ctx)
    with db.reader() as c:
        return _script_out(_own_script(c, ctx, script_id), full=True)


def _clean_pages(files: list[tuple[str, bytes]], limit: int, label: str) -> list[tuple[str, bytes]]:
    """PDFs become one image per page; every image is re-encoded (see storage)."""
    from app.services import documents

    expanded: list[tuple[str, bytes]] = []
    for name, data in files:
        name = _safe_name(name)
        if Path(name).suffix.lower() == ".pdf" or documents.is_pdf(name, data[:1024]):
            expanded += documents.pdf_page_images(name, data, max_pages=limit)
        else:
            expanded.append((name, data))
    if len(expanded) > limit:
        raise bad_request(f"That is too many {label} ({limit} at most, counting every PDF page).")

    clean = []
    for name, data in expanded:
        if Path(name or "").suffix.lower() not in IMAGE_EXTS:
            raise bad_request(f"{name}: upload a PDF, or a JPEG, PNG or WebP photo.")
        clean.append((name, storage.sanitize_image(name, data)))
    return clean


def _safe_name(name: str) -> str:
    import re

    return re.sub(r"[^A-Za-z0-9._-]+", "_", name or "page")[:80]


def upload_script(
    db: Database,
    ctx: Ctx,
    *,
    title: str,
    course_id: str | None,
    pages: list[tuple[str, bytes]],
    guide: list[tuple[str, bytes]] | None = None,
    own_work: bool = False,
) -> dict:
    _rogue(ctx)
    title = " ".join((title or "").split())
    if not title:
        raise bad_request("Name the test.")
    if len(title) > MAX_SCRIPT_TITLE:
        raise bad_request(f"Keep the test name under {MAX_SCRIPT_TITLE} characters.")
    if not own_work:
        raise bad_request("Confirm the script is your own work.")
    if not pages:
        raise bad_request("Add the pages of your script.")

    today = iso()[:10]
    recent = db.scalar("SELECT COUNT(*) FROM learner_scripts WHERE owner_id = ? AND created_at >= ?",
                       (ctx.user_id, today)) or 0
    if recent >= MAX_SCRIPTS_PER_DAY:
        raise AppError(429, "You have uploaded many scripts today. Try again tomorrow.")

    clean_pages = _clean_pages(pages, MAX_PAGES, "pages")
    clean_guide = _clean_pages(guide or [], MAX_GUIDE_PAGES, "guide pages")
    script_id = new_id()
    folder_owner = f"rogue-{ctx.user_id}"

    with db.tx() as c:
        course = check_note_course(c, ctx, course_id)
        c.execute(
            "INSERT INTO learner_scripts (id, owner_id, learner_course_id, title, status, page_count, guide_count, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, 'processing', ?, ?, ?, ?)",
            (script_id, ctx.user_id, course, title, len(clean_pages), len(clean_guide), iso(), iso()))
        for kind, items in (("page", clean_pages), ("guide", clean_guide)):
            for number, (name, data) in enumerate(items, start=1):
                kind_store, path = storage.save(c, org_id=folder_owner, folder_key=script_id,
                                                name=f"{kind}-{number:02d}.jpg", data=data)
                c.execute(
                    "INSERT INTO learner_script_files (id, script_id, kind, page_no, original_name, storage, path, "
                    "content_type, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'image/jpeg', ?)",
                    (new_id(), script_id, kind, number, name, kind_store, path, iso()))

    jobs.enqueue(db, "learner_script", script_id)
    return get_script(db, ctx, script_id)


def retry_script(db: Database, ctx: Ctx, script_id: str) -> dict:
    _rogue(ctx)
    with db.tx() as c:
        row = _own_script(c, ctx, script_id)
        if row["status"] == "processing":
            raise AppError(409, "This script is still being read.")
        c.execute("UPDATE learner_scripts SET status = 'processing', error = NULL, updated_at = ? WHERE id = ?",
                  (iso(), script_id))
    jobs.enqueue(db, "learner_script", script_id)
    return get_script(db, ctx, script_id)


def delete_script(db: Database, ctx: Ctx, script_id: str) -> None:
    _rogue(ctx)
    with db.tx() as c:
        _own_script(c, ctx, script_id)
        for row in c.query("SELECT * FROM learner_script_files WHERE script_id = ?", (script_id,)):
            storage.remove(c, row)
        unit_ids = [r["unit_id"] for r in c.query(
            "SELECT unit_id FROM learner_script_units WHERE script_id = ?", (script_id,))]
        c.execute("DELETE FROM learner_scripts WHERE id = ? AND owner_id = ?", (script_id, ctx.user_id))
        # units that no other Basics uses go too
        for uid in unit_ids:
            still = c.scalar("SELECT COUNT(*) FROM learner_script_units WHERE unit_id = ?", (uid,)) or 0
            if not still:
                c.execute("DELETE FROM basics_units WHERE unit_id = ? AND owner_id = ? AND organization_id IS NULL",
                          (uid, ctx.user_id))


def processing_ids(c: Conn, user_id: str) -> list[str]:
    return [r["id"] for r in c.query(
        "SELECT id FROM learner_scripts WHERE owner_id = ? AND status = 'processing'", (user_id,))]


# ---------------------------------------------------------------- the background job

def run_script_job(db: Database, script_id: str) -> None:
    try:
        _process(db, script_id)
    except EngineError as exc:
        if exc.transient:
            raise jobs.RetryLater(str(exc)) from exc
        raise
    except RuntimeError as exc:
        cause = exc.__cause__
        if isinstance(cause, EngineError) and cause.transient:
            raise jobs.RetryLater(str(exc)) from exc
        raise


def fail_script_job(db: Database, script_id: str, message: str) -> None:
    text = str(message or "")
    if "HTTP" in text or "reach" in text or "busy" in text:
        text = "The AI service could not be reached. Use Retry in a few minutes."
    with db.tx() as c:
        row = c.one("SELECT owner_id, title FROM learner_scripts WHERE id = ? AND status = 'processing'", (script_id,))
        if row is None:
            return
        c.execute("UPDATE learner_scripts SET status = 'failed', error = ?, updated_at = ? WHERE id = ?",
                  (text[:300] or "Something went wrong. Use Retry.", iso(), script_id))
        notify(c, org_id=None, user_id=row["owner_id"], kind="basics",
               title=f"We could not read {row['title']}",
               body="Check the photos are clear and the right way up, then use Retry.")


def _process(db: Database, script_id: str) -> None:
    with db.reader() as c:
        script = c.one(
            "SELECT s.*, lc.code AS course_code, lc.title AS course_title FROM learner_scripts s "
            "LEFT JOIN learner_courses lc ON lc.id = s.learner_course_id WHERE s.id = ?", (script_id,))
        if script is None or script["status"] != "processing":
            return
        files = c.query("SELECT * FROM learner_script_files WHERE script_id = ? ORDER BY kind, page_no", (script_id,))

    engine = get_engine()
    owner = script["owner_id"]
    scope = scope_for(None, owner)
    subject = script["course_title"] or script["course_code"] or script["title"]
    guide_files = [f for f in files if f["kind"] == "guide"]
    page_files = [f for f in files if f["kind"] == "page"]

    # The questions or marking guide (optional) is read first and used as the
    # reference question for every page.
    guide_text = ""
    for number, f in enumerate(guide_files, start=1):
        raw = transcribe_bytes(storage.read(db, f), {"q": "Questions or marking guide for a test"}, number)
        guide_text += raw.strip() + "\n"
    reference = {"q": guide_text.strip()[:2000] or f"A question from {script['title']}"}

    pool: dict[str, object] = {}
    report, transcripts, missed = [], [], 0

    def add_unit(unit):
        key = slug(unit.concept)
        old = pool.get(key)
        if old is None or (old.mode != "failure" and unit.mode == "failure"):
            pool[key] = unit

    for number, f in enumerate(page_files, start=1):
        try:
            image = storage.read(db, f)
        except FileNotFoundError as exc:
            raise RuntimeError(f"Page {number}: the photo is missing. Upload the script again.") from exc
        raw = transcribe_bytes(image, reference, number)
        transcripts.append(f"--- Page {number} ---\n{raw.strip()}")
        try:
            parsed = parse_transcription(raw)
        except ValueError as exc:
            raise RuntimeError(f"Page {number} could not be read ({exc}).") from exc

        attempt = StudentAttempt(
            steps=[StudentWorkStep(step_number=s.step_number, student_work=s.student_work, interpretation="")
                   for s in parsed.steps],
            final_answer=parsed.final_answer, attempted=True)
        try:
            diagnosis = diagnose_question(
                question_number=number, question_text=parsed.question_text, student_attempt=attempt,
                subject=subject, engine=engine, scope=scope)
        except EngineError as exc:
            if exc.transient:
                raise
            raise RuntimeError(f"Page {number}: {exc}") from exc

        for public in diagnosis.component_basics + ([diagnosis.question_basics] if diagnosis.question_basics else []):
            full = engine.get_unit(public.unit_id)
            if full is not None:
                add_unit(full)

        failures = [{"name": x.name, "type": x.type, "reason": x.reason} for x in diagnosis.component_failures]
        missed += len(failures)
        report.append({
            "number": number, "question": parsed.question_text, "correct": diagnosis.correct,
            "final_answer": parsed.final_answer,
            "first_invalid_step": diagnosis.reasoning_analysis.first_invalid_step if diagnosis.reasoning_analysis else None,
            "steps": [{"number": s.step_number, "work": s.student_work} for s in parsed.steps],
            "failures": failures,
            "concept": diagnosis.question_concept.name if diagnosis.question_concept else None,
        })

    units = list(pool.values())

    with db.tx() as c:
        still = c.one("SELECT status FROM learner_scripts WHERE id = ?", (script_id,))
        if still is None or still["status"] != "processing":
            return   # deleted meanwhile
        c.execute("DELETE FROM learner_script_units WHERE script_id = ?", (script_id,))
        for position, unit in enumerate(units):
            persist_unit(c, unit, org_id=None, owner_id=owner)
            c.execute(
                "INSERT INTO learner_script_units (script_id, unit_id, position, role) VALUES (?, ?, ?, ?)",
                (script_id, unit.unit_id, position, "component" if unit.mode == "failure" else "question"))
        c.execute(
            "UPDATE learner_scripts SET status = 'ready', error = NULL, transcription = ?, diagnosis_json = ?, "
            "updated_at = ? WHERE id = ?",
            ("\n\n".join(transcripts) or None, dumps({"questions": report, "missed": missed}), iso(), script_id))
        notify(c, org_id=None, user_id=owner, kind="basics", title=f"Basics ready: {script['title']}",
               body=f"Your Basics has {len(units)} concept{'s' if len(units) != 1 else ''} to work through.")

    try:
        ratelimit.record_ai(db, None, owner, max(1, len(page_files) + len(guide_files)))
    except Exception:
        logger.exception("could not record AI usage")


# ---------------------------------------------------------------- flows for the Basics page

def script_flows(c: Conn, ctx: Ctx, progress_for, percent) -> list[dict]:
    """Ready scripts as test Basics, shaped like the school test flows."""
    flows = []
    for s in c.query(_SCRIPT_SELECT + "WHERE s.owner_id = ? AND s.status = 'ready' ORDER BY s.created_at DESC",
                     (ctx.user_id,)):
        units = c.query(
            "SELECT su.position, su.role, u.unit_id, u.concept FROM learner_script_units su "
            "JOIN basics_units u ON u.unit_id = su.unit_id WHERE su.script_id = ? ORDER BY su.position",
            (s["id"],))
        prog = progress_for(c, ctx.user_id, [u["unit_id"] for u in units])
        concepts = [{"id": slug(u["concept"]), "name": u["concept"], "unit_id": u["unit_id"],
                     "role": u["role"], **prog[u["unit_id"]]} for u in units]
        flows.append({
            "id": f"script:{s['id']}", "kind": "test", "ref_id": s["id"], "source": "script",
            "title": s["title"], "course_code": s["course_code"] or s["course_title"] or "",
            "status": "ready", "percent": percent(concepts), "concepts": concepts,
            "exploded": [], "created_at": s["created_at"],
        })
    return flows
