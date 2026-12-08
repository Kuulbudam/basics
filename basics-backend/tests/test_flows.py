"""The product flows, end to end through the services (the same functions the API calls)."""

import json

import pytest

from app.core.errors import AppError
from app.engine import BasicsEngine, set_engine
from app.engine.providers.mock import MockProvider
from app.engine.settings import EngineSettings
from app.services import (
    assessments, basics, bootstrap, courses, notes, notifications, people, pipeline,
)

from tests.helpers import NOTE_TEXT, PASSWORD, ctx_of, fresh, image_bytes, make_rogue, make_school

VELOCITY = "A car travels 100 m in 20 s. Calculate its velocity."


def restart_engine():
    """Simulates a server restart: the in-memory engine cache is gone."""
    set_engine(BasicsEngine(provider=MockProvider(), settings=EngineSettings(provider="mock")))


def err(call, status):
    with pytest.raises(AppError) as info:
        call()
    assert info.value.status == status, info.value.detail
    return info.value


# ----------------------------------------------------------------- notes and the thread

def test_lesson_basics_are_generated_with_an_exploded_view():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")

    note = notes.get_note(db, w["teacher"], w["note"]["id"])

    assert note["basics_status"] == "ready" and note["map"]["anchor"]
    names = [c["name"] for c in note["concepts"]]
    assert "Skull" in names and "Cranium" in names and all(c["unit_id"] for c in note["concepts"])
    assert note["concepts"][0]["is_anchor"] and note["map"]["highlights"]
    assert all(h["phrase"] in NOTE_TEXT for h in note["map"]["highlights"])


def test_students_see_only_published_notes_of_their_courses():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    draft = notes.create_note(db, w["teacher"], title="Draft lesson", body=NOTE_TEXT, course_id=w["course"]["id"])
    outsider = None
    with db.tx() as c:
        from app.services.auth import insert_user
        insert_user(c, org_id=w["org"], role="student", name="Cy", email="cy@alpha.edu", password=PASSWORD,
                    level="100", department="Anatomy", matric="A/9")
    outsider = ctx_of(db, "cy@alpha.edu")                       # same school, not in the course

    assert [n["title"] for n in notes.list_notes(db, w["ann"])] == ["The Skull"]
    assert notes.list_notes(db, outsider) == []
    err(lambda: notes.get_note(db, w["ann"], draft["id"]), 404)
    err(lambda: notes.get_note(db, outsider, w["note"]["id"]), 404)

    notes.update_note(db, w["teacher"], draft["id"], status="published")
    assert {n["title"] for n in notes.list_notes(db, w["ann"])} == {"The Skull", "Draft lesson"}
    assert any("Draft lesson" in n["title"] for n in notifications.list_notifications(db, w["ann"]))


def test_the_thread_runs_the_engine_again_for_every_concept_and_survives_a_restart():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    note_id = w["note"]["id"]

    first = notes.open_thread(db, w["ann"], note_id, "Cranium", ["Skull"])
    assert first["ui"]["n"] == "Cranium" and first["ui"]["up"] == "Skull"
    assert first["ui"]["kids"] == ["sutures", "foramen-magnum"]

    restart_engine()                                            # the engine forgets everything...

    deeper = notes.open_thread(db, w["ann"], note_id, "Sutures", ["Skull", "Cranium"])   # ...the app does not
    assert deeper["ui"]["up"] == "Cranium"
    assert deeper["unit"]["trail"] == ["Skull", "Cranium", "Sutures"]

    unknown = notes.open_thread(db, w["ann"], note_id, "Fibrous tissue", ["Skull", "Cranium", "Sutures"])
    assert unknown["ui"]["up"] == "Sutures"                     # a concept the map did not know yet
    saved = db.scalar("SELECT COUNT(*) FROM basics_units WHERE note_id = ? AND concept = 'Fibrous tissue'", (note_id,))
    assert saved == 1


