"""Tests and quizzes: building them, listing them, and the submissions made to them."""

import re
from pathlib import Path

from app.core.config import get_settings
from app.core.context import Ctx, require_role, require_school
from app.core.db import Conn, Database, dumps, iso, loads, new_id
from app.core.errors import AppError, bad_request, conflict, forbidden, not_found
from app.services import jobs, storage
from app.services.auth import audit
from app.services.notifications import notify

QUESTION_TYPES = ("Calculation", "Theory", "Multiple choice")
TEST_KINDS = ("Assignment", "Test", "Quiz")
TEST_STATUSES = ("Draft", "Published", "Closed")
ALLOWED_IMAGES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


# ---------------------------------------------------------------- questions

def _marks(question: dict) -> float:
    total = 0.0
    for criterion in question.get("c", []):
        try:
            total += float(criterion[1])
        except (TypeError, ValueError, IndexError):
            pass
    return total


MAX_QUESTIONS = 100
MAX_QUESTION_CHARS = 5000


def clean_questions(raw: list) -> list[dict]:
    questions = []

    if len(raw or []) > MAX_QUESTIONS:
        raise bad_request(f"A test can have at most {MAX_QUESTIONS} questions.")

    for i, q in enumerate(raw or [], start=1):
        if not isinstance(q, dict):
            raise bad_request(f"Question {i} is not valid.")
        text = str(q.get("q", "")).strip()
        if len(text) > MAX_QUESTION_CHARS:
            raise bad_request(f"Question {i} is too long.")
        kind = q.get("t", "Theory")

        if kind not in QUESTION_TYPES:
            raise bad_request(f"Question {i}: unknown type.")
        if not text:
            raise bad_request(f"Question {i} has no text.")

        item = {"t": kind, "q": text, "r": bool(q.get("r", False)), "c": []}

        criteria = q.get("c", []) or []
        if not isinstance(criteria, list) or len(criteria) > 30:
            raise bad_request(f"Question {i}: too many marking criteria.")
        for crit in criteria:
            if not isinstance(crit, (list, tuple)) or len(crit) < 2:
                raise bad_request(f"Question {i}: each criterion needs a name and marks.")
            name = str(crit[0]).strip()[:300]
            try:
                marks = float(crit[1])
            except (TypeError, ValueError):
                raise bad_request(f"Question {i}: marks must be numbers.")
            if marks < 0 or marks > 1000 or marks != marks:
                raise bad_request(f"Question {i}: marks must be between 0 and 1000.")
            if not name and marks > 0:
                name = "Correct, complete answer"
            if name:
                item["c"].append([name, str(int(marks) if marks == int(marks) else marks)])

        if kind == "Multiple choice":
            options = [str(o).strip()[:500] for o in (q.get("options", []) or [])[:12] if str(o).strip()]
            answer = q.get("answer")
            if len(options) < 2:
                raise bad_request(f"Question {i}: add at least two options.")
            if not isinstance(answer, int) or not 0 <= answer < len(options):
                raise bad_request(f"Question {i}: choose the correct option.")
            item.update(options=options, answer=answer, concept=str(q.get("concept", "")).strip()[:120])
            if not item["c"]:
                item["c"] = [["Correct option", "1"]]

        if _marks(item) <= 0:
            raise bad_request(f"Question {i}: add marking criteria with marks.")

        questions.append(item)

    if not questions:
        raise bad_request("Add at least one question.")

    return questions


def student_questions(questions: list[dict]) -> list[dict]:
    """What a student may see: never the answer or the concept tag."""
    return [
        {k: v for k, v in q.items() if k not in ("answer", "concept")} | {"marks": _marks(q)}
        for q in questions
    ]


def total_marks(questions: list[dict]) -> float:
    return sum(_marks(q) for q in questions)


# ---------------------------------------------------------------- tests

def _course_for_write(c: Conn, ctx: Ctx, course_id: str) -> dict:
    course = c.one(
        "SELECT * FROM courses WHERE id = ? AND organization_id = ?", (course_id, ctx.org_id)
    )
    if course is None:
        raise not_found("Course not found.")
    if ctx.role == "instructor" and course["instructor_id"] != ctx.user_id:
        raise forbidden("You can only set tests for your own courses.")
    return course


