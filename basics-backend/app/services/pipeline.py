"""From a submission to a Basics.

For every question: read the work (typed, chosen, or transcribed from a photo),
diagnose it with the AI engine, and collect a Basics unit for each concept the
student missed plus the concept the whole question tests. The units become the
student's Basics for that test."""

import logging

from app.core import ratelimit
from app.core.db import Database, dumps, iso, loads, new_id
from app.engine import EngineError, get_engine
from app.engine.engine import UnitRequest
from app.engine.schemas import slug
from app.schemas.reasoning import StudentAttempt, StudentWorkStep
from app.services.attempts import parse_attempt_text
from app.services.diagnostic import diagnose_question
from app.services.engine_bridge import persist_unit, scope_for
from app.services.notifications import notify
from app.services import jobs, storage
from app.services.scripts import transcribe_bytes
from app.services.transcription_parser import parse_transcription

logger = logging.getLogger("basics.pipeline")
BUSY_RETRY = 45          # seconds before trying again after "the AI is busy" (answers so far are remembered)


def run_submission_job(db: Database, submission_id: str) -> None:
    """Background job. Temporary AI problems are retried later by the queue;
    anything else marks the submission failed (staff see Retry)."""
    try:
        _process(db, submission_id)
    except EngineError as exc:
        if exc.transient:
            raise jobs.RetryLater(str(exc), delay=BUSY_RETRY) from exc
        raise
    except RuntimeError as exc:
        cause = exc.__cause__
        if isinstance(cause, EngineError) and cause.transient:
            raise jobs.RetryLater(str(exc), delay=BUSY_RETRY) from exc
        raise


def fail_submission_job(db: Database, submission_id: str, message: str) -> None:
    db.execute(
        "UPDATE submissions SET status = 'failed', error = ? WHERE id = ? AND status = 'processing'",
        (_public_error(message), submission_id),
    )


def _public_error(message: str) -> str:
    text = str(message or "")
    if "HTTP" in text or "reach" in text or "AI server" in text or "busy" in text:
        return "The AI service could not be reached. Use Retry in a few minutes."
    if "could not be read" in text or "Transcription" in text:
        return "A page could not be read. Check the photo is clear and the right way up, then upload it again."
    return text[:300] or "Something went wrong. Use Retry."


def process_submission(db: Database, submission_id: str) -> None:
    """Run the whole pipeline now (used by the CLI and the seeder)."""
    try:
        _process(db, submission_id)
    except Exception as exc:
        logger.exception("Processing submission %s failed", submission_id)
        fail_submission_job(db, submission_id, str(getattr(exc, "detail", exc)))


def _steps_view(attempt: StudentAttempt, reasoning) -> list[dict]:
    by_step = {e.step_number: e for e in (reasoning.errors if reasoning else [])}
    out = []
    for step in attempt.steps:
        e = by_step.get(step.step_number)
        out.append({
            "number": step.step_number, "work": step.student_work,
            "valid": True if e is None else bool(e.valid),
            "error": None if e is None or e.valid else (e.error_description or e.error_type),
            "concept": None if e is None or e.valid else e.concept_involved,
        })
    return out


