"""Demo data for Victory University as a university: faculties and
departments, the course catalogue, university roles and staff, this
semester's registrations, last semester's released results (so CGPAs and a
carryover exist), a result sheet waiting for the HoD, lecture attendance and a
sponsor. Called from app/seed.py."""

from __future__ import annotations

from app.core.context import Ctx
from app.core.db import Database
from app.school import core, institution, university as U
from app.services.auth import insert_user

DEPARTMENTS = [
    ("Computer Engineering", "CPE", "Faculty of Engineering", "B.Eng. Computer Engineering", 5),
    ("Electrical Engineering", "EEE", "Faculty of Engineering", "B.Eng. Electrical/Electronic Engineering", 5),
    ("Physics", "PHY", "Faculty of Science", "B.Sc. Physics", 4),
    ("Microbiology", "MCB", "Faculty of Science", "B.Sc. Microbiology", 4),
    ("Medicine", "MED", "College of Medicine", "MBBS Medicine and Surgery", 6),
    ("Anatomy", "ANA", "College of Medicine", "B.Sc. Anatomy", 4),
    ("Law", "LAW", "Faculty of Law", "LL.B. Law", 5),
    ("General Studies", "GST", "School of General Studies", "", 4),
]

# code, title, units, department, level, semester, lecturer name (or None)
COURSES = [
    ("GST 111", "Communication in English", 2, "General Studies", "100", "First", "Dr. Musa", "Required"),
    ("GST 112", "Nigerian Peoples and Culture", 2, "General Studies", "100", "Second", "Dr. Musa", "Required"),
    ("CPE 101", "Introduction to Computer Engineering", 2, "Computer Engineering", "100", "First", None, "Core"),
    ("EEE 101", "Basic Electrical Engineering", 3, "Electrical Engineering", "100", "First", None, "Core"),
    ("MTH 101", "Elementary Mathematics I", 3, "Electrical Engineering", "100", "First", None, "Core"),
    ("PHY 101", "General Physics I", 3, "Physics", "100", "First", "Dr. Okafor", "Core"),
    ("CPE 201", "Digital Logic Design", 3, "Computer Engineering", "200", "First", None, "Core"),
    ("GET 201", "Engineering Mechanics I", 3, "Electrical Engineering", "200", "First", "Dr. Okafor", "Core"),
    ("PHY 201", "Classical Mechanics", 3, "Physics", "200", "First", "Dr. Okafor", "Core"),
    ("MED 201", "Human Physiology I", 4, "Medicine", "200", "First", "Dr. Eze", "Core"),
    ("EEE 202", "Electric Circuits II", 3, "Electrical Engineering", "200", "Second", "Dr. Okafor", "Core"),
    ("MTH 202", "Engineering Mathematics II", 3, "Electrical Engineering", "200", "Second", None, "Core"),
    ("EEE 301", "Electromagnetic Fields", 3, "Electrical Engineering", "300", "First", "Dr. Okafor", "Core"),
    ("EEE 305", "Signals and Systems", 3, "Electrical Engineering", "300", "First", None, "Core"),
    ("EEE 307", "Renewable Energy Systems", 2, "Electrical Engineering", "300", "First", None, "Elective"),
    ("PHY 301", "Quantum Mechanics I", 3, "Physics", "300", "First", "Dr. Okafor", "Core"),
    ("MCB 301", "Microbial Physiology", 3, "Microbiology", "300", "First", None, "Core"),
    ("ANA 301", "Gross Anatomy I", 4, "Medicine", "300", "First", "Dr. Eze", "Core"),
    ("CPE 401", "Microprocessor Systems", 3, "Computer Engineering", "400", "First", None, "Core"),
    ("MCB 401", "Industrial Microbiology", 3, "Microbiology", "400", "First", None, "Core"),
    ("LAW 101", "Legal Methods", 4, "Law", "100", "First", None, "Core"),
    ("LAW 501", "Law of Evidence", 4, "Law", "500", "First", None, "Core"),
]

STAFF = [
    # name, email, account, role template, scope
    ("Prof. Chidi Okonkwo", "vc@victory.edu", "staff", "Vice-Chancellor", ""),
    ("Mrs. Funke Bello", "registrar@victory.edu", "staff", "Registrar", ""),
    ("Mr. Emeka Obi", "bursar@victory.edu", "staff", "Bursar", ""),
    ("Prof. Hauwa Sani", "dean.eng@victory.edu", "instructor", "Dean of Faculty", "faculty:Faculty of Engineering"),
    ("Dr. Ade Lawal", "hod.eee@victory.edu", "instructor", "Head of Department", "department:Electrical Engineering"),
    ("Mrs. Ruth Danjuma", "adviser.eee@victory.edu", "instructor", "Level Adviser", "department:Electrical Engineering"),
]


def _ctx(db: Database, email: str) -> Ctx:
    r = db.one("SELECT * FROM users WHERE email = ?", (email,))
    return Ctx(user_id=r["id"], org_id=r["organization_id"], role=r["role"], name=r["name"], email=r["email"])


