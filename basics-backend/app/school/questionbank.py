"""Question bank and exam prep.

Two banks share one table:

* school: the school's own past exam questions, filed by session and by class
  (secondary) or course (university), so students can prepare for the exams ahead.
* exam:   WAEC, NECO and JAMB style past questions for exam preparation, filed by
          exam, subject and year. The school adds these itself (typed, or imported
          from a CSV), so it only uses papers it has the right to use.

Students practise from either bank. Objective questions are marked at once; each
submitted practice also goes through the same pipeline as coursework (as a hidden
practice test), which builds Basics on exactly the ideas the student got wrong.
"""

from __future__ import annotations

import csv
import io
import random
import re

from app.core.context import Ctx, require_school
from app.core.db import Conn, Database, dumps, iso, loads, new_id
from app.core.errors import bad_request, forbidden, not_found
from app.services import jobs
from app.services.auth import audit
from app.school import institution as I
from app.school import permissions as P
from app.school.core import class_of, text

EXAMS = ("WAEC", "NECO", "JAMB")
BANKS = ("school", "exam")
LETTERS = "ABCDEF"
MAX_PRACTICE = 60


# ---------------------------------------------------------------- who may do what

def _editor(c: Conn, ctx: Ctx) -> bool:
    return ctx.role in ("admin", "instructor") or (ctx.role == "staff" and P.has(c, ctx, "results", P.EDIT))


def _need_editor(c: Conn, ctx: Ctx) -> None:
    if not _editor(c, ctx):
        raise forbidden("Only teachers, lecturers and exam staff can change the question bank.")


def _need_member(ctx: Ctx) -> None:
    if ctx.role not in ("admin", "instructor", "staff", "student"):
        raise forbidden("The question bank is for students and staff.")


def _student_reach(c: Conn, org_id: str, student_id: str) -> tuple[set, set] | None:
    """(class ids, course ids) of the school bank this student sees; None means everything."""
    klass = class_of(c, student_id)
    classes = {klass["id"]} if klass else set()
    if I.is_university(c, org_id):
        dept = (klass or {}).get("department") or ""
        courses = {r["id"] for r in c.query(
            "SELECT id FROM academic_courses WHERE organization_id = ? AND (department = ? OR kind = 'Required')", (org_id, dept))}
        courses |= {r["course_id"] for r in c.query("SELECT course_id FROM course_registrations WHERE student_id = ?", (student_id,))}
        return classes, courses
    return classes, set()


def _visible(c: Conn, ctx: Ctx, rows: list[dict]) -> list[dict]:
    if ctx.role != "student":
        return rows
    classes, courses = _student_reach(c, ctx.org_id, ctx.user_id)
    return [r for r in rows if r["bank"] == "exam"
            or ((not r["class_id"] or r["class_id"] in classes) and (not r["course_id"] or r["course_id"] in courses))]


# ---------------------------------------------------------------- reading

def _out(r: dict, with_answer: bool) -> dict:
    out = {"id": r["id"], "bank": r["bank"], "exam": r["exam"], "subject": r["subject"], "year": r["year"],
           "session": r["session_label"], "class_id": r["class_id"], "class_name": r.get("class_name") or "",
           "course_id": r["course_id"], "course": r.get("course_code") or "", "kind": r["kind"], "body": r["body"],
           "options": loads(r["options_json"], []), "marks": r["marks"]}
    if with_answer:
        out.update(answer=r["answer"], explanation=r["explanation"])
    return out


_SELECT = ("SELECT q.*, k.name AS class_name, ac.code AS course_code FROM bank_questions q "
           "LEFT JOIN school_classes k ON k.id = q.class_id LEFT JOIN academic_courses ac ON ac.id = q.course_id ")


def _query(c: Conn, org_id: str, f: dict, limit: int = 2000) -> list[dict]:
    where, params = ["q.organization_id = ?"], [org_id]
    for key, col in (("bank", "q.bank"), ("exam", "q.exam"), ("subject", "q.subject"), ("year", "q.year"),
                     ("class_id", "q.class_id"), ("course_id", "q.course_id"), ("session", "q.session_label")):
        if f.get(key):
            where.append(f"{col} = ?")
            params.append(str(f[key])[:120])
    if f.get("q"):
        where.append("q.body LIKE ?")
        params.append("%" + str(f["q"])[:80] + "%")
    return c.query(_SELECT + "WHERE " + " AND ".join(where) + " ORDER BY q.subject, q.year DESC, q.created_at LIMIT ?",
                   (*params, limit))