def test_editing_the_text_clears_the_old_basics_and_it_can_be_regenerated():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    note_id = w["note"]["id"]

    notes.update_note(db, w["teacher"], note_id, title="Renamed")
    assert notes.get_note(db, w["teacher"], note_id)["basics_status"] == "ready"      # title only: keep

    notes.update_note(db, w["teacher"], note_id, body=NOTE_TEXT + " The sphenoid bone sits at the base.")
    changed = notes.get_note(db, w["teacher"], note_id)
    assert changed["basics_status"] == "none" and changed["map"] is None
    assert db.scalar("SELECT COUNT(*) FROM basics_units WHERE note_id = ?", (note_id,)) == 0

    assert notes.generate_basics(db, w["teacher"], note_id)["basics_status"] == "ready"
    err(lambda: notes.update_note(db, w["teacher"], note_id, body="too short"), 400)


def test_note_comments_likes_and_lesson_progress():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    nid = w["note"]["id"]

    comments = notes.add_comment(db, w["ann"], nid, "Why are sutures fixed?")
    notes.add_comment(db, w["ben"], nid, "Great lesson")
    cid = comments[0]["id"]

    liked = notes.toggle_like(db, w["ben"], nid, cid)
    assert [c for c in liked if c["id"] == cid][0]["likes"] == 1 and [c for c in liked if c["id"] == cid][0]["liked"]
    assert notes.toggle_like(db, w["ben"], nid, cid)[1]["likes"] in (0, 1)
    err(lambda: notes.add_comment(db, w["ann"], nid, "  "), 400)

    assert notes.set_lesson_done(db, w["ann"], nid, True)
    detail = notes.get_note(db, w["ann"], nid)
    assert detail["lesson_done"] and detail["timeline"][0]["done"] and detail["timeline"][0]["current"]
    assert not notes.get_note(db, w["ben"], nid)["lesson_done"]
    err(lambda: notes.set_lesson_done(db, w["teacher"], nid, True), 403)


# ----------------------------------------------------------------- basics: phases and mastery

def test_phases_unlock_in_order_and_mastery_is_graded_with_the_hidden_key():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    cranium = notes.open_thread(db, w["ann"], w["note"]["id"], "Cranium", ["Skull"])["unit"]["unit_id"]

    err(lambda: basics.complete_phase(db, w["ann"], cranium, 2), 409)
    for phase in (1, 2, 3):
        assert basics.complete_phase(db, w["ann"], cranium, phase)["phases_done"] == phase
    assert basics.complete_phase(db, w["ann"], cranium, 1)["phases_done"] == 3          # never goes backwards
    err(lambda: basics.complete_phase(db, w["ann"], cranium, 4), 400)

    weak = basics.grade(db, w["ann"], cranium, "I am not sure about this at all, sorry")
    assert weak["grade"]["mastered"] is False and not weak["progress"]["mastered"]

    restart_engine()                                              # grading must work after a restart

    strong = basics.grade(db, w["ann"], cranium, (
        "The helmet needs curved plates joined together. Curvature spreads impact force over a wide area, "
        "and joined plates share force like the cranium protecting the brain."))
    assert strong["grade"]["mastered"] and strong["grade"]["score"] == 1.0
    assert strong["progress"]["mastered"] and strong["progress"]["attempts"] == 2
    assert db.scalar("SELECT COUNT(*) FROM mastery_attempts WHERE user_id = ?", (w["ann"].user_id,)) == 2

    err(lambda: basics.grade(db, w["ann"], cranium, "   "), 400)
    err(lambda: basics.grade(db, w["teacher"], cranium, "teachers do not take mastery checks"), 403)
    err(lambda: basics.grade(db, w["ann"], cranium, "x" * 7000), 400)


def test_basics_flows_list_progress_per_concept():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    flow = [f for f in basics.list_flows(db, w["ann"]) if f["kind"] == "note"][0]

    assert flow["status"] == "ready" and flow["percent"] == 0 and flow["concepts"][0]["role"] == "anchor"

    uid = flow["concepts"][0]["unit_id"]
    for p in (1, 2, 3):
        basics.complete_phase(db, w["ann"], uid, p)

    flow = [f for f in basics.list_flows(db, w["ann"]) if f["kind"] == "note"][0]
    assert flow["concepts"][0]["phases_done"] == 3 and 0 < flow["percent"] < 100


