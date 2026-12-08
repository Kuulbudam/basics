"""Pilot features: fees by course and credit unit, students paying their own fees,
CA from marked tests, over-limit registration by the HoD, secondary class ranking,
the question bank and exam practice that builds Basics."""

import pytest

from app.core.db import dumps, iso, new_id
from app.core.errors import AppError
from app.school import academics, core, institution, money, questionbank as QB, university as U
from tests.helpers import PASSWORD, ctx_of, fresh, make_school
from tests.test_university import _register_and_approve, uni  # noqa: F401  (fixture)


def refused(call, status=None):
    with pytest.raises(AppError) as err:
        call()
    if status:
        assert err.value.status == status, err.value.detail
    return err.value


def _lines(db, admin, student_id):
    inv = next(i for i in money.list_invoices(db, admin)["invoices"] if i["student_id"] == student_id)
    return {ln["label"]: ln["amount"] for ln in money.get_invoice(db, admin, inv["id"])["lines"]}, inv


def test_fees_flat_per_unit_and_per_course_follow_registration(uni):  # noqa: F811
    db, admin = uni["db"], uni["admin"]
    money.save_fee_item(db, admin, None, {"name": "Tuition", "amount": 50000})
    money.save_fee_item(db, admin, None, {"name": "Credit fee", "amount": 1000, "basis": "per_unit"})
    money.save_fee_item(db, admin, None, {"name": "Lab fee", "amount": 5000, "basis": "course", "course_id": uni["csc101"]["id"]})
    money.save_fee_item(db, admin, None, {"name": "Moot court", "amount": 9000, "department": "Law"})
    refused(lambda: money.save_fee_item(db, admin, None, {"name": "X", "amount": 1, "basis": "course"}), 400)
    _register_and_approve(uni, "ann", ["csc101", "mth101"])
    money.generate_invoices(db, admin)
    lines, inv = _lines(db, admin, uni["ann"].user_id)
    assert lines == {"Tuition": 50000, "Credit fee (5 units)": 5000, "Lab fee (CSC 101)": 5000}
    assert inv["total"] == 60000
    ben, _ = _lines(db, admin, uni["ben"].user_id)
    assert ben == {"Tuition": 50000}                     # nothing registered yet: no unit or course fees
    lola, _ = _lines(db, admin, uni["lola"].user_id)
    assert lola == {"Tuition": 50000, "Moot court": 9000}
    # dropping a course updates the open invoice straight away
    U.save_registration(db, uni["hod"], uni["ann"].user_id, [uni["mth101"]["id"]])
    lines, inv = _lines(db, admin, uni["ann"].user_id)
    assert lines == {"Tuition": 50000, "Credit fee (2 units)": 2000} and inv["total"] == 52000


def test_students_pay_their_own_fees_online(uni, monkeypatch):  # noqa: F811
    db, admin = uni["db"], uni["admin"]
    money.save_fee_item(db, admin, None, {"name": "Tuition", "amount": 50000})
    money.generate_invoices(db, admin)
    mine = money.my_fees(db, uni["ann"])
    assert len(mine["invoices"]) == 1 and mine["invoices"][0]["balance"] == 50000
    started = {}

    def fake(method, path, body=None):
        if body:
            started["body"] = body
        return {"authorization_url": "https://checkout.paystack.com/test"} if method == "POST" else \
            {"status": "success", "amount": started["body"]["amount"], "currency": "NGN"}
    monkeypatch.setattr(money, "_paystack", fake)
    out = money.start_online_payment(db, uni["ann"], mine["invoices"][0]["id"], 20000)
    assert out["authorization_url"] and started["body"]["amount"] == 2_000_000 and started["body"]["email"] == "ann@vu.edu"
    refused(lambda: money.start_online_payment(db, uni["ben"], mine["invoices"][0]["id"]), 404)   # not Ben's invoice
    paid = money.verify_online_payment(db, uni["ann"], out["reference"])
    assert paid["status"] == "success"
    assert money.my_fees(db, uni["ann"])["invoices"][0]["balance"] == 30000
    refused(lambda: money.my_fees(db, admin), 403)