def list_questions(db: Database, ctx: Ctx, filters: dict) -> dict:
    org_id = require_school(ctx)
    _need_member(ctx)
    with db.reader() as c:
        editor = _editor(c, ctx)
        rows = _visible(c, ctx, _query(c, org_id, filters))
        everything = _visible(c, ctx, _query(c, org_id, {"bank": filters.get("bank")} if filters.get("bank") else {}, 20000))
        classes = c.query("SELECT id, name FROM school_classes WHERE organization_id = ? ORDER BY name", (org_id,)) if editor else []
        courses = c.query("SELECT id, code, title FROM academic_courses WHERE organization_id = ? ORDER BY code", (org_id,)) if editor else []
    facets: dict[str, dict] = {"subject": {}, "exam": {}, "year": {}, "session": {}}
    for r in everything:
        for key, value in (("subject", r["subject"]), ("exam", r["exam"]), ("year", r["year"]), ("session", r["session_label"])):
            if value:
                facets[key][value] = facets[key].get(value, 0) + 1
    return {"questions": [_out(r, editor) for r in rows[:500]], "total": len(rows), "editor": editor,
            "facets": {k: sorted(v.items(), key=lambda kv: (-kv[1], kv[0]) if k == "subject" else kv[0], reverse=k == "year")
                       for k, v in facets.items()},
            "classes": classes, "courses": courses, "exams": list(EXAMS)}


# ---------------------------------------------------------------- writing

def _clean(c: Conn, org_id: str, data: dict) -> tuple:
    bank = data.get("bank") or "school"
    if bank not in BANKS:
        raise bad_request("Choose the school's own bank or exam prep.")
    exam = (data.get("exam") or "").upper().strip()
    if bank == "exam" and exam not in EXAMS:
        raise bad_request("Choose WAEC, NECO or JAMB.")
    if bank == "school":
        exam = ""
    subject = text(data.get("subject"), 80)
    if not subject:
        raise bad_request("Add the subject or course name.")
    body = str(data.get("body") or "").strip()[:4000]
    if not body:
        raise bad_request("Type the question.")
    kind = data.get("kind") or "mcq"
    if kind not in ("mcq", "theory"):
        raise bad_request("A question is objective (options) or theory.")
    options: list[str] = []
    answer = str(data.get("answer") if data.get("answer") is not None else "").strip()
    if kind == "mcq":
        options = [str(o).strip()[:500] for o in (data.get("options") or []) if str(o).strip()][:6]
        if len(options) < 2:
            raise bad_request("An objective question needs at least two options.")
        if answer.upper() in LETTERS[:len(options)] and not answer.isdigit():
            answer = str(LETTERS.index(answer.upper()))
        if not answer.isdigit() or not 0 <= int(answer) < len(options):
            raise bad_request("Choose the correct option.")
    else:
        answer = answer[:4000]
    try:
        marks = float(data.get("marks") or 1)
    except (TypeError, ValueError) as exc:
        raise bad_request("Marks must be a number.") from exc
    if not 0 < marks <= 100:
        raise bad_request("Marks must be between 0 and 100.")
    class_id = data.get("class_id") or None
    course_id = data.get("course_id") or None
    if class_id and not c.one("SELECT id FROM school_classes WHERE id = ? AND organization_id = ?", (class_id, org_id)):
        raise bad_request("That class does not exist.")
    if course_id and not c.one("SELECT id FROM academic_courses WHERE id = ? AND organization_id = ?", (course_id, org_id)):
        raise bad_request("That course does not exist.")
    year = text(data.get("year"), 9)
    if year and not re.fullmatch(r"\d{4}(/\d{4})?", year):
        raise bad_request("Year is like 2019.")
    return (bank, exam, subject, year, text(data.get("session"), 20), class_id if bank == "school" else None,
            course_id if bank == "school" else None, kind, body, dumps(options), answer,
            str(data.get("explanation") or "").strip()[:4000], marks)


COLS = "bank, exam, subject, year, session_label, class_id, course_id, kind, body, options_json, answer, explanation, marks"