# ----------------------------------------------------------------- tests and submissions

def _written_test(db, w, status="Published"):
    return assessments.save_test(
        db, w["teacher"], course_id=w["course"]["id"], title="Theory 1", kind="Test", status=status,
        questions=[{"t": "Calculation", "q": VELOCITY, "r": True,
                    "c": [["Formula", "1"], ["Substitution", "1"], ["Answer", "1"]]},
                   {"t": "Theory", "q": "Why do units matter?", "c": [["Key idea", "2"]]}])


def test_building_tests_is_validated_and_students_never_see_answers():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    c = w["course"]["id"]
    bad = lambda qs, status=400: err(lambda: assessments.save_test(db, w["teacher"], course_id=c, title="T", questions=qs), status)

    bad([])
    bad([{"t": "Theory", "q": "", "c": [["a", "1"]]}])
    bad([{"t": "Theory", "q": "q", "c": []}])
    bad([{"t": "Theory", "q": "q", "c": [["a", "x"]]}])
    bad([{"t": "Multiple choice", "q": "q", "options": ["only one"], "answer": 0}])
    bad([{"t": "Multiple choice", "q": "q", "options": ["a", "b"], "answer": 5}])
    bad([{"t": "Essay", "q": "q", "c": [["a", "1"]]}])

    drafted = _written_test(db, w, "Draft")
    assert drafted["marks"] == 5 and drafted["question_count"] == 2
    assert drafted["id"] not in [t["id"] for t in assessments.list_tests(db, w["ann"])]       # drafts are private

    assessments.set_test_status(db, w["teacher"], drafted["id"], "Published")
    mine = [t for t in assessments.list_tests(db, w["ann"]) if t["id"] == drafted["id"]][0]
    assert "c" in mine["questions"][0] and mine["questions"][0]["marks"] == 3
    assert any("Theory 1" in n["title"] for n in notifications.list_notifications(db, w["ann"]))


def test_a_multiple_choice_quiz_is_graded_instantly_and_builds_a_basics():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")

    sub = assessments.submit_answers(db, w["ann"], w["quiz"]["id"], [{"q": 0, "choice": 0}])   # wrong
    done = assessments.get_submission(db, w["ann"], sub["id"])

    assert done["status"] == "Graded" and done["score"] == 0 and done["score_label"] == "0/1"
    q = done["diagnosis"]["questions"][0]
    assert q["correct"] is False and q["chosen"] == "Heart" and q["right"] == "Brain"
    assert q["failures"][0]["name"] == "Cranium" and "Heart" in q["failures"][0]["reason"]   # diagnosed, not "question 1"

    flow = [f for f in basics.list_flows(db, w["ann"]) if f["kind"] == "test"][0]
    assert flow["title"] == "Skull quiz" and flow["concepts"][0]["name"] == "Cranium"
    unit = basics.get_unit(db, w["ann"], flow["concepts"][0]["unit_id"])
    assert unit["unit"]["mode"] == "failure" and "Heart" in unit["unit"]["ctx"]
    assert any(n["title"] == "Basics ready: Skull quiz" for n in notifications.list_notifications(db, w["ann"]))

    right = assessments.submit_answers(db, w["ben"], w["quiz"]["id"], [{"q": 0, "choice": 1}])
    assert right["score"] == 1 and right["status"] == "Graded"
    ben_flow = [f for f in basics.list_flows(db, w["ben"]) if f["kind"] == "test"][0]
    assert basics.get_unit(db, w["ben"], ben_flow["concepts"][0]["unit_id"])["unit"]["mode"] == "question"   # mastery even when correct

    err(lambda: assessments.submit_answers(db, w["ann"], w["quiz"]["id"], [{"q": 0, "choice": 1}]), 409)


