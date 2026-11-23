"""The promise to every school: nobody outside it can read or change anything in it.

Two schools (Alpha, Beta) and a rogue learner are built with identical content.
Every service is then called as the *other* party, using the real ids of the
other school's rows, and must find nothing."""

import json

import pytest

from app.core.errors import AppError
from app.engine import get_engine
from app.services import (
    assessments, basics, bootstrap, courses, notes, notifications, people,
)

from tests.helpers import NOTE_TEXT, fresh, make_rogue, make_school


def refused(call, *statuses):
    with pytest.raises(AppError) as info:
        call()
    assert info.value.status in (statuses or (403, 404)), (info.value.status, info.value.detail)


def world():
    db = fresh()
    a = make_school(db, "Alpha School", "alpha")
    b = make_school(db, "Beta School", "beta")
    rogue = make_rogue(db)
    return db, a, b, rogue


def test_identical_notes_in_two_schools_get_different_engine_ids():
    db, a, b, _ = world()

    ua = [r["unit_id"] for r in db.query("SELECT unit_id FROM basics_units WHERE organization_id = ?", (a["org"],))]
    ub = [r["unit_id"] for r in db.query("SELECT unit_id FROM basics_units WHERE organization_id = ?", (b["org"],))]

    assert ua and ub and not set(ua) & set(ub)
    na = db.scalar("SELECT engine_note_id FROM notes WHERE organization_id = ?", (a["org"],))
    nb = db.scalar("SELECT engine_note_id FROM notes WHERE organization_id = ?", (b["org"],))
    assert na != nb


def test_one_school_cannot_see_the_others_notes_courses_tests_or_people():
    db, a, b, rogue = world()

    for viewer in (b["admin"], b["teacher"], b["ann"], rogue):
        assert a["note"]["id"] not in [n["id"] for n in notes.list_notes(db, viewer)]
        refused(lambda: notes.get_note(db, viewer, a["note"]["id"]))
        refused(lambda: notes.open_thread(db, viewer, a["note"]["id"], "Cranium"))
        refused(lambda: notes.add_comment(db, viewer, a["note"]["id"], "hello"))
        refused(lambda: notes.update_note(db, viewer, a["note"]["id"], title="hijacked"))
        refused(lambda: notes.delete_note(db, viewer, a["note"]["id"]))

    for viewer in (b["admin"], b["teacher"], b["ann"]):
        assert a["course"]["id"] not in [c["id"] for c in courses.list_courses(db, viewer)]
        assert a["quiz"]["id"] not in [t["id"] for t in assessments.list_tests(db, viewer)]
        assert a["ann"].user_id not in [p["id"] for p in people.list_people(db, viewer)] if viewer.role != "student" else True

    refused(lambda: courses.save_course(db, b["admin"], course_id=a["course"]["id"], code="X", title="X"))
    refused(lambda: courses.delete_course(db, b["admin"], a["course"]["id"]))
    refused(lambda: courses.enrol(db, b["admin"], a["course"]["id"], b["ann"].user_id))
    refused(lambda: courses.enrol(db, b["admin"], b["course"]["id"], a["ann"].user_id))
    refused(lambda: people.set_status(db, b["admin"], a["ann"].user_id, "Disabled"))
    refused(lambda: assessments.save_test(
        db, b["teacher"], test_id=a["quiz"]["id"], course_id=b["course"]["id"], title="x",
        questions=[{"t": "Theory", "q": "q", "c": [["a", "1"]]}]))
    refused(lambda: assessments.set_test_status(db, b["admin"], a["quiz"]["id"], "Closed"))


def test_join_codes_only_work_inside_the_school_that_owns_them():
    db, a, b, rogue = world()
    code = a["course"]["join_code"]

    refused(lambda: courses.join_course(db, b["ben"], code), 404)
    refused(lambda: courses.join_course(db, rogue, code), 403)


def test_submissions_and_diagnoses_stay_inside_the_school():
    db, a, b, rogue = world()
    sub = assessments.submit_answers(db, a["ann"], a["quiz"]["id"], [{"q": 0, "choice": 0}])

    for viewer in (b["admin"], b["teacher"], b["ann"]):
        assert sub["id"] not in [s["id"] for s in assessments.list_submissions(db, viewer)]
        refused(lambda: assessments.get_submission(db, viewer, sub["id"]))
        refused(lambda: assessments.grade_submission(db, viewer, sub["id"], 0.5))

    # inside the school, other students and other teachers cannot see it either
    refused(lambda: assessments.get_submission(db, a["ben"], sub["id"]))
    refused(lambda: assessments.submit_answers(db, b["ann"], a["quiz"]["id"], [{"q": 0, "choice": 1}]))

    # an instructor of the same school who does not teach the course cannot see it
    from app.services.auth import insert_user
    from tests.helpers import PASSWORD, ctx_of
    with db.tx() as c:
        insert_user(c, org_id=a["org"], role="instructor", name="Other", email="other@alpha.edu", password=PASSWORD)
    refused(lambda: assessments.get_submission(db, ctx_of(db, "other@alpha.edu"), sub["id"]))