def save_question(db: Database, ctx: Ctx, question_id: str | None, data: dict) -> dict:
    org_id = require_school(ctx)
    with db.tx() as c:
        _need_editor(c, ctx)
        values = _clean(c, org_id, data)
        if question_id:
            if not c.one("SELECT id FROM bank_questions WHERE id = ? AND organization_id = ?", (question_id, org_id)):
                raise not_found("That question was not found.")
            c.execute(f"UPDATE bank_questions SET {', '.join(col.strip() + ' = ?' for col in COLS.split(','))} WHERE id = ?",
                      (*values, question_id))
        else:
            question_id = new_id()
            c.execute(f"INSERT INTO bank_questions (id, organization_id, {COLS}, created_by, created_at) "
                      f"VALUES (?, ?, {', '.join('?' * 13)}, ?, ?)", (question_id, org_id, *values, ctx.user_id, iso()))
        audit(c, org_id, ctx.user_id, "bank_question_saved", f"{values[0]} {values[1]} {values[2]} {values[3]}".strip())
        row = c.one(_SELECT + "WHERE q.id = ?", (question_id,))
    return _out(row, True)


def delete_question(db: Database, ctx: Ctx, question_id: str) -> None:
    org_id = require_school(ctx)
    with db.tx() as c:
        _need_editor(c, ctx)
        row = c.one("SELECT subject FROM bank_questions WHERE id = ? AND organization_id = ?", (question_id, org_id))
        if not row:
            raise not_found("That question was not found.")
        c.execute("DELETE FROM bank_questions WHERE id = ?", (question_id,))
        audit(c, org_id, ctx.user_id, "bank_question_deleted", row["subject"])


IMPORT_HELP = ("Columns: bank (school or exam), exam (WAEC, NECO, JAMB), subject, year, session, class or course, "
               "type (objective or theory), question, a, b, c, d, e, answer (a letter, or the model answer for theory), "
               "explanation, marks.")


def import_csv(db: Database, ctx: Ctx, raw: str, defaults: dict | None = None) -> dict:
    org_id = require_school(ctx)
    defaults = defaults or {}
    reader = csv.DictReader(io.StringIO(str(raw or "")[:3_000_000]))
    heads = {(h or "").strip().lower() for h in reader.fieldnames or []}
    if not {"subject", "question"} <= heads and not ({"question"} <= heads and defaults.get("subject")):
        raise bad_request("The first row must name the columns. " + IMPORT_HELP)
    added, skipped = 0, []
    with db.tx() as c:
        _need_editor(c, ctx)
        classes = {r["name"].lower(): r["id"] for r in c.query("SELECT id, name FROM school_classes WHERE organization_id = ?", (org_id,))}
        courses = {r["code"].replace(" ", "").lower(): r["id"] for r in c.query(
            "SELECT id, code FROM academic_courses WHERE organization_id = ?", (org_id,))}
        for n, raw_row in enumerate(reader, start=2):
            if n > 5001:
                break
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items()}
            kind = "theory" if (row.get("type") or "").lower().startswith("theory") else "mcq"
            options = [row.get(x, "") for x in "abcdef" if row.get(x, "")]
            if kind == "mcq" and not options:
                kind = "theory"
            data = {"bank": row.get("bank") or defaults.get("bank") or "school", "exam": row.get("exam") or defaults.get("exam", ""),
                    "subject": row.get("subject") or defaults.get("subject", ""), "year": row.get("year") or defaults.get("year", ""),
                    "session": row.get("session", ""), "kind": kind, "body": row.get("question", ""), "options": options,
                    "answer": row.get("answer", ""), "explanation": row.get("explanation", ""), "marks": row.get("marks") or 1,
                    "class_id": classes.get((row.get("class") or "").lower()) or defaults.get("class_id"),
                    "course_id": courses.get((row.get("course") or "").replace(" ", "").lower()) or defaults.get("course_id")}
            try:
                values = _clean(c, org_id, data)
            except Exception as exc:   # noqa: BLE001 - each row stands alone
                skipped.append({"row": n, "problem": getattr(exc, "detail", str(exc))})
                continue
            c.execute(f"INSERT INTO bank_questions (id, organization_id, {COLS}, created_by, created_at) "
                      f"VALUES (?, ?, {', '.join('?' * 13)}, ?, ?)", (new_id(), org_id, *values, ctx.user_id, iso()))
            added += 1
        audit(c, org_id, ctx.user_id, "bank_imported", f"{added} questions, {len(skipped)} skipped")
    return {"added": added, "skipped": skipped[:50]}