def test_ca_comes_from_marked_tests_in_the_course_space(uni):  # noqa: F811
    db = uni["db"]
    _register_and_approve(uni, "ann", ["csc101", "mth101"])
    _register_and_approve(uni, "ben", ["csc101"])
    course = U.list_courses(db, uni["admin"])
    space = db.scalar("SELECT lms_course_id FROM academic_courses WHERE id = ?", (uni["csc101"]["id"],))
    assert space and db.scalar("SELECT instructor_id FROM courses WHERE id = ?", (space,)) == uni["lecturer"].user_id
    assert db.scalar("SELECT COUNT(*) FROM enrollments WHERE course_id = ?", (space,)) == 2   # approved students are in
    test_id = new_id()
    db.execute("INSERT INTO tests (id, organization_id, course_id, title, status, created_by, questions_json, created_at) "
               "VALUES (?, ?, ?, 'Quiz 1', 'Published', ?, '[]', ?)", (test_id, uni["org"], space, uni["lecturer"].user_id, iso()))
    db.execute("INSERT INTO submissions (id, organization_id, test_id, student_id, status, score, max_score, answers_json, "
               "submitted_at) VALUES (?, ?, ?, ?, 'Graded', 8, 10, '[]', ?)", (new_id(), uni["org"], test_id, uni["ann"].user_id, iso()))
    sheet = U.course_sheet(db, uni["lecturer"], uni["csc101"]["id"])
    assert sheet["space_tests"][0]["marked"] == 1
    assert {r["name"]: r["tests"] for r in sheet["rows"]} == {uni["ann"].name: 80.0, uni["ben"].name: 0.0}
    refused(lambda: U.fill_ca_from_tests(db, uni["other"], uni["csc101"]["id"], []), 403)
    sheet = U.fill_ca_from_tests(db, uni["lecturer"], uni["csc101"]["id"], [test_id])
    assert {r["name"]: r["ca"] for r in sheet["rows"]} == {uni["ann"].name: 24.0, uni["ben"].name: 0.0}
    # students see their running test average and attendance for each course
    mine = U.my_academics(db, uni["ann"])
    csc = next(a for a in mine["attendance"] if a["code"] == "CSC 101")
    assert csc["test_average"] == 80.0 and csc["tests"] == 1
    assert course   # the catalogue still lists the course


def test_only_the_hod_approves_an_over_limit_load(uni):  # noqa: F811
    db = uni["db"]
    institution.save_settings(db, uni["admin"], {"max_units": 4, "min_units": 0})
    U.save_registration(db, uni["ann"], None, [uni["csc101"]["id"], uni["mth101"]["id"]])
    queued = next(q for q in U.registration_queue(db, uni["hod"]) if q["id"] == uni["ann"].user_id)
    assert queued["over"] and queued["max_units"] == 4
    refused(lambda: U.decide_registration(db, uni["adviser"], uni["ann"].user_id, "approved"), 409)
    refused(lambda: U.decide_registration(db, uni["phy_hod"], uni["ann"].user_id, "approved"), 403)   # another department
    assert U.decide_registration(db, uni["hod"], uni["ann"].user_id, "approved")["status"] == "approved"


def test_secondary_ranking_by_total_score_is_shown_to_the_student():
    db = fresh()
    s = make_school(db, "Kings College", "kc")
    admin = s["admin"]
    core.save_term(db, admin, None, {"session": "2026/2027", "name": "First term", "current": True})
    klass = core.save_class(db, admin, None, {"name": "JSS 1A", "students": [s["ann"].user_id, s["ben"].user_id]})
    academics.save_scores(db, admin, klass["id"], "Maths", [{"id": s["ann"].user_id, "ca": 30, "exam": 50},
                                                              {"id": s["ben"].user_id, "ca": 35, "exam": 55}])
    academics.save_scores(db, admin, klass["id"], "English", [{"id": s["ann"].user_id, "ca": 40, "exam": 58},
                                                                {"id": s["ben"].user_id, "ca": 20, "exam": 30}])
    sheet = academics.broadsheet(db, admin, klass["id"])
    assert [(r["name"], r["total"], r["position_label"]) for r in sheet["rows"]] == [
        (s["ann"].name, 178.0, "1st"), (s["ben"].name, 140.0, "2nd")]
    academics.publish_class(db, admin, klass["id"])
    card = academics.report_card(db, s["ben"], s["ben"].user_id)
    assert card["position_label"] == "2nd" and card["out_of"] == 2 and card["total"] == 140.0
    jss2 = core.save_class(db, admin, None, {"name": "JSS 2A"})
    moved = core.save_student_profile(db, admin, s["ben"].user_id, {"class_id": jss2["id"], "matric": "KC/9"})
    assert moved["class_name"] == "JSS 2A" and moved["matric"] == "KC/9"
    assert academics.ordinal(11) == "11th" and academics.ordinal(22) == "22nd" and academics.ordinal(103) == "103rd"