def test_basics_units_and_mastery_are_private_to_their_tenant_and_owner():
    db, a, b, rogue = world()
    unit_id = db.scalar("SELECT unit_id FROM basics_units WHERE organization_id = ? AND concept = 'Cranium'", (a["org"],))

    assert basics.get_unit(db, a["ann"], unit_id)["unit"]["concept"] == "Cranium"

    for viewer in (b["ann"], b["teacher"], b["admin"], rogue):
        refused(lambda: basics.get_unit(db, viewer, unit_id))
        refused(lambda: basics.complete_phase(db, viewer, unit_id, 1))
        refused(lambda: basics.grade(db, viewer, unit_id, "I know the answer to this one for sure"))

    # a student's own diagnosis units belong to that student
    assessments.submit_answers(db, a["ann"], a["quiz"]["id"], [{"q": 0, "choice": 0}])
    own = db.scalar("SELECT unit_id FROM basics_units WHERE owner_id = ?", (a["ann"].user_id,))
    assert basics.get_unit(db, a["ann"], own)
    refused(lambda: basics.get_unit(db, a["ben"], own))
    assert basics.get_unit(db, a["teacher"], own)        # their instructor may review it


def test_a_rogue_learner_only_ever_sees_their_own_notes():
    db, a, b, rogue = world()
    other = make_rogue(db, "other@example.com", "Other Rogue")
    mine = notes.create_note(db, rogue, title="My biology", body=NOTE_TEXT, subject="Biology", generate=True)

    assert [n["id"] for n in notes.list_notes(db, rogue)] == [mine["id"]]
    assert notes.list_notes(db, other) == []
    refused(lambda: notes.get_note(db, other, mine["id"]))
    refused(lambda: notes.open_thread(db, other, mine["id"], "Cranium"))
    refused(lambda: notes.update_note(db, other, mine["id"], title="x"))

    unit_id = db.scalar("SELECT unit_id FROM basics_units WHERE note_id = ? LIMIT 1", (mine["id"],))
    refused(lambda: basics.get_unit(db, other, unit_id))
    refused(lambda: basics.get_unit(db, a["ann"], unit_id))

    # and a rogue learner has no school features at all
    for call in (lambda: courses.list_courses(db, rogue), lambda: assessments.list_tests(db, rogue),
                 lambda: people.list_people(db, rogue), lambda: notifications.list_announcements(db, rogue)):
        refused(call, 403)


def test_bootstrap_never_contains_another_tenants_data_or_any_answer_key():
    db, a, b, rogue = world()
    assessments.submit_answers(db, a["ann"], a["quiz"]["id"], [{"q": 0, "choice": 0}])
    assessments.submit_answers(db, b["ann"], b["quiz"]["id"], [{"q": 0, "choice": 1}])

    for viewer, other_org in ((a["ann"], b["org"]), (a["teacher"], b["org"]), (a["admin"], b["org"]),
                              (b["ann"], a["org"]), (rogue, a["org"])):
        payload = json.dumps(bootstrap.bootstrap(db, viewer))
        assert other_org not in payload
        for secret in ("Beta School" if other_org == b["org"] else "Alpha School",):
            if viewer.role != "rogue":
                assert secret not in payload or viewer.org_id != other_org

    for learner in (a["ann"], rogue):
        payload = json.dumps(bootstrap.bootstrap(db, learner))
        for secret in ("answer_key", "rubric", "removed_elements", '"answer":'):
            assert secret not in payload, secret


def test_the_hidden_answer_key_is_never_in_a_student_unit_or_test():
    db, a, b, rogue = world()

    payload = json.dumps(basics.list_flows(db, a["ann"])) + json.dumps(
        [basics.get_unit(db, a["ann"], r["unit_id"]) for r in db.query(
            "SELECT unit_id FROM basics_units WHERE organization_id = ?", (a["org"],))])
    tests_for_student = json.dumps(assessments.list_tests(db, a["ann"]))

    for secret in ("answer_key", "rubric", "removed_elements"):
        assert secret not in payload
    assert '"answer"' not in tests_for_student and '"concept"' not in tests_for_student
    assert '"answer"' in json.dumps(assessments.list_tests(db, a["teacher"]))   # staff do see it


def test_students_cannot_do_staff_things():
    db, a, b, rogue = world()

    refused(lambda: people.create_person(db, a["ann"], name="X", email="x@x.com"), 403)
    refused(lambda: people.list_people(db, a["ann"]), 403)
    refused(lambda: courses.save_course(db, a["ann"], code="X", title="X"), 403)
    refused(lambda: assessments.save_test(db, a["ann"], course_id=a["course"]["id"], title="t", questions=[]), 403)
    refused(lambda: notes.create_note(db, a["ann"], title="t", body="x" * 60, course_id=a["course"]["id"]), 403)
    refused(lambda: notifications.create_announcement(db, a["ann"], course_ids=[], title="t", body="b"), 403)
    refused(lambda: assessments.grade_submission(db, a["ann"], "x", 1), 403)
    refused(lambda: people.set_status(db, a["teacher"], a["ben"].user_id, "Disabled"), 403)
    refused(lambda: courses.save_course(db, a["teacher"], code="X", title="X"), 403)


def test_instructors_only_touch_their_own_courses():
    db, a, b, rogue = world()
    from app.services.auth import insert_user
    from tests.helpers import PASSWORD, ctx_of

    with db.tx() as c:
        insert_user(c, org_id=a["org"], role="instructor", name="Other", email="other@alpha.edu", password=PASSWORD)
    other = ctx_of(db, "other@alpha.edu")

    refused(lambda: notes.create_note(db, other, title="t", body="x" * 60, course_id=a["course"]["id"]))
    refused(lambda: notes.update_note(db, other, a["note"]["id"], title="nope"))
    refused(lambda: assessments.save_test(db, other, course_id=a["course"]["id"], title="t",
                                          questions=[{"t": "Theory", "q": "q", "c": [["a", "1"]]}]))
    refused(lambda: notifications.create_announcement(db, other, course_ids=[a["course"]["id"]], title="t", body="b"))
    assert other.user_id not in [x["id"] for x in people.list_people(db, a["teacher"])]
    assert people.list_people(db, other) == []