def seed(db: Database, org_id: str, admin: Ctx, password: str, accounts: list) -> None:
    institution.save_settings(db, admin, {"institution": "university"})
    for name, code, faculty, programme, years in DEPARTMENTS:
        U.save_department(db, admin, None, {"name": name, "code": code, "faculty": faculty, "programme": programme,
                                            "duration_years": years})
    prev = core.save_term(db, admin, None, {"session": "2025/2026", "name": "Second Semester", "starts_on": "2026-03-02",
                                            "ends_on": "2026-07-31"})
    now = core.save_term(db, admin, None, {"session": "2026/2027", "name": "First Semester", "starts_on": "2026-10-05",
                                           "ends_on": "2027-02-26", "current": True})

    roles = {}
    for _, _, _, template, _ in STAFF:
        if template not in roles:
            roles[template] = core.save_role(db, admin, None, name=template, template=template)
    for name, email, account, template, scope in STAFF:
        core.create_staff(db, admin, {"name": name, "email": email, "account": account,
                                      "roles": [{"id": roles[template]["id"], "scope": scope}]})
        accounts.append((template, email, "Victory University"))
    # demo accounts sign in with the demo password, not a temporary one
    from app.core import security
    db.execute("UPDATE users SET password_hash = ?, must_change_password = 0 WHERE organization_id = ? AND must_change_password = 1",
               (security.hash_password(password), org_id))

    names = {r["name"]: r["id"] for r in db.query("SELECT id, name FROM users WHERE organization_id = ?", (org_id,))}
    course = {}
    for code, title, units, dept, level, sem, lecturer, kind in COURSES:
        course[code] = U.save_course(db, admin, None, {"code": code, "title": title, "units": units, "department": dept,
                                                       "level": level, "semester": sem, "kind": kind,
                                                       "lecturer_id": names.get(lecturer) if lecturer else None})["id"]

    adviser = names["Mrs. Ruth Danjuma"]
    students = db.query("SELECT id, name, department, level FROM users WHERE organization_id = ? AND role = 'student'", (org_id,))
    for i, s in enumerate(students):
        entry = 2026 - (int(s["level"] or 100) // 100)
        core.save_student_profile(db, admin, s["id"], {
            "department": s["department"], "level": s["level"], "entry_mode": "Direct Entry" if i % 5 == 4 else "UTME",
            "entry_session": f"{entry}/{entry + 1}",
            "adviser_id": adviser if s["department"] == "Electrical Engineering" else None})

    okafor = _ctx(db, "okafor@victory.edu")
    hod, dean, vc = _ctx(db, "hod.eee@victory.edu"), _ctx(db, "dean.eng@victory.edu"), _ctx(db, "vc@victory.edu")
    eee300 = [s for s in students if s["department"] == "Electrical Engineering" and s["level"] == "300"]

    # ---- last semester (when they were in 200 level): released results, one failed course
    for s in eee300:
        U.save_registration(db, admin, s["id"], [course["EEE 202"], course["MTH 202"]], prev["id"])
    scores = {"Steward Okon": {"EEE 202": (24, 49), "MTH 202": (21, 40)},
              "Peter Obi": {"EEE 202": (15, 33), "MTH 202": (9, 23)}}
    for code in ("EEE 202", "MTH 202"):
        rows = [{"id": s["id"], "ca": scores.get(s["name"], {}).get(code, (18, 40))[0],
                 "exam": scores.get(s["name"], {}).get(code, (18, 40))[1]} for s in eee300]
        U.save_course_scores(db, admin, course[code], rows, prev["id"])
        U.act_on_sheet(db, admin, course[code], "submit", term_id=prev["id"])
        for who in (hod, dean, vc):
            U.act_on_sheet(db, who, course[code], "approve", term_id=prev["id"])

    # ---- this semester: everyone registered for their level's courses
    offered = db.query("SELECT id, department, level, kind FROM academic_courses WHERE organization_id = ? AND semester IN ('First', 'Both')",
                       (org_id,))
    pending_student = None
    for s in students:
        mine = [c["id"] for c in offered if c["level"] == s["level"] and (c["department"] == s["department"] or c["kind"] == "Required")]
        if not mine:
            continue
        if s["name"] == "Tobi Adeyemi":     # this one waits for the level adviser
            U.save_registration(db, _ctx(db, db.scalar("SELECT email FROM users WHERE id = ?", (s["id"],))), None, mine)
            pending_student = db.scalar("SELECT email FROM users WHERE id = ?", (s["id"],))
            continue
        U.save_registration(db, admin, s["id"], mine)

    # EEE 301: scores in and submitted, waiting for the HoD; a week of registers
    rows = [{"id": s["id"], "ca": 22 if s["name"] == "Steward Okon" else 17, "exam": 51 if s["name"] == "Steward Okon" else 38}
            for s in eee300]
    U.save_course_scores(db, okafor, course["EEE 301"], rows)
    U.act_on_sheet(db, okafor, course["EEE 301"], "submit")
    for day, absent in (("2026-10-06", ()), ("2026-10-08", ("Peter Obi",)), ("2026-10-13", ("Peter Obi",)), ("2026-10-15", ())):
        U.save_course_register(db, okafor, course["EEE 301"], day,
                               {s["id"]: "absent" if s["name"] in absent else "present" for s in eee300})
    # PHY 301: scores half entered by the lecturer
    phy300 = [s for s in students if s["department"] == "Physics" and s["level"] == "300"]
    if phy300:
        U.save_course_scores(db, okafor, course["PHY 301"], [{"id": phy300[0]["id"], "ca": 26, "exam": 55}])

    # a sponsor for Steward
    steward = next((s for s in students if s["name"] == "Steward Okon"), None)
    if steward:
        with db.tx() as c:
            insert_user(c, org_id=org_id, role="parent", name="Mrs. Grace Okon", email="sponsor.okon@victory.edu", password=password)
        sponsor = db.scalar("SELECT id FROM users WHERE email = 'sponsor.okon@victory.edu'")
        db.execute("INSERT INTO guardians (parent_id, student_id, organization_id, relation, phone, created_at) "
                   "VALUES (?, ?, ?, 'Mother', '', ?)", (sponsor, steward["id"], org_id, now["starts_on"]))
        accounts.append(("Sponsor", "sponsor.okon@victory.edu", "Victory University"))
    if pending_student:
        accounts.append(("Student (registration waiting)", pending_student, "Victory University"))
