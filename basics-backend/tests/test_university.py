"""Universities: the institution setting, departments and courses, course
registration, the HoD -> Dean -> Senate result approval chain, GPA/CGPA with
carryovers, transcripts, lecture attendance and the university-only office
modules. Secondary schools must be untouched by any of it."""

import pytest

from app.core.errors import AppError
from app.school import core, institution, overview, parents, permissions as P, records, university as U
from app.services.auth import insert_user

from tests.helpers import PASSWORD, ctx_of, fresh, make_school


def refused(call, status=None):
    with pytest.raises(AppError) as err:
        call()
    if status:
        assert err.value.status == status, err.value.detail
    return err.value


@pytest.fixture()
def uni():
    db = fresh()
    s = make_school(db, "Victory University", "vu")
    admin = s["admin"]
    institution.save_settings(db, admin, {"institution": "university"})
    core.save_term(db, admin, None, {"session": "2026/2027", "name": "First Semester", "starts_on": "2026-10-01", "current": True})
    cs = U.save_department(db, admin, None, {"name": "Computer Science", "code": "CSC", "faculty": "Faculty of Science",
                                             "programme": "B.Sc. Computer Science", "duration_years": 4})
    U.save_department(db, admin, None, {"name": "Physics", "code": "PHY", "faculty": "Faculty of Science"})
    U.save_department(db, admin, None, {"name": "Law", "code": "LAW", "faculty": "Faculty of Law", "duration_years": 5})
    # Ann and Ben become 100 level Computer Science students
    for who in ("ann", "ben"):
        core.save_student_profile(db, admin, s[who].user_id, {"department": "Computer Science", "level": "100L",
                                                              "entry_mode": "UTME", "entry_session": "2026/2027"})
    with db.tx() as c:
        insert_user(c, org_id=s["org"], role="instructor", name="Dr. Other", email="other@vu.edu", password=PASSWORD)
        law = insert_user(c, org_id=s["org"], role="student", name="Lola Law", email="lola@vu.edu", password=PASSWORD)
    core.save_student_profile(db, admin, law, {"department": "Law", "level": "100"})
    lecturer = s["teacher"]
    csc101 = U.save_course(db, admin, None, {"code": "csc101", "title": "Introduction to Computing", "units": 3,
                                             "department": "Computer Science", "level": "100", "semester": "First",
                                             "lecturer_id": lecturer.user_id})
    mth101 = U.save_course(db, admin, None, {"code": "MTH 101", "title": "Elementary Mathematics", "units": 2,
                                             "department": "Computer Science", "level": "100", "semester": "First",
                                             "lecturer_id": lecturer.user_id})
    csc102 = U.save_course(db, admin, None, {"code": "CSC 102", "title": "Programming", "units": 3,
                                             "department": "Computer Science", "level": "100", "semester": "Second"})
    phy101 = U.save_course(db, admin, None, {"code": "PHY 101", "title": "General Physics", "units": 3,
                                             "department": "Physics", "level": "100", "semester": "First"})
    group = next(k for k in core.list_classes(db, admin) if k["department"] == "Computer Science" and k["level"] == "100")
    tpl = P.UNIVERSITY_TEMPLATES
    roles = {n: core.save_role(db, admin, None, name=n, template=n)
             for n in ("Head of Department", "Dean of Faculty", "Senate (results approval)", "Level Adviser")}

    def staff(name, email, role, scope):
        core.create_staff(db, admin, {"name": name, "email": email, "account": "staff",
                                      "roles": [{"id": roles[role]["id"], "scope": scope}]})
        return ctx_of(db, email)

    s.update(db=db, cs=cs, csc101=csc101, mth101=mth101, csc102=csc102, phy101=phy101, group=group, tpl=tpl,
             other=ctx_of(db, "other@vu.edu"), lola=ctx_of(db, "lola@vu.edu"), lecturer=lecturer,
             hod=staff("Prof. Hod", "hod@vu.edu", "Head of Department", "department:Computer Science"),
             phy_hod=staff("Prof. Phy", "phyhod@vu.edu", "Head of Department", "department:Physics"),
             dean=staff("Prof. Dean", "dean@vu.edu", "Dean of Faculty", "faculty:Faculty of Science"),
             senate=staff("Senate Clerk", "senate@vu.edu", "Senate (results approval)", ""),
             adviser=staff("Mr. Adviser", "adviser@vu.edu", "Level Adviser", "class:" + group["id"]))
    return s