def test_typed_written_answers_are_diagnosed_step_by_step():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    test = _written_test(db, w)

    sub = assessments.submit_answers(db, w["ann"], test["id"], [
        {"q": 0, "text": "v = 100 * 20\nv = 2000 m/s"}, {"q": 1, "text": "Units say what a number measures."}])
    got = assessments.get_submission(db, w["teacher"], sub["id"])

    assert got["status"] == "Ungraded" and got["score"] is None
    q1 = got["diagnosis"]["questions"][0]
    assert q1["correct"] is False and q1["first_invalid_step"] == 1
    assert q1["failures"][0]["name"] == "Velocity" and q1["steps"][0]["valid"] is False
    assert got["diagnosis"]["questions"][1]["correct"] is True
    assert all(isinstance(q.get("marks"), list) for q in got["diagnosis"]["questions"])   # suggested marks per guide point
    assert "suggested_marks" in got["diagnosis"]

    flow = [f for f in basics.list_flows(db, w["ann"]) if f["kind"] == "test"][0]
    assert flow["concepts"][0]["role"] == "component" and len(flow["exploded"]) >= 1
    assert flow["exploded"][0]["map"]["anchor"] == "velocity"

    graded = assessments.grade_submission(db, w["teacher"], sub["id"], 0.6, "Check your formula.")
    assert graded["status"] == "Graded" and graded["score"] == 3.0 and graded["feedback"] == "Check your formula."
    err(lambda: assessments.grade_submission(db, w["teacher"], sub["id"], 1.5), 400)
    assert any("graded" in n["title"] for n in notifications.list_notifications(db, w["ann"]))


def test_instructor_uploads_photos_of_a_paper_script_and_failures_can_be_retried():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    test = _written_test(db, w)
    pages = [("page1.jpg", image_bytes("JPEG")), ("page2.png", image_bytes("PNG"))]
    # a file that only claims to be a photo is refused
    err(lambda: assessments.upload_scripts(db, w["teacher"], test["id"], w["ann"].user_id,
                                           [("page1.jpg", b"\xff\xd8fake-jpeg")]), 400)

    err(lambda: assessments.upload_scripts(db, w["teacher"], test["id"], w["ann"].user_id, [("notes.pdf", b"%PDF")]), 400)
    err(lambda: assessments.upload_scripts(db, w["teacher"], test["id"], w["ann"].user_id, []), 400)
    err(lambda: assessments.upload_scripts(db, w["ann"], test["id"], w["ann"].user_id, pages), 403)

    sub = assessments.upload_scripts(db, w["teacher"], test["id"], w["ann"].user_id, pages)
    got = assessments.get_submission(db, w["teacher"], sub["id"])

    assert got["source"] == "instructor_upload" and got["status"] == "Ungraded"
    assert "--- Page 1 ---" in got["transcription"] and VELOCITY in got["transcription"]
    assert got["diagnosis"]["questions"][0]["failures"][0]["name"] == "Velocity"
    assert assessments.get_submission(db, w["ann"], sub["id"])["transcription"] is None     # students never see it

    # uploading again replaces the earlier script
    again = assessments.upload_scripts(db, w["teacher"], test["id"], w["ann"].user_id, pages[:1])
    assert db.scalar("SELECT COUNT(*) FROM submissions WHERE student_id = ?", (w["ann"].user_id,)) == 1
    assert again["id"] != sub["id"]

    # a failure is reported, not hidden, and can be retried
    boom = {"on": True}
    real = pipeline.transcribe_bytes

    def flaky(image, question, number):
        if boom["on"]:
            raise RuntimeError("The vision model is not running.")
        return real(image, question, number)

    pipeline.transcribe_bytes = flaky
    try:
        failed = assessments.upload_scripts(db, w["teacher"], test["id"], w["ben"].user_id, pages)
        assert assessments.get_submission(db, w["teacher"], failed["id"])["status"] == "failed"
        assert "vision model" in assessments.get_submission(db, w["teacher"], failed["id"])["error"]
        boom["on"] = False
        assert assessments.retry_submission(db, w["teacher"], failed["id"])["status"] == "Ungraded"
    finally:
        pipeline.transcribe_bytes = real

    err(lambda: assessments.retry_submission(db, w["teacher"], failed["id"]), 409)