def save_test(
    db: Database,
    ctx: Ctx,
    *,
    test_id: str | None = None,
    course_id: str,
    title: str,
    kind: str = "Test",
    questions: list,
    due_at: str | None = None,
    settings: dict | None = None,
    status: str = "Draft",
) -> dict:
    require_role(ctx, "instructor", "admin")
    require_school(ctx)

    title = (title or "").strip()
    if not title:
        raise bad_request("Add a title.")
    if len(title) > 200:
        raise bad_request("Keep the title under 200 characters.")
    if kind not in TEST_KINDS:
        raise bad_request("Kind must be Test or Quiz.")
    if status not in TEST_STATUSES:
        raise bad_request("Unknown status.")

    cleaned = clean_questions(questions)

    with db.tx() as c:
        _course_for_write(c, ctx, course_id)

        if test_id is None:
            test_id = new_id()
            c.execute(
                "INSERT INTO tests (id, organization_id, course_id, title, kind, status, due_at, "
                "created_by, questions_json, settings_json, created_at, term_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (test_id, ctx.org_id, course_id, title, kind, status, due_at or None, ctx.user_id,
                 dumps(cleaned), dumps(settings or {}), iso(), current_term_id(c, ctx.org_id)),
            )
        else:
            existing = c.one(
                "SELECT * FROM tests WHERE id = ? AND organization_id = ?", (test_id, ctx.org_id)
            )
            if existing is None:
                raise not_found("Test not found.")
            _course_for_write(c, ctx, existing["course_id"])
            c.execute(
                "UPDATE tests SET course_id = ?, title = ?, kind = ?, status = ?, due_at = ?, "
                "questions_json = ?, settings_json = ? WHERE id = ? AND organization_id = ?",
                (course_id, title, kind, status, due_at or None, dumps(cleaned),
                 dumps(settings or {}), test_id, ctx.org_id),
            )

        if status == "Published":
            _notify_published(c, ctx.org_id, course_id, test_id, title)
        audit(c, ctx.org_id, ctx.user_id, "test_saved", title)

    return get_test(db, ctx, test_id)


def _notify_published(c: Conn, org_id: str, course_id: str, test_id: str, title: str) -> None:
    """Tell the enrolled students about a newly published assignment (once)."""
    heading = f"New assignment posted: {title}"
    code = c.scalar("SELECT code FROM courses WHERE id = ?", (course_id,)) or ""

    for r in c.query("SELECT user_id FROM enrollments WHERE course_id = ? AND ended_at IS NULL", (course_id,)):
        if not c.one("SELECT id FROM notifications WHERE user_id = ? AND kind = 'assignment' AND title = ?",
                     (r["user_id"], heading)):
            notify(c, org_id=org_id, user_id=r["user_id"], kind="assignment", title=heading,
                   body=f"{code}. Open Assignments to start.")


def set_test_status(db: Database, ctx: Ctx, test_id: str, status: str) -> dict:
    require_role(ctx, "instructor", "admin")
    if status not in TEST_STATUSES:
        raise bad_request("Unknown status.")

    with db.tx() as c:
        row = c.one("SELECT * FROM tests WHERE id = ? AND organization_id = ?", (test_id, ctx.org_id))
        if row is None:
            raise not_found("Test not found.")
        _course_for_write(c, ctx, row["course_id"])
        c.execute("UPDATE tests SET status = ? WHERE id = ?", (status, test_id))
        if status == "Published":
            _notify_published(c, ctx.org_id, row["course_id"], test_id, row["title"])

    return get_test(db, ctx, test_id)


def _serialize_test(row: dict, ctx: Ctx, submitted: int = 0, enrolled: int = 0, mine: dict | None = None) -> dict:
    questions = loads(row["questions_json"], [])
    staff = ctx.role in ("instructor", "admin")

    return {
        "id": row["id"], "title": row["title"], "course_id": row["course_id"],
        "course_code": row.get("course_code", ""), "kind": row["kind"], "status": row["status"],
        "term": f"{row['term_session']} {row['term_name']}" if row.get("term_session") else "", "current_term": bool(row.get("term_current")) or not row.get("term_id"),
        "due_at": row["due_at"], "question_count": len(questions),
        "marks": total_marks(questions), "submitted": submitted, "enrolled": enrolled,
        "questions": questions if staff else student_questions(questions),
        "settings": loads(row["settings_json"], {}),
        "my_submission": mine,
        "created_at": row["created_at"],
    }