def test_adding_students_the_school_way(uni):  # noqa: F811
    db, admin = uni["db"], uni["admin"]
    out = core.create_student(db, admin, {"name": "Cy New", "email": "cy@vu.edu", "department": "Physics", "level": "200"})
    assert out["temporary_password"]
    cy = next(x for x in core.list_students(db, admin) if x["id"] == out["id"])
    assert cy["class_name"] == "PHY 200L" and cy["matric"]
    refused(lambda: core.create_student(db, admin, {"name": "No Dept", "email": "nd@vu.edu", "level": "100"}), 400)
    res = core.import_school_students(db, admin, [
        {"name": "Dee", "email": "dee@vu.edu", "department": "Law", "level": "100"},
        {"name": "Bad", "email": "bad@vu.edu", "department": "Nowhere", "level": "100"}])
    assert [c["name"] for c in res["created"]] == ["Dee"] and res["skipped"][0]["name"] == "Bad"
    withp = core.create_student(db, admin, {"name": "Eve", "email": "eve@vu.edu", "department": "Law", "level": "100",
                                            "parent_name": "Mrs Eve", "parent_email": "mum.eve@vu.edu", "relation": "Mother"})
    assert withp["parent"]["created"] and withp["parent"]["temporary_password"]
    eve = next(x for x in core.list_students(db, admin) if x["id"] == withp["id"])
    assert [(p["name"], p["relation"]) for p in eve["parents"]] == [("Mrs Eve", "Mother")]
    refused(lambda: core.create_student(db, admin, {"name": "F", "email": "f@vu.edu", "department": "Law", "level": "100",
                                                    "parent_name": "No Email"}), 400)
    assert not any(x["email"] == "f@vu.edu" for x in core.list_students(db, admin))   # nothing saved
    res = core.import_school_students(db, admin, [{"name": "Gus", "email": "gus@vu.edu", "department": "Law", "level": "100",
                                                   "parent_name": "Mrs Eve", "parent_email": "mum.eve@vu.edu"}])
    assert res["created"][0]["parent"]["created"] is False                              # added to her existing account
    core.set_account_status(db, admin, out["id"], "Disabled")
    assert next(x for x in core.list_students(db, admin) if x["id"] == out["id"])["status"] == "Disabled"