def test_interrupted_work_is_picked_up_again_after_a_restart():
    from app.services import jobs, maintenance

    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    sub = assessments.submit_answers(db, w["ann"], w["quiz"]["id"], [{"q": 0, "choice": 1}])

    # Simulate a crash mid-way: the submission is processing and its job holds an expired lease.
    db.execute("UPDATE submissions SET status = 'processing', score = NULL WHERE id = ?", (sub["id"],))
    db.execute("UPDATE jobs SET status = 'running', locked_until = '2000-01-01T00:00:00Z' WHERE ref_id = ?",
               (sub["id"],))

    assert jobs.requeue_expired(db) == 1
    while jobs.run_one(db, "test"):
        pass
    assert assessments.get_submission(db, w["teacher"], sub["id"])["status"] == "Graded"

    # Work marked processing whose job vanished entirely is found by housekeeping.
    db.execute("UPDATE submissions SET status = 'processing', submitted_at = '2000-01-01T00:00:00Z' WHERE id = ?",
               (sub["id"],))
    db.execute("DELETE FROM jobs")
    maintenance.run(db, force=True)
    assert assessments.get_submission(db, w["teacher"], sub["id"])["status"] == "Graded"


# ----------------------------------------------------------------- people, courses, notifications

def test_admin_creates_people_with_temporary_passwords_and_matric_numbers():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")

    made = people.create_person(db, w["admin"], name="Dayo Ola", email="dayo@alpha.edu", role="student",
                                level="200", department="Physics")
    assert made["user"]["matric"].startswith("ALP/PHY/") and len(made["temporary_password"]) == 14
    assert ctx_of(db, "dayo@alpha.edu").role == "student"

    err(lambda: people.create_person(db, w["admin"], name="Dup", email="dayo@alpha.edu", role="student", level="100", department="X"), 409)
    err(lambda: people.create_person(db, w["admin"], name="Bad", email="nope", role="student", level="100", department="X"), 400)
    err(lambda: people.create_person(db, w["admin"], name="Lvl", email="l@alpha.edu", role="student", level="900", department="X"), 400)
    err(lambda: people.create_person(db, w["admin"], name="Rg", email="r@alpha.edu", role="rogue"), 400)

    from app.services import auth
    assert auth.login(db, "dayo@alpha.edu", made["temporary_password"])["needs_code"]


def test_csv_import_reports_bad_rows_and_respects_the_licence():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    csv_text = ("name,email,level,department\nAda One,ada1@alpha.edu,100,Law\nBad Row,not-an-email,100,Law\n"
                "Ada One,ada1@alpha.edu,100,Law\nAda Two,ada2@alpha.edu,200,Law\n")

    result = people.import_students(db, w["admin"], people.parse_students_csv(csv_text))

    assert [c["email"] for c in result["created"]] == ["ada1@alpha.edu", "ada2@alpha.edu"]
    assert [s["row"] for s in result["skipped"]] == [3, 4]
    err(lambda: people.parse_students_csv("name,email\nx,y"), 400)

    db.execute("UPDATE organizations SET licence_limit = 4 WHERE id = ?", (w["org"],))
    limited = people.import_students(db, w["admin"], [{"name": "Z", "email": "z@alpha.edu", "level": "100", "department": "Law"}])
    assert "licence" in limited["skipped"][0]["problem"]
    assert people.licence(db, w["admin"]) == {"used": 4, "limit": 4}


def test_courses_students_join_with_a_code_and_instructors_see_their_own_students():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    with db.tx() as c:
        from app.services.auth import insert_user
        insert_user(c, org_id=w["org"], role="student", name="Cy", email="cy@alpha.edu", password=PASSWORD,
                    level="100", department="Anatomy", matric="A/9")
    cy = ctx_of(db, "cy@alpha.edu")

    assert courses.list_courses(db, cy) == []
    joined = courses.join_course(db, cy, w["course"]["join_code"].lower())
    assert joined["code"] == "ANA 101"
    err(lambda: courses.join_course(db, cy, w["course"]["join_code"]), 409)
    err(lambda: courses.join_course(db, cy, "WRONG-CODE"), 404)

    assert {p["name"] for p in people.list_people(db, w["teacher"])} == {"Ann alpha", "Ben alpha", "Cy"}

    saved = courses.save_course(db, w["admin"], code="ana 102", title="Physiology", instructor_name="teacher alpha",
                                lessons_total=12, schedule=[["Tue", "10:00", "Lab"], ["Xyz", "99", ""]])
    assert saved["code"] == "ANA 102" and saved["schedule"] == [["Tue", "10:00", "Lab"]]
    assert saved["instructor_id"] == w["teacher"].user_id
    err(lambda: courses.save_course(db, w["admin"], code="ANA 102", title="Dup"), 409)
    courses.delete_course(db, w["admin"], saved["id"])
    assert saved["id"] not in [c["id"] for c in courses.list_courses(db, w["admin"])]