_TEST_SELECT = ("SELECT t.*, c.code AS course_code, tm.session AS term_session, tm.name AS term_name, tm.is_current AS term_current "
                "FROM tests t JOIN courses c ON c.id = t.course_id LEFT JOIN terms tm ON tm.id = t.term_id ")


def current_term_id(c: Conn, org_id: str) -> str | None:
    """The school's current term or semester, if it runs terms (a plain course has none)."""
    row = c.one("SELECT id FROM terms WHERE organization_id = ? AND is_current = 1", (org_id,))
    return row["id"] if row else None


def list_tests(db: Database, ctx: Ctx, test_id: str | None = None) -> list[dict]:
    org_id = require_school(ctx)
    one = " AND t.id = ?" if test_id else ""
    extra = [test_id] if test_id else []

    with db.reader() as c:
        if ctx.role == "admin":
            rows = c.query(_TEST_SELECT + "WHERE t.organization_id = ? AND c.status <> 'Practice'" + one + " ORDER BY t.created_at DESC",
                           [org_id, *extra])
        elif ctx.role == "instructor":
            rows = c.query(
                _TEST_SELECT + "WHERE t.organization_id = ? AND c.status <> 'Practice' AND c.instructor_id = ?" + one
                + " ORDER BY t.created_at DESC", [org_id, ctx.user_id, *extra])
        else:
            rows = c.query(
                _TEST_SELECT + "WHERE t.organization_id = ? AND c.status <> 'Practice' AND t.status IN ('Published', 'Closed') "
                "AND (t.course_id IN (SELECT course_id FROM enrollments WHERE user_id = ? AND ended_at IS NULL) "
                "OR t.id IN (SELECT test_id FROM submissions WHERE student_id = ?))" + one
                + " ORDER BY t.created_at DESC", [org_id, ctx.user_id, ctx.user_id, *extra])

        ids = [r["id"] for r in rows]
        course_ids = list({r["course_id"] for r in rows})
        submitted, enrolled, mine = {}, {}, {}
        if ids:
            marks = ",".join("?" for _ in ids)
            for x in c.query(
                    f"SELECT test_id, COUNT(*) AS n FROM submissions WHERE test_id IN ({marks}) GROUP BY test_id", ids):
                submitted[x["test_id"]] = x["n"]
            cmarks = ",".join("?" for _ in course_ids)
            for x in c.query(
                    f"SELECT course_id, COUNT(*) AS n FROM enrollments WHERE course_id IN ({cmarks}) AND ended_at IS NULL GROUP BY course_id",
                    course_ids):
                enrolled[x["course_id"]] = x["n"]
            if ctx.role == "student":
                for x in c.query(
                        f"SELECT id, test_id, status, score, max_score FROM submissions "
                        f"WHERE student_id = ? AND test_id IN ({marks})", [ctx.user_id, *ids]):
                    mine[x["test_id"]] = {"id": x["id"], "status": x["status"], "score": x["score"],
                                          "max_score": x["max_score"]}

        return [
            _serialize_test(r, ctx, submitted.get(r["id"], 0), enrolled.get(r["course_id"], 0), mine.get(r["id"]))
            for r in rows
        ]


def get_test(db: Database, ctx: Ctx, test_id: str) -> dict:
    for t in list_tests(db, ctx, test_id=test_id):
        if t["id"] == test_id:
            return t
    raise not_found("Test not found.")


# ---------------------------------------------------------------- submissions

def _sub_row_public(r: dict) -> dict:
    score = r["score"]
    return {
        "id": r["id"], "test_id": r["test_id"], "test_title": r["test_title"],
        "course_code": r["course_code"], "student_id": r["student_id"],
        "student_name": r["student_name"], "student_matric": r.get("student_matric") or "",
        "status": r["status"], "integrity": r["integrity"], "score": score,
        "max_score": r["max_score"],
        "score_label": None if score is None else f"{score:g}/{r['max_score']:g}",
        "source": r["source"], "submitted_at": r["submitted_at"], "graded_at": r["graded_at"],
        "error": r["error"],
    }


_SUB_SELECT = (
    "SELECT s.*, t.title AS test_title, c.code AS course_code, u.name AS student_name, "
    "u.matric AS student_matric FROM submissions s "
    "JOIN tests t ON t.id = s.test_id JOIN courses c ON c.id = t.course_id "
    "JOIN users u ON u.id = s.student_id "
)