def _register_and_approve(s, who, courses):
    db = s["db"]
    U.save_registration(db, s[who], None, [s[c]["id"] for c in courses])
    U.decide_registration(db, s["adviser"], s[who].user_id, "approved")


def _release(s, course, scores):
    """Lecturer enters and submits; HoD, Dean and Senate approve."""
    db = s["db"]
    rows = [{"id": s[who].user_id, "ca": ca, "exam": exam} for who, (ca, exam) in scores.items()]
    U.save_course_scores(db, s["lecturer"], s[course]["id"], rows)
    U.act_on_sheet(db, s["lecturer"], s[course]["id"], "submit")
    for approver in ("hod", "dean", "senate"):
        U.act_on_sheet(db, s[approver], s[course]["id"], "approve")


# ---------------------------------------------------------------- the setting itself

def test_institution_type_changes_words_roles_and_modules(uni):
    db, admin = uni["db"], uni["admin"]
    with db.reader() as c:
        pub = institution.public(c, uni["org"])
    assert pub["kind"] == "university" and pub["words"]["term"] == "semester" and pub["words"]["head"] == "Vice-Chancellor"
    t = core.role_templates(db, admin)
    assert "Vice-Chancellor" in t["templates"] and "Principal" not in t["templates"]
    assert any(m["key"] == "courses" for m in t["modules"])
    assert "Faculty of Science" in t["scopes"]["faculties"] and t["scope_hints"]["Dean of Faculty"] == "faculty"
    keys = {m["key"] for m in records.meta(db, admin)}
    assert {"transcripts", "clearance", "siwes", "projects", "deferment"} <= keys and "pickup" not in keys
    # only an admin changes it, and CA + exam must make 100
    refused(lambda: institution.save_settings(db, uni["hod"], {"institution": "secondary"}), 403)
    refused(lambda: institution.save_settings(db, admin, {"ca_max": 50}), 400)
    assert institution.save_settings(db, admin, {"ca_max": 40, "exam_max": 60})["ca_max"] == 40


def test_a_secondary_school_is_untouched():
    db = fresh()
    s = make_school(db, "Victory College", "vc")
    t = core.role_templates(db, s["admin"])
    assert "Principal" in t["templates"] and "Vice-Chancellor" not in t["templates"]
    assert not any(m["key"] == "courses" for m in t["modules"])
    keys = {m["key"] for m in records.meta(db, s["admin"])}
    assert "pickup" in keys and "transcripts" not in keys
    refused(lambda: U.save_department(db, s["admin"], None, {"name": "X", "faculty": "Y"}), 400)
    refused(lambda: core.save_term(db, s["admin"], None, {"session": "", "name": ""}), 400)


def test_scopes_must_name_real_departments_and_faculties(uni):
    db, admin = uni["db"], uni["admin"]
    role = core.save_role(db, admin, None, name="HoD 2", template="Head of Department")
    refused(lambda: core.create_staff(db, admin, {"name": "X", "email": "x@vu.edu", "account": "staff",
                                                  "roles": [{"id": role["id"], "scope": "department:Astrology"}]}), 400)
    refused(lambda: core.create_staff(db, admin, {"name": "Y", "email": "y@vu.edu", "account": "staff",
                                                  "roles": [{"id": role["id"], "scope": "faculty:Faculty of Magic"}]}), 400)


# ---------------------------------------------------------------- students and courses

def test_students_land_in_department_level_groups_and_get_promoted(uni):
    db, admin = uni["db"], uni["admin"]
    group = uni["group"]
    assert group["name"] == "CSC 100L" and group["section"] == "Faculty of Science" and len(group["students"]) == 2
    preview = core.promote_students(db, admin)
    assert preview["moved"] == 3 and not preview["done"]
    assert next(s for s in core.list_students(db, admin) if s["id"] == uni["ann"].user_id)["level"] == "100"
    core.promote_students(db, admin, dry_run=False)
    ann = next(s for s in core.list_students(db, admin) if s["id"] == uni["ann"].user_id)
    assert ann["level"] == "200" and ann["class_name"] == "CSC 200L" and ann["faculty"] == "Faculty of Science"
    refused(lambda: core.promote_students(db, uni["hod"], dry_run=False), 403)