def test_question_bank_and_exam_practice_build_basics(uni):  # noqa: F811
    db, admin, ann = uni["db"], uni["admin"], uni["ann"]
    QB.save_question(db, admin, None, {"bank": "exam", "exam": "WAEC", "subject": "Physics", "year": "2019", "kind": "mcq",
                                       "body": "The SI unit of force is", "options": ["Joule", "Newton", "Watt"], "answer": "B",
                                       "explanation": "1 N = 1 kg m/s²."})
    QB.save_question(db, admin, None, {"bank": "exam", "exam": "WAEC", "subject": "Physics", "year": "2019", "kind": "theory",
                                       "body": "State Newton's first law.", "answer": "A body stays at rest or in uniform motion "
                                       "unless acted on by a net force.", "marks": 4})
    QB.save_question(db, uni["lecturer"], None, {"bank": "school", "subject": "CSC 101", "session": "2025/2026",
                                                 "course_id": uni["csc101"]["id"], "kind": "mcq", "body": "A byte has",
                                                 "options": ["4 bits", "8 bits"], "answer": 1})
    refused(lambda: QB.save_question(db, ann, None, {"bank": "exam", "exam": "WAEC", "subject": "X", "body": "Y",
                                                     "options": ["a", "b"], "answer": 0}), 403)
    refused(lambda: QB.save_question(db, admin, None, {"bank": "exam", "exam": "GCE", "subject": "X", "body": "Y",
                                                       "options": ["a", "b"], "answer": 0}), 400)
    seen = QB.list_questions(db, ann, {})
    assert seen["total"] == 3 and "answer" not in seen["questions"][0]              # students never see answers
    assert QB.list_questions(db, uni["lola"], {"bank": "school"})["total"] == 0     # a Law student: not her course
    res = QB.import_csv(db, admin, "subject,exam,bank,year,question,a,b,c,answer\n"
                                   "Chemistry,NECO,exam,2020,Water is,H2O,CO2,O2,a\n"
                                   "Chemistry,NECO,exam,2020,,H2O,CO2,O2,a\n")
    assert res["added"] == 1 and res["skipped"][0]["row"] == 3
    practice = QB.start_practice(db, ann, {"bank": "exam", "exam": "WAEC", "subject": "Physics", "year": "2019"})
    assert len(practice["questions"]) == 2 and all("answer" not in q for q in practice["questions"])
    mcq = next(q for q in practice["questions"] if q["kind"] == "mcq")
    theory = next(q for q in practice["questions"] if q["kind"] == "theory")
    done = QB.submit_practice(db, ann, practice["id"], {mcq["id"]: 0, theory["id"]: "Things keep moving."})
    assert done["score"] == 0 and done["max_score"] == 1 and done["theory"] == 1
    review = {r["kind"]: r for r in done["review"]}
    assert review["mcq"]["answer"] == 1 and review["theory"]["model"].startswith("A body stays")
    assert done["basics"]["status"] == "ready" and done["basics"]["units"] >= 1   # Basics built on what she missed
    refused(lambda: QB.submit_practice(db, ann, practice["id"], {}), 400)
    assert [p["title"] for p in QB.my_practice(db, ann)] == ["WAEC Physics 2019 practice"]
    # practice tests stay out of the teaching lists
    from app.services import assessments, courses as LMS
    assert not any(t["title"].endswith("practice") for t in assessments.list_tests(db, admin))
    assert not any(c["code"].startswith("PREP-") for c in LMS.list_courses(db, admin))
    assert PASSWORD and dumps and ctx_of   # helpers stay imported for readers adding cases


def test_a_class_course_enrols_the_class_and_later_joiners():
    from app.services import courses
    db = fresh()
    s = make_school(db, "Kings College", "kc2")
    admin = s["admin"]
    klass = core.save_class(db, admin, None, {"name": "JSS 1A", "students": [s["ann"].user_id]})
    co = courses.save_course(db, admin, code="MTH-1A", title="Mathematics", class_id=klass["id"])
    assert co["class_name"] == "JSS 1A" and co["students"] == 1
    core.save_student_profile(db, admin, s["ben"].user_id, {"class_id": klass["id"]})
    new = core.create_student(db, admin, {"name": "Cy", "email": "cy@kc2.edu", "class_id": klass["id"]})
    enrolled = {r["user_id"] for r in db.query("SELECT user_id FROM enrollments WHERE course_id = ?", (co["id"],))}
    assert enrolled == {s["ann"].user_id, s["ben"].user_id, new["id"]}
    refused(lambda: courses.save_course(db, admin, code="X", title="Y", class_id="nope"), 400)


