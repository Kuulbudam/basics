from app.core import security
from app.seed import DEMO_PASSWORD, seed_demo, wipe
from app.services import basics, bootstrap, courses

from tests.helpers import ctx_of, fresh, sign_in


def test_the_demo_data_loads_and_every_account_can_sign_in():
    db = fresh()
    result = seed_demo(db)

    assert len(result["accounts"]) == 17 and result["password"] == DEMO_PASSWORD
    for role, email, _ in result["accounts"]:
        assert sign_in(db, email, DEMO_PASSWORD)["user"]["email"] == email

    assert db.scalar("SELECT COUNT(*) FROM organizations") == 2

    # nothing in the demo should have needed a repair
    import json
    for row in db.query("SELECT unit_json FROM basics_units"):
        assert json.loads(row["unit_json"])["warnings"] == []
    assert db.scalar("SELECT COUNT(*) FROM users WHERE role = 'rogue'") == 1


def test_the_demo_shows_basics_the_way_it_is_meant_to_work():
    db = fresh()
    seed_demo(db)
    stella = ctx_of(db, "stella.adeyemi@victory.edu")

    flows = basics.list_flows(db, stella)
    test_flow = [f for f in flows if f["kind"] == "test" and "Velocity" in f["title"]][0]
    note_flow = [f for f in flows if f["kind"] == "note"]

    assert [c["name"] for c in test_flow["concepts"]] == ["Velocity", "Newton's Second Law", "Units"]
    assert test_flow["concepts"][0]["role"] == "component"          # she missed the velocity formula
    assert note_flow and note_flow[0]["status"] == "ready"

    unit = basics.get_unit(db, stella, test_flow["concepts"][0]["unit_id"])["unit"]
    for stage in ("concept_stage", "understanding_stage", "implementation_stage"):
        assert unit[stage]
    assert unit["mastery"]["scenario"] and unit["mastery"]["question"] and "answer_key" not in unit["mastery"]
    assert unit["ctx"].startswith("In question 1 you chose")

    boot = bootstrap.bootstrap(db, stella)
    # her teaching courses, plus the spaces of the catalogue courses she is registered for
    assert {"PSD 301", "GET 201", "GST 115"} <= {c["code"] for c in boot["courses"]}


def test_the_demo_can_be_wiped_and_reloaded():
    db = fresh()
    seed_demo(db)
    wipe(db)
    assert db.scalar("SELECT COUNT(*) FROM users") == 0
    seed_demo(db, with_basics=False)
    assert db.scalar("SELECT COUNT(*) FROM users") > 0
    assert db.scalar("SELECT COUNT(*) FROM notes WHERE basics_status = 'ready'") == 0