def test_announcements_notify_the_right_students_only():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")

    out = notifications.create_announcement(db, w["teacher"], course_ids=[w["course"]["id"]], title="Quiz moved", body="Now on Friday.")

    assert out["sent_to"] == 2
    assert notifications.list_announcements(db, w["ann"])[0]["title"] == "Quiz moved"
    assert notifications.list_notifications(db, w["ann"])[0]["unread"]
    assert notifications.mark_all_read(db, w["ann"]) >= 1
    assert not any(n["unread"] for n in notifications.list_notifications(db, w["ann"]))
    err(lambda: notifications.create_announcement(db, w["teacher"], course_ids=[], title=" ", body="x"), 400)


# ----------------------------------------------------------------- the bootstrap payloads

def test_bootstrap_gives_each_role_what_its_screens_need():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    rogue = make_rogue(db)
    notes.create_note(db, rogue, title="Biology", body=NOTE_TEXT, subject="Biology", generate=True)
    assessments.submit_answers(db, w["ann"], w["quiz"]["id"], [{"q": 0, "choice": 0}])

    student = bootstrap.bootstrap(db, w["ann"])
    assert {"me", "school", "courses", "tests", "submissions", "notes", "flows", "dashboard", "notifications"} <= set(student)
    assert student["courses"][0]["completion"] == 0 and student["courses"][0]["schedule"]
    assert student["dashboard"]["concepts_mastered"] == 0 and student["me"]["organization"]["name"] == "Alpha School"

    teacher = bootstrap.bootstrap(db, w["teacher"])
    assert {"people", "analytics", "stats", "enrolments"} <= set(teacher)
    assert teacher["stats"]["students"] == 2 and w["ann"].user_id in teacher["analytics"]
    assert teacher["analytics"][w["ann"].user_id]["m"][0][0] == "Cranium"

    admin = bootstrap.bootstrap(db, w["admin"])
    assert admin["stats"]["students"] == 2 and admin["stats"]["courses"] == 1 and len(admin["instructors"]) == 1
    assert admin["school"]["licence"]["used"] == 2

    rb = bootstrap.bootstrap(db, rogue)
    assert "school" not in rb and rb["notes"][0]["title"] == "Biology" and rb["flows"][0]["kind"] == "note"


def test_an_idle_worker_wakes_when_a_delayed_retry_is_due():
    from app.core.db import in_seconds
    from app.services import jobs

    db = fresh()
    worker = jobs.Worker(db, threads=1, poll_seconds=3600)
    assert worker._until_next(3600) == 3600                      # nothing waiting: long sleep
    db.execute(
        "INSERT INTO jobs (id, kind, ref_id, status, attempts, max_attempts, run_after, created_at, updated_at) "
        "VALUES ('j1', 'submission', 'x', 'queued', 1, 5, ?, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')",
        (in_seconds(20),))
    assert 1 <= worker._until_next(3600) <= 22                   # wakes for the retry


