"""A rogue learner's own space: personal courses, notes filed under them, and
test scripts uploaded for a Basics. Everything is private to its owner."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError
from app.main import create_app
from app.services import basics, bootstrap, learner, notes

from tests.helpers import NOTE_TEXT, fresh, image_bytes, make_rogue, make_school

H = {"X-Requested-With": "basics"}


def refused(call, status=None):
    with pytest.raises(AppError) as err:
        call()
    if status:
        assert err.value.status == status, err.value.detail


def page(name="page-1.jpg"):
    return (name, image_bytes())


def test_a_rogue_learner_keeps_their_own_courses():
    db = fresh()
    rory = make_rogue(db)
    other = make_rogue(db, "other@example.com", "Other")

    phy = learner.create_course(db, rory, code="phy 101", title="  Mechanics ")
    assert phy["code"] == "PHY 101" and phy["title"] == "Mechanics"
    learner.create_course(db, rory, title="Biology")
    refused(lambda: learner.create_course(db, rory, code="PHY 101", title="Again"), 409)
    refused(lambda: learner.create_course(db, rory, title="   "), 400)

    assert [c["title"] for c in learner.list_courses(db, rory)] == ["Mechanics", "Biology"]
    assert learner.list_courses(db, other) == []

    # nobody else can touch it
    refused(lambda: learner.update_course(db, other, phy["id"], title="Mine now"), 404)
    refused(lambda: learner.delete_course(db, other, phy["id"]), 404)

    renamed = learner.update_course(db, rory, phy["id"], title="Classical mechanics")
    assert renamed["title"] == "Classical mechanics" and renamed["code"] == "PHY 101"


def test_school_accounts_cannot_use_the_learner_space():
    db = fresh()
    school = make_school(db, "Alpha", "alpha")
    for ctx in (school["ann"], school["teacher"], school["admin"]):
        refused(lambda: learner.list_courses(db, ctx), 403)
        refused(lambda: learner.create_course(db, ctx, title="X"), 403)
        refused(lambda: learner.list_scripts(db, ctx), 403)


def test_notes_are_filed_under_a_course_and_can_move():
    db = fresh()
    rory = make_rogue(db)
    other = make_rogue(db, "other@example.com", "Other")
    bio = learner.create_course(db, rory, code="BIO 101", title="Biology")
    phy = learner.create_course(db, rory, code="PHY 101", title="Physics")
    theirs = learner.create_course(db, other, title="Theirs")

    note = notes.create_note(db, rory, title="The skull", body=NOTE_TEXT, learner_course_id=bio["id"])
    assert note["learner_course_id"] == bio["id"] if "learner_course_id" in note else True
    listed = {n["id"]: n for n in notes.list_notes(db, rory)}
    assert listed[note["id"]]["learner_course_id"] == bio["id"]
    assert listed[note["id"]]["course_code"] == "BIO 101"
    assert learner.list_courses(db, rory)[0]["note_count"] == 1

    # someone else's course is never accepted
    refused(lambda: notes.create_note(db, rory, title="X", body=NOTE_TEXT, learner_course_id=theirs["id"]), 404)

    notes.update_note(db, rory, note["id"], learner_course_id=phy["id"])
    assert {n["id"]: n for n in notes.list_notes(db, rory)}[note["id"]]["learner_course_id"] == phy["id"]
    notes.update_note(db, rory, note["id"], learner_course_id="")
    assert {n["id"]: n for n in notes.list_notes(db, rory)}[note["id"]]["learner_course_id"] is None

    # deleting a course keeps its notes (they become unsorted)
    notes.update_note(db, rory, note["id"], learner_course_id=bio["id"])
    learner.delete_course(db, rory, bio["id"])
    assert {n["id"]: n for n in notes.list_notes(db, rory)}[note["id"]]["learner_course_id"] is None


def test_an_uploaded_script_becomes_a_test_basics_for_its_owner_only():
    db = fresh()
    rory = make_rogue(db)
    other = make_rogue(db, "other@example.com", "Other")
    phy = learner.create_course(db, rory, code="PHY 101", title="Physics")

    refused(lambda: learner.upload_script(db, rory, title="Mock", course_id=phy["id"], pages=[page()]), 400)  # own work
    refused(lambda: learner.upload_script(db, rory, title="Mock", course_id=phy["id"], pages=[], own_work=True), 400)
    refused(lambda: learner.upload_script(db, rory, title="Mock", course_id=phy["id"], own_work=True,
                                          pages=[("notes.txt", b"hello")]), 400)

    script = learner.upload_script(db, rory, title="Velocity mock test", course_id=phy["id"], own_work=True,
                                   pages=[page("p1.jpg"), page("p2.png")])
    # jobs run inline in tests, so it is already diagnosed
    done = learner.get_script(db, rory, script["id"])
    assert done["status"] == "ready", done["error"]
    assert done["pages"] == 2 and done["guide_pages"] == 0
    assert done["course_code"] == "PHY 101"
    assert len(done["questions"]) == 2 and done["transcription"]
    assert done["concept_count"] >= 1

    flows = basics.list_flows(db, rory)
    flow = next(f for f in flows if f["id"] == f"script:{script['id']}")
    assert flow["kind"] == "test" and flow["course_code"] == "PHY 101" and flow["concepts"]
    unit_id = flow["concepts"][0]["unit_id"]
    assert basics.get_unit(db, rory, unit_id)["unit"]
    basics.complete_phase(db, rory, unit_id, 1)

    # private to its owner
    assert learner.list_scripts(db, other) == []
    refused(lambda: learner.get_script(db, other, script["id"]), 404)
    refused(lambda: learner.delete_script(db, other, script["id"]), 404)
    refused(lambda: basics.get_unit(db, other, unit_id), 404)
    assert all(not f["id"].startswith("script:") for f in basics.list_flows(db, other))

    # a learner hears about it
    titles = [n["title"] for n in bootstrap.notifications.list_notifications(db, rory)]
    assert any("Velocity mock test" in t for t in titles)

    # a question paper or marking guide can come with it
    with_guide = learner.upload_script(db, rory, title="Second test", course_id=None, own_work=True,
                                       pages=[page()], guide=[page("guide.jpg")])
    assert learner.get_script(db, rory, with_guide["id"])["guide_pages"] == 1
    assert learner.get_script(db, rory, with_guide["id"])["status"] == "ready"
    learner.delete_script(db, rory, with_guide["id"])

    learner.delete_script(db, rory, script["id"])
    assert learner.list_scripts(db, rory) == []
    assert db.scalar("SELECT COUNT(*) FROM basics_units WHERE unit_id = ?", (unit_id,)) == 0


def test_the_sign_in_payload_carries_the_learner_space():
    db = fresh()
    rory = make_rogue(db)
    course = learner.create_course(db, rory, title="Chemistry")
    learner.upload_script(db, rory, title="Quiz", course_id=course["id"], own_work=True, pages=[page()])
    data = bootstrap.bootstrap(db, rory)
    assert [c["title"] for c in data["learner_courses"]] == ["Chemistry"]
    assert data["learner_courses"][0]["script_count"] == 1
    assert [s["title"] for s in data["learner_scripts"]] == ["Quiz"]
    assert any(f["id"].startswith("script:") for f in data["flows"])
    assert bootstrap.status(db, rory)["processing"] == []


def test_the_learner_routes_over_http():
    fresh()
    with TestClient(create_app(get_settings()), base_url="http://testserver") as client:
        make_rogue(get_db(), "web@example.com", "Web Rogue")
        from tests.test_api import sign_in

        sign_in(client, "web@example.com")
        made = client.post("/api/learner/courses", headers=H, json={"code": "MTH 201", "title": "Calculus"})
        assert made.status_code == 200, made.text
        cid = made.json()["id"]
        assert [c["code"] for c in client.get("/api/learner/courses").json()] == ["MTH 201"]

        note = client.post("/api/notes", headers=H, json={"title": "Limits", "body": NOTE_TEXT,
                                                           "learner_course_id": cid})
        assert note.status_code == 200, note.text

        up = client.post("/api/learner/scripts", headers=H,
                         data={"title": "Calculus test", "course_id": cid, "own_work": "true"},
                         files=[("files", ("p1.jpg", image_bytes(), "image/jpeg"))])
        assert up.status_code == 200, up.text
        sid = up.json()["id"]
        assert client.get(f"/api/learner/scripts/{sid}").json()["status"] == "ready"

        # CSRF header is required for changes
        assert client.post("/api/learner/courses", json={"title": "x"}).status_code in (400, 403)

        assert client.delete(f"/api/learner/scripts/{sid}", headers=H).status_code == 200
        assert client.delete(f"/api/learner/courses/{cid}", headers=H).status_code == 200
        assert client.get("/api/learner/courses").json() == []