def _process(db: Database, submission_id: str) -> None:
    with db.reader() as c:
        sub = c.one("SELECT * FROM submissions WHERE id = ?", (submission_id,))
        if sub is None or sub["status"] != "processing":
            return
        test = c.one("SELECT t.*, co.code AS course_code, co.title AS course_title FROM tests t "
                     "JOIN courses co ON co.id = t.course_id WHERE t.id = ?", (sub["test_id"],))
        files = c.query("SELECT * FROM submission_files WHERE submission_id = ? ORDER BY page_no",
                        (submission_id,))

    engine = get_engine()
    org_id, student_id = sub["organization_id"], sub["student_id"]
    scope = scope_for(org_id, student_id)
    subject = test["course_title"] or test["course_code"]
    questions = loads(test["questions_json"], [])
    answers = {a["q"]: a for a in loads(sub["answers_json"], [])}
    pages = {f["question_no"] - 1: f for f in files}

    pool: dict[str, object] = {}
    exploded, report, transcripts = [], [], []
    mcq_marks, only_mcq = 0.0, True
    ai_marks = 0.0

    def add_unit(unit):
        key = slug(unit.concept)
        old = pool.get(key)
        if old is None or (old.mode != "failure" and unit.mode == "failure"):
            pool[key] = unit

    # Multiple choice: marked by code, diagnosed by the engine in one call.
    # The engine works out what each wrong option reveals (the misconception),
    # so the remediation targets the real mistake, not "question 3".
    choices: dict[int, dict] = {}
    for index, q in enumerate(questions):
        if q["t"] != "Multiple choice":
            continue
        choice = (answers.get(index) or {}).get("choice")
        valid = isinstance(choice, int) and 0 <= choice < len(q["options"])
        choices[index + 1] = {
            "number": index + 1, "question": q["q"], "options": q["options"],
            "right": q["options"][q["answer"]], "chosen": q["options"][choice] if valid else "(no answer)",
            "correct": choice == q["answer"], "hint": (q.get("concept") or "").strip(),
        }
    wanted = [c for c in choices.values() if not c["correct"] or engine.settings.mastery_on_correct]
    found = {}
    if wanted:
        try:
            found = engine.diagnose_choices(subject=subject, items=wanted)
        except EngineError as exc:
            if exc.transient:
                raise
            logger.warning("choice diagnosis failed: %s", exc)

    for index, q in enumerate(questions):
        number = index + 1

        # ---------------- multiple choice
        if q["t"] == "Multiple choice":
            info = choices[number]
            correct, picked, right = info["correct"], info["chosen"], info["right"]
            if correct:
                mcq_marks += sum(float(x[1]) for x in q["c"])
            d = found.get(number)
            concept = (d.question_concept if d else "") or info["hint"] or f"Key idea of question {number}"
            missed = (d.misconception if d else "") or concept
            why = (d.explanation if d else "") or ""

            try:
                if not correct:
                    unit = engine.build_unit(UnitRequest(
                        concept=missed, subject=subject, mode="failure", scope=scope, context=q["q"],
                        failure={"question_number": number, "student_work": picked,
                                 "error_description": (f"Chose \"{picked}\" but the correct answer is \"{right}\". " + why).strip()},
                        ctx_override=(f"In question {number} you chose \"{picked}\". The correct answer is \"{right}\". " + why).strip()))
                    add_unit(unit)
                elif engine.settings.mastery_on_correct and d is not None:
                    add_unit(engine.build_unit(UnitRequest(
                        concept=concept, subject=subject, mode="question", scope=scope, context=q["q"],
                        ctx_override=f"Question {number} tests {concept}. You answered it correctly.")))
            except EngineError as exc:
                if exc.transient:
                    raise
                raise RuntimeError(f"Question {number}: {exc}") from exc

            report.append({"number": number, "type": q["t"], "question": q["q"], "kind": "choice",
                           "correct": correct, "chosen": picked, "right": right if not correct else None,
                           "steps": [], "failures": [] if correct else [{"name": missed, "type": "concept", "reason": why or f"Chose \"{picked}\"."}],
                           "concept": concept})
            continue

        only_mcq = False

        # ---------------- written: typed text, or a photographed page
        typed = (answers.get(index) or {}).get("text", "").strip()
        if typed:
            attempt = parse_attempt_text(typed)
        elif index in pages:
            try:
                image = storage.read(db, pages[index])
            except FileNotFoundError as exc:
                raise RuntimeError(f"Question {number}: the photo of this page is missing. Upload it again.") from exc
            raw = transcribe_bytes(image, q, number)
            transcripts.append(f"--- Page {pages[index]['page_no']} ---\n{raw.strip()}")
            try:
                script = parse_transcription(raw)
            except ValueError as exc:
                raise RuntimeError(f"Question {number}: the page could not be read ({exc}).") from exc
            attempt = StudentAttempt(
                steps=[StudentWorkStep(step_number=s.step_number, student_work=s.student_work, interpretation="")
                       for s in script.steps],
                final_answer=script.final_answer, attempted=True)
        else:
            report.append({"number": number, "type": q["t"], "question": q["q"], "kind": "written",
                           "correct": None, "steps": [], "failures": [], "skipped": True})
            continue

        try:
            diagnosis = diagnose_question(
                question_number=number, question_text=q["q"], student_attempt=attempt,
                subject=subject, engine=engine, scope=scope)
        except EngineError as exc:
            if exc.transient:
                raise
            raise RuntimeError(f"Question {number}: {exc}") from exc

        for public in diagnosis.component_basics + ([diagnosis.question_basics] if diagnosis.question_basics else []):
            full = engine.get_unit(public.unit_id)
            if full is not None:
                add_unit(full)

        if diagnosis.exploded_view is not None:
            exploded.append({"number": number, "question": q["q"], "map": diagnosis.exploded_view.model_dump()})

        # Suggested marks against the teacher's marking guide (the teacher confirms).
        marks = None
        if q.get("c"):
            answer_text = "\n".join(f"Step {st.step_number}: {st.student_work}" for st in attempt.steps)
            if attempt.final_answer:
                answer_text += f"\nFinal answer: {attempt.final_answer}"
            try:
                results = engine.mark_written(subject=subject, question=q["q"], criteria=q["c"], answer=answer_text)
                marks = [{"met": bool(r.met), "comment": r.comment} for r in results]
                ai_marks += sum(float(c[1]) for c, m in zip(q["c"], marks) if m["met"])
            except EngineError as exc:
                if exc.transient:
                    raise
                logger.warning("Question %s: suggested marking failed: %s", number, exc)

        report.append({
            "number": number, "type": q["t"], "question": q["q"], "kind": "written", "marks": marks,
            "correct": diagnosis.correct, "final_answer": attempt.final_answer,
            "first_invalid_step": diagnosis.reasoning_analysis.first_invalid_step if diagnosis.reasoning_analysis else None,
            "steps": _steps_view(attempt, diagnosis.reasoning_analysis),
            "failures": [{"name": f.name, "type": f.type, "reason": f.reason} for f in diagnosis.component_failures],
            "concept": diagnosis.question_concept.name if diagnosis.question_concept else None,
        })

    units = list(pool.values())
    auto_graded = only_mcq and bool(questions)
    set_id = new_id()

    with db.tx() as c:
        still = c.one("SELECT status FROM submissions WHERE id = ?", (submission_id,))
        if still is None or still["status"] != "processing":
            return   # deleted or re-uploaded meanwhile

        for unit in units:
            persist_unit(c, unit, org_id=org_id, owner_id=student_id)

        c.execute("DELETE FROM basics_sets WHERE submission_id = ?", (submission_id,))
        if units:
            c.execute(
                "INSERT INTO basics_sets (id, organization_id, owner_id, submission_id, course_id, title, "
                "exploded_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (set_id, org_id, student_id, submission_id, test["course_id"], test["title"],
                 dumps(exploded), iso()))
            for position, unit in enumerate(units):
                c.execute(
                    "INSERT INTO basics_set_units (set_id, unit_id, position, role) VALUES (?, ?, ?, ?)",
                    (set_id, unit.unit_id, position, "component" if unit.mode == "failure" else "question"))

        c.execute(
            "UPDATE submissions SET status = ?, score = ?, transcription = ?, diagnosis_json = ?, error = NULL, "
            "graded_at = ? WHERE id = ?",
            ("Graded" if auto_graded else "Ungraded", mcq_marks if auto_graded else None,
             "\n\n".join(transcripts) or None, dumps({"questions": report, "auto_marks": mcq_marks, "suggested_marks": mcq_marks + ai_marks}),
             iso() if auto_graded else None, submission_id))

        if units:
            notify(c, org_id=org_id, user_id=student_id, kind="basics",
                   title=f"Basics ready: {test['title']}",
                   body=f"Your Basics has {len(units)} concept{'s' if len(units) != 1 else ''} to work through.")
        if auto_graded:
            notify(c, org_id=org_id, user_id=student_id, kind="grade",
                   title=f"{test['title']} graded", body="This quiz was marked automatically.")

    try:
        ratelimit.record_ai(db, org_id, student_id, max(1, len(questions)))
    except Exception:
        logger.exception("could not record AI usage")