def test_a_lesson_is_ready_after_the_first_concepts_and_the_rest_follow():
    from app.engine.engine import EngineError
    from app.services import jobs

    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    teacher = w["teacher"]

    real_prebuild, real_build = notes.PREBUILD, notes.get_engine().build_unit
    notes.PREBUILD = 2
    calls = {"n": 0}

    def busy_after_two(request):
        calls["n"] += 1
        if calls["n"] > 1:
            raise EngineError("AI server returned HTTP 429", kind="provider", transient=True)
        return real_build(request)

    try:
        note = notes.create_note(db, teacher, title="Velocity", body=NOTE_TEXT.replace("skull", "bones"),
                                 course_id=w["course"]["id"], subject="Anatomy", status="published", generate=False)
        jobs.set_inline(False)
        notes.generate_basics(db, teacher, note["id"])
        assert jobs.run_one(db, "t")                                   # map + first two concepts
        ready = notes.get_note(db, teacher, note["id"])
        assert ready["basics_status"] == "ready"
        assert sum(1 for c in ready["concepts"] if c["unit_id"]) == 2   # usable now

        notes.get_engine().build_unit = busy_after_two                 # the AI is rate-limited
        assert jobs.run_one(db, "t")
        mine = "SELECT status FROM jobs WHERE kind = 'note_warm' AND ref_id = ?"
        assert db.scalar(mine, (note["id"],)) == "queued"             # paused, not failed

        notes.get_engine().build_unit = real_build                     # quota back: it finishes
        db.execute("UPDATE jobs SET run_after = '2000-01-01T00:00:00Z' WHERE kind = 'note_warm' AND ref_id = ?",
                   (note["id"],))
        assert jobs.run_one(db, "t")
        done = notes.get_note(db, teacher, note["id"])
        assert all(c["unit_id"] for c in done["concepts"])
    finally:
        notes.PREBUILD = real_prebuild
        notes.get_engine().build_unit = real_build
        jobs.set_inline(True)


def test_a_wrong_option_is_diagnosed_without_a_teacher_concept():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    quiz = assessments.save_test(
        db, w["teacher"], course_id=w["course"]["id"], title="Units quiz", kind="Quiz", status="Published",
        questions=[{"t": "Multiple choice", "q": "Which unit measures force?", "options": ["Joule", "Newton"], "answer": 1}])
    sub = assessments.submit_answers(db, w["ann"], quiz["id"], [{"q": 0, "choice": 0}])
    q = assessments.get_submission(db, w["ann"], sub["id"])["diagnosis"]["questions"][0]
    assert q["failures"] and "question 1" not in q["failures"][0]["name"].lower()


def test_a_blank_criterion_name_with_marks_becomes_a_whole_answer_point():
    qs = assessments.clean_questions([{"t": "Theory", "q": "Explain inertia.", "c": [["", "4"]]}])
    assert qs[0]["c"] == [["Correct, complete answer", "4"]]


def test_a_student_photographs_a_written_answer_and_gets_editable_text():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    test = _written_test(db, w)
    got = assessments.read_answer_photos(db, w["ann"], test["id"], 0, [("page.jpg", image_bytes())])
    assert "v = 100" in got["text"] and "\n" in got["text"]          # one step per line, ready to edit
    err(lambda: assessments.read_answer_photos(db, w["ann"], test["id"], 0, [("notes.txt", b"hi")]), 400)
    err(lambda: assessments.read_answer_photos(db, w["teacher"], test["id"], 0, [("page.jpg", image_bytes())]), 403)
    assessments.submit_answers(db, w["ann"], test["id"], [{"q": 0, "text": got["text"]}])
    err(lambda: assessments.read_answer_photos(db, w["ann"], test["id"], 0, [("page.jpg", image_bytes())]), 409)


def test_lesson_basics_are_built_once_and_shared_by_the_whole_class():
    from app.engine import get_engine

    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    nid = w["note"]["id"]
    assert notes.get_note(db, w["ann"], nid)["basics_status"] == "ready"
    built = db.scalar("SELECT COUNT(*) FROM basics_units WHERE note_id = ?", (nid,))
    assert built == len(notes.get_note(db, w["ann"], nid)["map"]["nodes"])   # every concept, saved with the note

    engine, calls = get_engine(), []
    real = engine.provider.complete
    engine.provider.complete = lambda req: calls.append(req.task) or real(req)
    engine.units._items.clear()                       # a fresh server: only the database remembers
    a = notes.open_thread(db, w["ann"], nid, "Cranium", ["Skull"])["unit"]["unit_id"]
    b = notes.open_thread(db, w["ben"], nid, "Cranium", ["Skull"])["unit"]["unit_id"]
    assert a == b and calls == []                     # nobody waits for the AI again