def list_submissions(db: Database, ctx: Ctx, limit: int = 3000) -> list[dict]:
    org_id = require_school(ctx)
    limit = max(1, min(int(limit), 10000))

    with db.reader() as c:
        if ctx.role == "admin":
            rows = c.query(_SUB_SELECT + "WHERE s.organization_id = ? AND c.status <> 'Practice' ORDER BY s.submitted_at DESC LIMIT ?",
                           (org_id, limit))
        elif ctx.role == "instructor":
            rows = c.query(
                _SUB_SELECT + "WHERE s.organization_id = ? AND c.status <> 'Practice' AND c.instructor_id = ? ORDER BY s.submitted_at DESC LIMIT ?",
                (org_id, ctx.user_id, limit))
        else:
            rows = c.query(
                _SUB_SELECT + "WHERE s.organization_id = ? AND c.status <> 'Practice' AND s.student_id = ? ORDER BY s.submitted_at DESC LIMIT ?",
                (org_id, ctx.user_id, limit))
        return [_sub_row_public(r) for r in rows]


def _get_sub(c: Conn, ctx: Ctx, submission_id: str) -> dict:
    org_id = require_school(ctx)
    row = c.one(_SUB_SELECT + "WHERE s.id = ? AND s.organization_id = ?", (submission_id, org_id))

    if row is None:
        raise not_found("Submission not found.")
    if ctx.role == "student" and row["student_id"] != ctx.user_id:
        raise not_found("Submission not found.")
    if ctx.role == "instructor":
        owner = c.scalar("SELECT instructor_id FROM courses WHERE id = (SELECT course_id FROM tests WHERE id = ?)",
                         (row["test_id"],))
        if owner != ctx.user_id:
            raise not_found("Submission not found.")
    return row


def get_submission(db: Database, ctx: Ctx, submission_id: str) -> dict:
    with db.reader() as c:
        row = _get_sub(c, ctx, submission_id)
        out = _sub_row_public(row)
        out["transcription"] = row["transcription"] if ctx.role != "student" else None
        out["answers"] = loads(row["answers_json"], [])
        out["diagnosis"] = loads(row["diagnosis_json"], None)
        out["feedback"] = row["feedback"]
        out["questions"] = loads(
            c.scalar("SELECT questions_json FROM tests WHERE id = ?", (row["test_id"],)), [])
        if ctx.role == "student":
            out["questions"] = student_questions(out["questions"])
        return out


def submit_answers(db: Database, ctx: Ctx, test_id: str, answers: list[dict]) -> dict:
    """A student submits typed answers / chosen options."""
    require_role(ctx, "student")
    org_id = require_school(ctx)

    with db.tx() as c:
        test = c.one(
            _TEST_SELECT + "WHERE t.id = ? AND t.organization_id = ? AND t.status = 'Published' "
            "AND t.course_id IN (SELECT course_id FROM enrollments WHERE user_id = ? AND ended_at IS NULL)",
            (test_id, org_id, ctx.user_id))
        if test is None:
            raise not_found("That assignment is not open to you.")
        if c.one("SELECT id FROM submissions WHERE test_id = ? AND student_id = ?", (test_id, ctx.user_id)):
            raise conflict("You have already submitted this.")

        questions = loads(test["questions_json"], [])
        if len(answers or []) > len(questions):
            raise bad_request("There are more answers than questions.")
        cleaned = []
        seen = set()
        for a in answers or []:
            if not isinstance(a, dict):
                raise bad_request("An answer is not valid.")
            index = a.get("q")
            if not isinstance(index, int) or not 0 <= index < len(questions):
                raise bad_request("An answer refers to a question that does not exist.")
            if index in seen:
                raise bad_request("Two answers refer to the same question.")
            seen.add(index)
            choice = a.get("choice")
            if choice is not None and (not isinstance(choice, int) or isinstance(choice, bool)):
                raise bad_request("Choose an option by number.")
            cleaned.append({"q": index, "text": str(a.get("text") or "")[:8000], "choice": choice})

        if not any(x["text"].strip() or x["choice"] is not None for x in cleaned):
            raise bad_request("Answer at least one question before submitting.")

        sub_id = new_id()
        c.execute(
            "INSERT INTO submissions (id, organization_id, test_id, student_id, status, max_score, "
            "answers_json, source, submitted_at) VALUES (?, ?, ?, ?, 'processing', ?, ?, 'student', ?)",
            (sub_id, org_id, test_id, ctx.user_id, total_marks(questions), dumps(cleaned), iso()))

    jobs.enqueue(db, "submission", sub_id, org_id=org_id, max_attempts=12)
    return get_submission(db, ctx, sub_id)