def test_course_codes_scope_and_renames(uni):
    db = uni["db"]
    assert uni["csc101"]["code"] == "CSC 101"
    refused(lambda: U.save_course(db, uni["hod"], None, {"code": "PHY 999", "title": "Not mine", "department": "Physics",
                                                        "level": "100"}), 403)
    refused(lambda: U.save_course(db, uni["admin"], None, {"code": "CSC 101", "title": "Again", "department": "Computer Science",
                                                          "level": "100"}), 409)
    U.save_department(db, uni["admin"], uni["cs"]["id"], {"name": "Computing", "code": "CSC", "faculty": "Faculty of Science"})
    assert U.list_courses(db, uni["admin"], department="Computing")
    hod_roles = core.list_staff(db, uni["admin"])
    assert any(r["scope"] == "department:Computing" for s in hod_roles for r in s["roles"])


# ---------------------------------------------------------------- registration

def test_course_registration_limits_and_adviser_approval(uni):
    db, ann = uni["db"], uni["ann"]
    # a university-wide required course (GST) is offered to every student at that level
    U.save_course(db, uni["admin"], None, {"code": "GST 111", "title": "Use of English", "units": 2, "department": "Physics",
                                          "level": "100", "semester": "First", "kind": "Required"})
    reg = U.registration(db, ann)
    assert {c["code"] for c in reg["offered"]} == {"CSC 101", "MTH 101", "GST 111"} and reg["status"] == "none"
    assert "PHY 101" in {c["code"] for c in reg["others"]}
    refused(lambda: U.save_registration(db, ann, None, [uni["csc102"]["id"]]), 400)    # second-semester course
    out = U.save_registration(db, ann, None, [uni["csc101"]["id"], uni["mth101"]["id"]])
    assert out["units"] == 5 and out["status"] == "pending" and out["warnings"]       # below the 15-unit minimum
    # over the unit limit: the student can submit it, but only the Head of Department (or above) can approve it
    institution.save_settings(db, uni["admin"], {"max_units": 4, "min_units": 0})
    over = U.save_registration(db, ann, None, [uni["csc101"]["id"], uni["mth101"]["id"], uni["phy101"]["id"]])
    assert over["status"] == "pending" and any("Head of Department" in w for w in over["warnings"])
    refused(lambda: U.decide_registration(db, uni["adviser"], ann.user_id, "approved"), 409)
    U.save_registration(db, ann, None, [uni["csc101"]["id"], uni["mth101"]["id"]])
    institution.save_settings(db, uni["admin"], {"max_units": 24, "min_units": 15})
    # the adviser covers CSC 100L only
    assert [q["name"] for q in U.registration_queue(db, uni["adviser"])] == [ann.name]
    refused(lambda: U.decide_registration(db, uni["adviser"], uni["lola"].user_id, "approved"), 403)
    refused(lambda: U.decide_registration(db, uni["adviser"], ann.user_id, "rejected"), 400)    # a reason is needed
    U.decide_registration(db, uni["adviser"], ann.user_id, "approved")
    assert U.registration(db, ann)["status"] == "approved"
    refused(lambda: U.save_registration(db, ann, None, [uni["csc101"]["id"]]), 403)            # can't drop approved
    institution.save_settings(db, uni["admin"], {"registration_open": False})
    refused(lambda: U.save_registration(db, uni["ben"], None, [uni["csc101"]["id"]]), 403)
    # staff who can approve register a student directly, approved at once
    out = U.save_registration(db, uni["adviser"], uni["ben"].user_id, [uni["csc101"]["id"]])
    assert out["status"] == "approved"


# ---------------------------------------------------------------- results