# ---------------------------------------------------------------- practice

def start_practice(db: Database, ctx: Ctx, data: dict) -> dict:
    """A student picks a bank, subject and (optionally) exam, year, session or course."""
    if ctx.role != "student":
        raise forbidden("Practice is for students.")
    org_id = require_school(ctx)
    try:
        count = max(1, min(MAX_PRACTICE, int(data.get("count") or 20)))
    except (TypeError, ValueError):
        count = 20
    with db.tx() as c:
        rows = _visible(c, ctx, _query(c, org_id, {k: data.get(k) for k in ("bank", "exam", "subject", "year", "course_id", "session")}))
        if not rows:
            raise not_found("No questions match that choice yet.")
        if data.get("shuffle", True):
            random.shuffle(rows)
        rows = sorted(rows[:count], key=lambda r: (r["kind"] != "mcq", r["year"], r["created_at"]))
        bits = [data.get("exam") or "", data.get("subject") or rows[0]["subject"], data.get("year") or ""]
        title = " ".join(b for b in bits if b) + " practice"
        attempt_id = new_id()
        c.execute("INSERT INTO practice_attempts (id, organization_id, student_id, title, question_ids_json, created_at) "
                  "VALUES (?, ?, ?, ?, ?, ?)", (attempt_id, org_id, ctx.user_id, title[:160], dumps([r["id"] for r in rows]), iso()))
    return {"id": attempt_id, "title": title, "questions": [_out(r, False) for r in rows]}


def _space(c: Conn, org_id: str, subject: str) -> str:
    """A hidden course per subject that holds practice tests, so the Basics pipeline can run on them."""
    code = "PREP-" + re.sub(r"[^A-Z0-9]", "", subject.upper())[:20]
    row = c.one("SELECT id FROM courses WHERE organization_id = ? AND code = ?", (org_id, code))
    if row:
        return row["id"]
    from app.core import security

    space_id = new_id()
    c.execute("INSERT INTO courses (id, organization_id, code, title, instructor_id, join_code, status, created_at) "
              "VALUES (?, ?, ?, ?, NULL, ?, 'Practice', ?)", (space_id, org_id, code, subject[:160], security.join_code("PREP"), iso()))
    return space_id