def _safe_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name or "page")[:80]


def upload_scripts(
    db: Database, ctx: Ctx, test_id: str, student_id: str, files: list[tuple[str, bytes]]
) -> dict:
    """Staff upload photos of a student's paper script, one page per question, in order."""
    require_role(ctx, "instructor", "admin")
    org_id = require_school(ctx)
    settings = get_settings()

    if not files:
        raise bad_request("Add at least one page.")
    if len(files) > 30:
        raise bad_request("That is too many pages (30 at most).")

    # A PDF becomes one page image per PDF page, in order.
    from app.services import documents

    expanded: list[tuple[str, bytes]] = []
    for name, data in files:
        name = _safe_name(name)
        if Path(name).suffix.lower() == ".pdf" or documents.is_pdf(name, data[:1024]):
            expanded += documents.pdf_page_images(name, data, max_pages=30)
        else:
            expanded.append((name, data))
    if len(expanded) > 30:
        raise bad_request("That is too many pages (30 at most, counting every PDF page).")

    clean_pages = []
    for name, data in expanded:
        ext = Path(name or "").suffix.lower()
        if ext not in ALLOWED_IMAGES:
            raise bad_request(f"{name}: upload a PDF, or a JPEG, PNG or WebP photo.")
        clean_pages.append((name, storage.sanitize_image(name, data)))

    sub_id = new_id()

    with db.tx() as c:
        test = c.one(_TEST_SELECT + "WHERE t.id = ? AND t.organization_id = ?", (test_id, org_id))
        if test is None:
            raise not_found("Test not found.")
        _course_for_write(c, ctx, test["course_id"])

        student = c.one(
            "SELECT u.id, u.name FROM users u JOIN enrollments e ON e.user_id = u.id "
            "WHERE u.id = ? AND u.organization_id = ? AND u.role = 'student' AND e.course_id = ?",
            (student_id, org_id, test["course_id"]))
        if student is None:
            raise not_found("That student is not in this course.")

        old = c.one("SELECT id FROM submissions WHERE test_id = ? AND student_id = ?", (test_id, student_id))
        if old:
            storage.remove_for_submission(c, old["id"])
            c.execute("DELETE FROM submissions WHERE id = ?", (old["id"],))

        questions = loads(test["questions_json"], [])
        c.execute(
            "INSERT INTO submissions (id, organization_id, test_id, student_id, status, max_score, "
            "answers_json, source, uploaded_by, submitted_at) VALUES (?, ?, ?, ?, 'processing', ?, '[]', "
            "'instructor_upload', ?, ?)",
            (sub_id, org_id, test_id, student_id, total_marks(questions), ctx.user_id, iso()))

        for page, (name, data) in enumerate(clean_pages, start=1):
            kind, where = storage.save(c, org_id=org_id, folder_key=sub_id, name=f"{page:02d}.jpg", data=data)
            c.execute(
                "INSERT INTO submission_files (id, submission_id, path, original_name, page_no, question_no, "
                "storage, content_type, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'image/jpeg', ?)",
                (new_id(), sub_id, where, name, page, page, kind, iso()))

        notify(c, org_id=org_id, user_id=student_id, kind="script",
               title="Script received",
               body=f"Your instructor uploaded your script for {test['title']}.")

    jobs.enqueue(db, "submission", sub_id, org_id=org_id, max_attempts=12)
    return get_submission(db, ctx, sub_id)


def retry_submission(db: Database, ctx: Ctx, submission_id: str) -> dict:
    require_role(ctx, "instructor", "admin")
    with db.tx() as c:
        row = _get_sub(c, ctx, submission_id)
        if row["status"] not in ("failed", "processing"):
            raise conflict("Only a failed submission can be retried.")
        c.execute("UPDATE submissions SET status = 'processing', error = NULL WHERE id = ?", (submission_id,))

    jobs.enqueue(db, "submission", submission_id, org_id=ctx.org_id, max_attempts=12)
    return get_submission(db, ctx, submission_id)