def test_result_approval_chain(uni):
    db = uni["db"]
    _register_and_approve(uni, "ann", ["csc101", "mth101"])
    _register_and_approve(uni, "ben", ["csc101", "mth101"])
    cid = uni["csc101"]["id"]
    # only the course's lecturer (or the department's exam officer) enters scores
    refused(lambda: U.save_course_scores(db, uni["other"], cid, [{"id": uni["ann"].user_id, "ca": 20, "exam": 50}]), 403)
    refused(lambda: U.save_course_scores(db, uni["lecturer"], cid, [{"id": uni["ann"].user_id, "ca": 31, "exam": 50}]), 400)
    U.save_course_scores(db, uni["lecturer"], cid, [{"id": uni["ann"].user_id, "ca": 25, "exam": 50}])
    refused(lambda: U.act_on_sheet(db, uni["lecturer"], cid, "submit"), 409)       # Ben has no score
    sheet = U.save_course_scores(db, uni["lecturer"], cid, [{"id": uni["ben"].user_id, "ca": 10, "exam": 35}])
    assert sheet["rows"][0]["grade"] in ("A", "D") and sheet["distribution"] == {"A": 1, "D": 1}
    U.act_on_sheet(db, uni["lecturer"], cid, "submit")
    refused(lambda: U.save_course_scores(db, uni["lecturer"], cid, [{"id": uni["ben"].user_id, "ca": 30, "exam": 70}]), 409)
    refused(lambda: U.act_on_sheet(db, uni["lecturer"], cid, "approve"), 403)
    refused(lambda: U.act_on_sheet(db, uni["phy_hod"], cid, "approve"), 403)      # another department's HoD
    # nothing reaches the student before Senate
    assert U.transcript(db, uni["ann"], uni["ann"].user_id)["terms"] == []
    assert U.results_board(db, uni["hod"])["courses"][0]["waiting_for_me"]
    U.act_on_sheet(db, uni["hod"], cid, "approve")
    refused(lambda: U.act_on_sheet(db, uni["hod"], cid, "approve"), 403)          # the Dean's step
    # the Dean sends it back with a note; the lecturer can edit again
    refused(lambda: U.act_on_sheet(db, uni["dean"], cid, "return"), 400)
    U.act_on_sheet(db, uni["dean"], cid, "return", "Check Ben's exam script")
    U.save_course_scores(db, uni["lecturer"], cid, [{"id": uni["ben"].user_id, "ca": 10, "exam": 28}])
    U.act_on_sheet(db, uni["lecturer"], cid, "submit")
    for who in ("hod", "dean", "senate"):
        U.act_on_sheet(db, uni[who], cid, "approve")
    sheet = U.course_sheet(db, uni["hod"], cid)
    assert sheet["stage"] == "senate" and [h["action"] for h in sheet["history"]][-3:] == ["approve"] * 3
    t = U.transcript(db, uni["ann"], uni["ann"].user_id)
    assert t["terms"][0]["courses"][0]["code"] == "CSC 101" and t["cgpa"] == 5.0
    refused(lambda: U.transcript(db, uni["ann"], uni["ben"].user_id), 403)
    with db.reader() as c:
        assert any(n["title"].startswith("CSC 101") for n in c.query("SELECT title FROM notifications WHERE user_id = ?",
                                                                       (uni["ann"].user_id,)))


def test_gpa_cgpa_carryovers_and_probation(uni):
    db = uni["db"]
    _register_and_approve(uni, "ann", ["csc101", "mth101"])
    _release(uni, "csc101", {"ann": (25, 50)})           # 75 -> A, 5 points x 3 units
    _release(uni, "mth101", {"ann": (10, 20)})           # 30 -> F, 0 points x 2 units
    t = U.transcript(db, uni["admin"], uni["ann"].user_id)
    sem = t["terms"][0]
    assert (sem["tcu"], sem["tcp"], sem["gpa"]) == (5, 15.0, 3.0)
    assert t["cgpa"] == 3.0 and t["degree_class"] == "Second Class Lower"
    assert [c["code"] for c in t["carryovers"]] == ["MTH 101"] and t["standing"] == "Carrying over courses"
    summary = U.result_summary(db, uni["hod"], uni["group"]["id"])
    ann = next(r for r in summary["rows"] if r["id"] == uni["ann"].user_id)
    assert ann["gpa"] == 3.0 and ann["failed"] == ["MTH 101"] and summary["all_released"]
    # next first semester, the failed course comes back as a carryover
    core.save_term(db, uni["admin"], None, {"session": "2027/2028", "name": "First Semester", "current": True})
    reg = U.registration(db, uni["ann"])
    assert [c["code"] for c in reg["carryovers"]] == ["MTH 101"]
    # the carryover is registered for her automatically, and she cannot leave it out
    assert [(r["code"], r["carryover"]) for r in reg["registered"]] == [("MTH 101", True)]
    refused(lambda: U.save_registration(db, uni["ann"], None, [uni["csc101"]["id"]]), 400)
    out = U.save_registration(db, uni["ann"], None, [uni["mth101"]["id"]])
    assert out["registered"][0]["carryover"]
    # sponsors see the CGPA too
    parent = core.create_parent(db, uni["admin"], {"name": "Mrs Ann", "email": "mum@vu.edu", "children": [uni["ann"].user_id]})
    home = parents.home(db, ctx_of(db, "mum@vu.edu"))
    assert home["institution"] == "university" and home["children"][0]["academics"]["cgpa"] == 3.0
    assert parent["created"]