def test_a_new_semester_moves_students_out_and_only_counts_its_own_tests(uni):  # noqa: F811
    from app.services import assessments as AS, courses as CO
    db = uni["db"]
    _register_and_approve(uni, "ann", ["csc101"])
    _register_and_approve(uni, "ben", ["csc101"])
    space = db.scalar("SELECT lms_course_id FROM academic_courses WHERE id = ?", (uni["csc101"]["id"],))
    old = AS.save_test(db, uni["lecturer"], course_id=space, title="First semester quiz", kind="Test", status="Published",
                       questions=[{"t": "Theory", "q": "Why?", "c": [["Reason", "2"]]}])
    assert old["term"].startswith("2026/2027")
    db.execute("INSERT INTO submissions (id, organization_id, test_id, student_id, status, score, max_score, answers_json, "
               "submitted_at) VALUES (?, ?, ?, ?, 'Graded', 2, 2, '[]', ?)", (new_id(), uni["org"], old["id"], uni["ben"].user_id, iso()))
    start = core.save_term(db, uni["admin"], None, {"session": "2026/2027", "name": "Second Semester", "current": True})
    assert start["started"]
    assert db.scalar("SELECT COUNT(*) FROM enrollments WHERE course_id = ? AND ended_at IS NULL", (space,)) == 0
    assert not [c for c in CO.list_courses(db, uni["ann"]) if c["id"] == space]          # gone from her course list
    assert [t["title"] for t in AS.list_tests(db, uni["ann"]) if t["course_id"] == space] == []   # nothing she didn't sit
    assert [t["title"] for t in AS.list_tests(db, uni["ben"]) if t["course_id"] == space] == ["First semester quiz"]  # his past work
    U.save_course(db, uni["admin"], uni["csc101"]["id"], {**uni["csc101"], "semester": "Both"})
    _register_and_approve(uni, "ann", ["csc101"])                                         # e.g. a carryover
    assert db.scalar("SELECT COUNT(*) FROM enrollments WHERE course_id = ? AND ended_at IS NULL", (space,)) == 1
    sheet = U.course_sheet(db, uni["lecturer"], uni["csc101"]["id"])
    assert sheet["space_tests"] == []                                                      # last semester's quiz doesn't count


def test_secondary_courses_follow_the_class_and_earlier_ones_stay_readable():
    from app.services import courses as CO
    db = fresh()
    s = make_school(db, "Kings College", "kc3")
    admin, ann = s["admin"], s["ann"]
    core.save_term(db, admin, None, {"session": "2026/2027", "name": "First term", "current": True})
    jss1 = core.save_class(db, admin, None, {"name": "JSS 1A", "section": "Junior", "students": [ann.user_id]})
    jss2 = core.save_class(db, admin, None, {"name": "JSS 2A", "section": "Junior"})
    ss1 = core.save_class(db, admin, None, {"name": "SS 1A", "section": "Senior"})
    m1 = CO.save_course(db, admin, code="MTH-1A", title="Maths 1", class_id=jss1["id"])
    m2 = CO.save_course(db, admin, code="MTH-2A", title="Maths 2", class_id=jss2["id"])
    m3 = CO.save_course(db, admin, code="MTH-S1", title="Maths SS1", class_id=ss1["id"])
    mine = lambda: {c["code"]: bool(c.get("earlier")) for c in CO.list_courses(db, ann) if c["code"].startswith("MTH")}
    assert mine() == {"MTH-1A": False}
    core.save_student_profile(db, admin, ann.user_id, {"class_id": jss2["id"]})            # promoted within junior
    assert mine() == {"MTH-2A": False, "MTH-1A": True}                                     # JSS 1 kept to revise
    assert db.scalar("SELECT COUNT(*) FROM enrollments WHERE course_id = ? AND ended_at IS NULL", (m1["id"],)) == 0
    core.save_class(db, admin, ss1["id"], {"name": "SS 1A", "section": "Senior", "students": [ann.user_id]})
    assert mine() == {"MTH-S1": False}                                                     # a new stage: junior courses go
    assert CO.stage_of("", "JSS 3B") == "junior" and CO.stage_of("", "SSS 2") == "senior" and CO.stage_of("", "Primary 4") == "primary"
    assert m2 and m3


def test_course_progress_counts_published_lessons_and_mastered_concepts():
    from app.services import stats
    db = fresh()
    s = make_school(db, "Kings College", "kc4")
    course = db.one("SELECT c.* FROM courses c JOIN enrollments e ON e.course_id = c.id WHERE e.user_id = ?", (s["ann"].user_id,))
    db.execute("UPDATE courses SET lessons_total = 20 WHERE id = ?", (course["id"],))   # the old "planned" number is ignored
    with db.reader() as c:
        p = stats.course_progress(c, s["ann"].user_id, course)
    published = db.scalar("SELECT COUNT(*) FROM notes WHERE course_id = ? AND status = 'published'", (course["id"],))
    assert p["lessons_total"] == published and p["lessons_left"] == published - p["lessons_done"]
    assert {"concepts", "concepts_mastered"} <= set(p)