def grade_submission(db: Database, ctx: Ctx, submission_id: str, fraction: float, feedback: str = "") -> dict:
    """Instructor marks a submission. `fraction` is 0 to 1 of the maximum score."""
    require_role(ctx, "instructor", "admin")

    if not isinstance(fraction, (int, float)) or fraction != fraction or not 0 <= fraction <= 1:
        raise bad_request("The grade must be between 0 and 1.")

    with db.tx() as c:
        row = _get_sub(c, ctx, submission_id)
        if row["status"] in ("processing", "failed"):
            raise conflict("Wait until the script has been processed.")

        score = round(fraction * (row["max_score"] or 0), 2)
        c.execute(
            "UPDATE submissions SET status = 'Graded', score = ?, feedback = ?, graded_by = ?, graded_at = ? WHERE id = ?",
            (score, (feedback or "").strip()[:2000], ctx.user_id, iso(), submission_id))
        notify(c, org_id=ctx.org_id, user_id=row["student_id"], kind="grade",
               title=f"{row['test_title']} graded", body="Your instructor released your grade.")

    return get_submission(db, ctx, submission_id)


# ---------------------------------------------------------------- photo of a written answer

MAX_ANSWER_PHOTOS = 4


def read_answer_photos(db: Database, ctx: Ctx, test_id: str, question: int, files: list[tuple[str, bytes]]) -> dict:
    """A student photographs a handwritten answer. Basics reads it and returns
    the text, one step per line, for the student to check and edit before
    submitting. Nothing is stored."""
    from app.engine import EngineError
    from app.services.scripts import transcribe_bytes
    from app.services.plain_math import to_plain
    from app.services.transcription_parser import parse_transcription

    require_role(ctx, "student")
    org_id = require_school(ctx)
    if not files:
        raise bad_request("Add a photo of your answer.")
    if len(files) > MAX_ANSWER_PHOTOS:
        raise bad_request(f"Add at most {MAX_ANSWER_PHOTOS} photos for one answer.")

    with db.reader() as c:
        test = c.one(
            _TEST_SELECT + "WHERE t.id = ? AND t.organization_id = ? AND t.status = 'Published' "
            "AND t.course_id IN (SELECT course_id FROM enrollments WHERE user_id = ? AND ended_at IS NULL)",
            (test_id, org_id, ctx.user_id))
        if test is None:
            raise not_found("That assignment is not open to you.")
        if c.one("SELECT id FROM submissions WHERE test_id = ? AND student_id = ?", (test_id, ctx.user_id)):
            raise conflict("You have already submitted this.")
    questions = loads(test["questions_json"], [])
    if not isinstance(question, int) or not 0 <= question < len(questions):
        raise bad_request("That question does not exist.")
    q = questions[question]
    if q.get("t") == "Multiple choice":
        raise bad_request("Multiple-choice questions are answered by picking an option.")

    lines: list[str] = []
    final = ""
    for name, data in files:
        ext = Path(name or "").suffix.lower()
        if ext not in ALLOWED_IMAGES:
            raise bad_request(f"{name}: upload a JPEG, PNG or WebP photo.")
        image = storage.sanitize_image(name, data)
        try:
            raw = transcribe_bytes(image, q, question + 1)
        except EngineError as exc:
            raise AppError(503 if exc.transient else 422, str(exc)) from exc
        try:
            script = parse_transcription(raw)
            lines += [s.student_work.strip() for s in script.steps if s.student_work.strip()]
            final = (script.final_answer or "").strip() or final
        except ValueError:
            # The model answered in free text: keep its lines as they are.
            lines += [l.strip() for l in raw.splitlines() if l.strip() and not l.strip().endswith(":")]
    # Plain text the student can edit: no LaTeX, $ signs or markdown from the model.
    lines = [p for p in (to_plain(l) for l in lines) if p]
    final = to_plain(final)
    if final and lines and final.lower() not in lines[-1].lower():
        lines.append(f"Final answer: {final}")
    text = "\n".join(lines).strip()
    if not text:
        raise AppError(422, "Basics could not read any writing in that photo. Try a clearer, closer photo.")
    return {"text": text[:MAX_QUESTION_CHARS], "unclear": "[unclear]" in text}