def test_lecture_attendance_and_exam_eligibility(uni):
    db = uni["db"]
    _register_and_approve(uni, "ann", ["csc101"])
    cid = uni["csc101"]["id"]
    refused(lambda: U.save_course_register(db, uni["other"], cid, "2026-10-05", {}), 403)
    for day, status in (("2026-10-05", "present"), ("2026-10-06", "absent"), ("2026-10-07", "absent"), ("2026-10-08", "present")):
        U.save_course_register(db, uni["lecturer"], cid, day, {uni["ann"].user_id: status})
    reg = U.course_register(db, uni["lecturer"], cid, "2026-10-08")
    assert reg["students"][0]["rate"] == 50 and not reg["students"][0]["eligible"]
    assert not U.course_sheet(db, uni["lecturer"], cid)["rows"][0]["eligible"]
    assert [c["code"] for c in U.my_courses(db, uni["lecturer"])] == ["CSC 101", "MTH 101"]


def test_overview_inbox_shows_university_approvals(uni):
    db = uni["db"]
    U.save_registration(db, uni["ann"], None, [uni["csc101"]["id"]])
    assert any(i["kind"] == "registration" for i in overview.inbox(db, uni["adviser"]))
    U.decide_registration(db, uni["adviser"], uni["ann"].user_id, "approved")
    U.save_course_scores(db, uni["lecturer"], uni["csc101"]["id"], [{"id": uni["ann"].user_id, "ca": 20, "exam": 40}])
    U.act_on_sheet(db, uni["lecturer"], uni["csc101"]["id"], "submit")
    assert any(i["kind"] == "result_sheets" for i in overview.inbox(db, uni["hod"]))
    assert "Semester" in overview.briefing(db, uni["admin"])["facts"][0]


# ---------------------------------------------------------------- office modules

def test_university_office_modules(uni):
    db, admin = uni["db"], uni["admin"]
    sid = uni["ann"].user_id
    rec = records.save_record(db, admin, "clearance", None, {"student": sid, "department": "Cleared", "library": "Owing"})
    assert rec["status"] == "In progress"
    done = records.save_record(db, admin, "clearance", rec["id"], {k: "Cleared" for k in
                               ("department", "faculty", "library", "bursary", "hostel", "student_affairs", "health")})
    assert done["status"] == "Cleared"
    slot = {"course": "CSC 101", "weekday": "Monday", "start": "09:00", "end": "11:00", "room": "LT1"}
    records.save_record(db, admin, "timetable", None, slot)
    refused(lambda: records.save_record(db, admin, "timetable", None, {**slot, "course": "MTH 101", "start": "10:00", "end": "12:00"}), 409)
    records.save_record(db, admin, "timetable", None, {**slot, "course": "MTH 101", "start": "11:00", "end": "12:00"})
    refused(lambda: records.save_record(db, admin, "timetable", None, {**slot, "course": "XYZ 999"}), 400)
    refused(lambda: records.save_record(db, admin, "pickup", None, {"student": sid, "person": "Uncle"}), 404)
    adm = records.save_record(db, admin, "admissions", None, {"name": "New Applicant", "programme": "B.Sc. Computer Science",
                                                             "utme_score": 260, "mode": "UTME"})
    assert adm["status"] == "Applied"


def test_nothing_crosses_between_universities(uni):
    db = uni["db"]
    other = make_school(db, "Other University", "ou")
    institution.save_settings(db, other["admin"], {"institution": "university"})
    core.save_term(db, other["admin"], None, {"session": "2026/2027", "name": "First Semester", "current": True})
    assert U.list_departments(db, other["admin"]) == []
    refused(lambda: U.course_sheet(db, other["admin"], uni["csc101"]["id"]), 404)
    refused(lambda: U.transcript(db, other["admin"], uni["ann"].user_id), 404)
    refused(lambda: U.save_registration(db, other["ann"], None, [uni["csc101"]["id"]]), 400)