def submit_practice(db: Database, ctx: Ctx, attempt_id: str, answers: dict) -> dict:
    """Mark objective questions now, show model answers for theory, and queue the Basics."""
    if ctx.role != "student":
        raise forbidden("Practice is for students.")
    org_id = require_school(ctx)
    answers = {str(k): v for k, v in (answers or {}).items()}
    with db.tx() as c:
        att = c.one("SELECT * FROM practice_attempts WHERE id = ? AND student_id = ?", (attempt_id, ctx.user_id))
        if not att:
            raise not_found("That practice was not found.")
        if att["submitted_at"]:
            raise bad_request("You have already submitted this practice.")
        ids = loads(att["question_ids_json"], [])
        qs = {r["id"]: r for r in c.query(f"SELECT * FROM bank_questions WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))} if ids else {}
        review, score, max_score = [], 0.0, 0.0
        pipeline_qs, pipeline_answers = [], []
        for n, qid in enumerate(ids):
            q = qs.get(qid)
            if not q:
                continue
            given = answers.get(qid)
            options = loads(q["options_json"], [])
            if q["kind"] == "mcq":
                right = int(q["answer"])
                chosen = int(given) if str(given).isdigit() and int(given) < len(options) else None
                ok = chosen == right
                max_score += q["marks"]
                score += q["marks"] if ok else 0
                review.append({"id": qid, "kind": "mcq", "body": q["body"], "options": options, "chosen": chosen, "answer": right,
                               "correct": ok, "explanation": q["explanation"], "marks": q["marks"]})
                pipeline_qs.append({"t": "Multiple choice", "q": q["body"], "r": False, "options": options, "answer": right,
                                    "concept": q["subject"], "c": [["Correct option", str(q["marks"]).rstrip("0").rstrip(".")]]})
                pipeline_answers.append({"q": len(pipeline_qs) - 1, "text": "", "choice": chosen})
            else:
                typed = str(given or "")[:8000]
                review.append({"id": qid, "kind": "theory", "body": q["body"], "given": typed, "model": q["answer"],
                               "explanation": q["explanation"], "marks": q["marks"]})
                if typed.strip():
                    crit = ("Matches the model answer: " + q["answer"][:280]) if q["answer"] else "A complete, correct answer"
                    pipeline_qs.append({"t": "Theory", "q": q["body"], "r": False,
                                        "c": [[crit, str(q["marks"]).rstrip("0").rstrip(".")]]})
                    pipeline_answers.append({"q": len(pipeline_qs) - 1, "text": typed, "choice": None})
        sub_id = None
        if pipeline_answers and any(a["choice"] is not None or a["text"].strip() for a in pipeline_answers):
            subject = next(iter(qs.values()))["subject"]
            test_id, sub_id = new_id(), new_id()
            c.execute("INSERT INTO tests (id, organization_id, course_id, title, kind, status, created_by, questions_json, created_at) "
                      "VALUES (?, ?, ?, ?, 'Practice', 'Practice', ?, ?, ?)",
                      (test_id, org_id, _space(c, org_id, subject), att["title"], ctx.user_id, dumps(pipeline_qs), iso()))
            total = sum(float(x[1]) for q in pipeline_qs for x in q["c"])
            c.execute("INSERT INTO submissions (id, organization_id, test_id, student_id, status, max_score, answers_json, source, "
                      "submitted_at) VALUES (?, ?, ?, ?, 'processing', ?, ?, 'student', ?)",
                      (sub_id, org_id, test_id, ctx.user_id, total, dumps(pipeline_answers), iso()))
        c.execute("UPDATE practice_attempts SET answers_json = ?, score = ?, max_score = ?, review_json = ?, submission_id = ?, "
                  "submitted_at = ? WHERE id = ?", (dumps(answers), score, max_score, dumps(review), sub_id, iso(), attempt_id))
    if sub_id:
        jobs.enqueue(db, "submission", sub_id, org_id=org_id, max_attempts=12)
    return get_practice(db, ctx, attempt_id)


def _basics_state(c: Conn, sub_id: str | None) -> dict:
    if not sub_id:
        return {"status": "none"}
    sub = c.one("SELECT status, error FROM submissions WHERE id = ?", (sub_id,))
    sets = c.query("SELECT id, title FROM basics_sets WHERE submission_id = ?", (sub_id,))
    units = c.scalar("SELECT COUNT(*) FROM basics_set_units u JOIN basics_sets s ON s.id = u.set_id WHERE s.submission_id = ?", (sub_id,)) or 0
    if not sub:
        return {"status": "none"}
    if sub["status"] == "processing":
        return {"status": "processing"}
    if sub["status"] == "failed":
        return {"status": "failed", "error": "Basics could not be built for this practice."}
    return {"status": "ready", "set_id": sets[0]["id"] if sets else None, "units": units}


def get_practice(db: Database, ctx: Ctx, attempt_id: str) -> dict:
    with db.reader() as c:
        att = c.one("SELECT * FROM practice_attempts WHERE id = ? AND student_id = ? AND organization_id = ?",
                    (attempt_id, ctx.user_id, ctx.org_id))
        if not att:
            raise not_found("That practice was not found.")
        basics = _basics_state(c, att["submission_id"])
    review = loads(att["review_json"], [])
    return {"id": att["id"], "title": att["title"], "score": att["score"], "max_score": att["max_score"],
            "percent": round(100 * att["score"] / att["max_score"]) if att["max_score"] else None,
            "submitted_at": att["submitted_at"], "created_at": att["created_at"], "review": review,
            "theory": sum(1 for r in review if r["kind"] == "theory"), "basics": basics}


def my_practice(db: Database, ctx: Ctx) -> list[dict]:
    if ctx.role != "student":
        return []
    with db.reader() as c:
        rows = c.query("SELECT * FROM practice_attempts WHERE student_id = ? AND submitted_at IS NOT NULL "
                       "ORDER BY submitted_at DESC LIMIT 50", (ctx.user_id,))
        return [{"id": r["id"], "title": r["title"], "score": r["score"], "max_score": r["max_score"],
                 "percent": round(100 * r["score"] / r["max_score"]) if r["max_score"] else None,
                 "submitted_at": r["submitted_at"], "basics": _basics_state(c, r["submission_id"])} for r in rows]
