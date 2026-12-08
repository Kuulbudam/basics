"""Demo data that shows how Basics is meant to work.

Two schools (to prove that schools cannot see each other), a rogue learner,
lesson notes with their exploded views and Basics Thread, quizzes and a theory
test, and student submissions that were diagnosed by the engine.

Every demo account uses the password in DEMO_PASSWORD. Demo content is always
generated with the offline demo engine, whatever BASICS_PROVIDER says, so
seeding is instant and free."""

import re
import hashlib

from app.core import security
from app.core.context import Ctx
from app.core.db import Database, dumps, iso, new_id
from app.engine import BasicsEngine, get_engine, set_engine
from app.engine.providers.mock import MockProvider
from app.engine.settings import EngineSettings
from app.services import assessments, courses, jobs, notes, notifications, orgs, pipeline
from app.services.auth import insert_user
from app.services.people import _next_matric, get_org_in

DEMO_PASSWORD = "basics-demo-1"

SKULL_NOTE = (
    "The human skull is the bony framework of the head. It has two main parts: the cranium, which "
    "encloses and protects the brain, and the facial bones, which shape the face and anchor the muscles "
    "used for chewing and expression.\n\n"
    "In an adult, the cranial bones are joined by immovable joints called sutures. At the base of the "
    "cranium, the foramen magnum lets the spinal cord pass up to the brain. The mandible is the only "
    "skull bone that moves."
)

MOTION_NOTE = (
    "Velocity is the rate of change of displacement with time. It is a vector, so it has both magnitude "
    "and direction, and it is measured in metres per second.\n\n"
    "Newton's second law says force equals mass times acceleration, and acceleration is the rate of "
    "change of velocity. Units matter: you can only add quantities that have the same unit, and the "
    "unit of force is the newton."
)

PHOTO_NOTE = (
    "Photosynthesis is the process by which plants turn light into chemical energy. It happens in the "
    "chloroplasts, where chlorophyll absorbs sunlight. Water and carbon dioxide are combined to make "
    "glucose and oxygen, and the oxygen is released through the stomata."
)

OHM_NOTE = (
    "Ohm's law says the current through a conductor is proportional to the voltage across it. "
    "Resistance is the constant of proportionality, measured in ohms."
)

STUDENTS = [
    ("Stella Adeyemi", "300", "Medicine"), ("Joseph Jerome", "100", "Computer Engineering"),
    ("Cynthia Kosi", "300", "Microbiology"), ("Amaya Shana", "500", "Law"),
    ("Steward Okon", "300", "Electrical Engineering"), ("Li Wei", "200", "Computer Engineering"),
    ("Anna James", "300", "Physics"), ("Tobi Adeyemi", "100", "Electrical Engineering"),
    ("Ngozi Eze", "200", "Physics"), ("James Miller", "400", "Computer Engineering"),
    ("Peter Obi", "300", "Electrical Engineering"), ("Fatima Bello", "200", "Medicine"),
    ("Ibrahim Musa", "100", "Law"), ("Grace Eke", "400", "Microbiology"),
]

DEPARTMENT_COURSES = {
    "Computer Engineering": ["GET 201", "GST 115"], "Electrical Engineering": ["GET 201", "GET 202", "GST 115"],
    "Microbiology": ["PSD 301", "GST 115"], "Law": ["GST 115"],
    "Physics": ["GET 201", "GET 202"], "Medicine": ["PSD 301", "GET 201", "GST 115"],
}

QUIZ_VELOCITY = [
    ("What is the formula for velocity?", ["v = d \u00d7 t", "v = d \u00f7 t", "v = d + t", "v = t \u00f7 d"], 1, "Velocity"),
    ("Which law links force, mass and acceleration?", ["First law of motion", "Second law of motion", "Third law of motion", "Law of gravitation"], 1, "Newton's Second Law"),
    ("What is the SI unit of force?", ["Joule", "Watt", "Newton", "Pascal"], 2, "Units"),
    ("Distance doubles and time stays the same. What happens to velocity?", ["It halves", "It doubles", "It stays the same", "It quadruples"], 1, "Velocity"),
]

QUIZ_SKELETON = [
    ("What does the cranium protect?", ["The heart", "The brain", "The lungs", "The spinal cord"], 1, "Cranium"),
    ("What joins the cranial bones in an adult?", ["Hinges", "Sutures", "Muscles", "Cartilage pads"], 1, "Sutures"),
    ("Which skull bone is the only one that moves?", ["Mandible", "Maxilla", "Frontal bone", "Occipital bone"], 0, "Mandible"),
]


def _mcq(items):
    return [{"t": "Multiple choice", "q": q, "options": o, "answer": a, "concept": k, "c": [["Correct option", "1"]], "r": False}
            for q, o, a, k in items]


def _ctx(db: Database, email: str) -> Ctx:
    r = db.one("SELECT * FROM users WHERE email = ?", (email,))
    return Ctx(user_id=r["id"], org_id=r["organization_id"], role=r["role"], name=r["name"], email=r["email"])


def _add_user(c, org_id, role, name, email, level=None, dept=None):
    matric = None
    if role == "student":
        matric = _next_matric(c, get_org_in(c, org_id), dept)
    return insert_user(c, org_id=org_id, role=role, name=name, email=email, password=DEMO_PASSWORD,
                       level=level, department=dept, matric=matric)


def _email(name: str, domain: str) -> str:
    return name.lower().replace("dr. ", "").replace(" ", ".") + "@" + domain


def _tables_in_creation_order() -> list[str]:
    from app.core.migrations import MIGRATIONS
    names: list[str] = []
    for _, statements in MIGRATIONS:
        for sql in statements:
            if isinstance(sql, str):
                for name in re.findall(r"CREATE TABLE(?: IF NOT EXISTS)?\s+(\w+)", sql):
                    if name not in names:
                        names.append(name)
    return names


def wipe(db: Database) -> None:
    """Empty every table, children before parents, so foreign keys never complain."""
    with db.tx() as c:
        for table in reversed(_tables_in_creation_order()):
            if table not in ("schema_migrations", "app_meta"):
                c.execute(f"DELETE FROM {table}")


def seed_demo(db: Database, *, with_basics: bool = True) -> dict:
    """Create the demo data. Returns a list of accounts for the printout."""
    previous = get_engine()
    demo_engine = BasicsEngine(provider=MockProvider(), settings=EngineSettings(provider="mock"))
    set_engine(demo_engine)
    jobs.set_inline(True)

    try:
        return _seed(db, with_basics)
    finally:
        jobs.set_inline(False)
        set_engine(previous)


def _seed(db: Database, with_basics: bool) -> dict:
    accounts = []

    # ------------------------------------------------------------ Victory University
    school = orgs.create_school(
        db, name="Victory University", admin_name="Dr. Adaeze Nwosu",
        admin_email="admin@victory.edu", admin_password=DEMO_PASSWORD, enforce_password_rules=False, matric_prefix="VUG")
    org_id = school["organization_id"]
    db.execute("UPDATE users SET must_change_password = 0 WHERE organization_id = ?", (org_id,))
    accounts.append(("Admin", "admin@victory.edu", "Victory University"))

    with db.tx() as c:
        instructors = {}
        for name, dept in [("Dr. Okafor", "Physics"), ("Dr. Eze", "Anatomy"), ("Dr. Musa", "English")]:
            email = _email(name, "victory.edu")
            instructors[name] = _add_user(c, org_id, "instructor", name, email, None, dept)
            accounts.append(("Instructor", email, "Victory University"))

        student_ids = {}
        for name, level, dept in STUDENTS:
            email = _email(name, "victory.edu")
            student_ids[name] = (_add_user(c, org_id, "student", name, email, level, dept), dept)
        accounts.append(("Student", "stella.adeyemi@victory.edu", "Victory University"))

    admin = _ctx(db, "admin@victory.edu")
    course_ids = {}
    for code, title, teacher, n, sched in [
        ("GET 201", "Engineering Mechanics I", "Dr. Okafor", 45, [["Tue", "14:00", "Hall A"], ["Wed", "13:00", "Lab 2"]]),
        ("GET 202", "Circuit Analysis", "Dr. Okafor", 36, [["Mon", "10:00", "Room 5"]]),
        ("PSD 301", "Introduction to Anatomy", "Dr. Eze", 40, [["Thu", "09:00", "Hall B"], ["Fri", "11:00", "Hall B"]]),
        ("GST 115", "Use of English", "Dr. Musa", 24, [["Wed", "16:00", "Room 2"]]),
    ]:
        course_ids[code] = courses.save_course(
            db, admin, code=code, title=title, instructor_id=instructors[teacher],
            lessons_total=n, schedule=sched)["id"]

    with db.tx() as c:
        for name, (uid, dept) in student_ids.items():
            for code in DEPARTMENT_COURSES[dept]:
                c.execute("INSERT INTO enrollments (course_id, user_id, created_at) VALUES (?, ?, ?)",
                          (course_ids[code], uid, iso()))

    okafor, eze = _ctx(db, "okafor@victory.edu"), _ctx(db, "eze@victory.edu")

    # ------------------------------------------------------------ lesson notes
    skull = notes.create_note(
        db, eze, title="The Human Skull", body=SKULL_NOTE, course_id=course_ids["PSD 301"],
        subject="Anatomy", module="Module 4: The Skeletal System", status="published",
        meta={"diagram": "skull", "goals": ["Name the six key parts", "Explain what the cranium protects",
                                              "Say why sutures are fixed in adults"]},
        generate=with_basics)
    motion = notes.create_note(
        db, okafor, title="Velocity and Newton's Second Law", body=MOTION_NOTE, course_id=course_ids["GET 201"],
        subject="Physics", module="Module 2: Motion", status="published",
        meta={"goals": ["Find velocity from distance and time", "State Newton's second law",
                         "Use the right unit for every answer"]}, generate=with_basics)
    notes.create_note(
        db, okafor, title="Ohm's Law", body=OHM_NOTE, course_id=course_ids["GET 202"],
        subject="Electricity", module="Module 1: Circuits", status="draft")

    # ------------------------------------------------------------ tests
    quiz2 = assessments.save_test(
        db, okafor, course_id=course_ids["GET 201"], title="GET 201 Quiz 2: Velocity", kind="Quiz",
        status="Published", questions=_mcq(QUIZ_VELOCITY))
    theory = assessments.save_test(
        db, okafor, course_id=course_ids["GET 201"], title="GET 201 Theory Test 1", kind="Test",
        status="Published", settings={"late_penalty": True}, questions=[
            {"t": "Calculation", "q": "A car travels 100 m in 20 s. Calculate its velocity.", "r": True,
             "c": [["Correct formula", "1"], ["Correct substitution", "1"], ["Correct answer with unit", "1"]]},
            {"t": "Calculation", "q": "A 5 kg object accelerates at 2 m/s\u00b2. Calculate the force on it.", "r": False,
             "c": [["Correct law", "1"], ["Correct substitution", "1"], ["Answer in newtons", "1"]]},
            {"t": "Theory", "q": "Explain why you cannot add 5 kg and 2 m/s\u00b2.", "r": False,
             "c": [["Key idea", "2"], ["Example", "1"]]},
        ])
    skeleton = assessments.save_test(
        db, eze, course_id=course_ids["PSD 301"], title="PSD 301 Quiz 1: The Skeleton", kind="Quiz",
        status="Published", questions=_mcq(QUIZ_SKELETON))
    assessments.save_test(
        db, okafor, course_id=course_ids["GET 201"], title="GET 201 Resistors and Capacitors", kind="Test",
        status="Draft", questions=[{"t": "Theory", "q": "State Ohm's law.", "c": [["Correct statement", "2"]], "r": False}])

    # ------------------------------------------------------------ submissions (diagnosed by the engine)
    def pattern(name: str, count: int, correct: list[int]) -> list[dict]:
        h = int(hashlib.sha1(name.encode(), usedforsecurity=False).hexdigest(), 16)
        out = []
        for i in range(count):
            right = correct[i]
            wrong = (right + 1 + (h >> i) % 2) % 4
            out.append({"q": i, "choice": right if (h >> (i * 3)) % 3 else wrong, "text": ""})
        return out

    for name, (uid, dept) in student_ids.items():
        who = _ctx(db, _email(name, "victory.edu"))
        enrolled = DEPARTMENT_COURSES[dept]

        if "GET 201" in enrolled:
            answers = ([{"q": 0, "choice": 0, "text": ""}, {"q": 1, "choice": 1, "text": ""},
                        {"q": 2, "choice": 2, "text": ""}, {"q": 3, "choice": 1, "text": ""}]
                       if name == "Stella Adeyemi" else pattern(name, 4, [1, 1, 2, 1]))
            assessments.submit_answers(db, who, quiz2["id"], answers)

        if "PSD 301" in enrolled:
            assessments.submit_answers(db, who, skeleton["id"], pattern(name + "s", 3, [1, 1, 0]))

    # a couple of typed theory-test answers so the instructor has written work to review
    for name, work in [("Steward Okon", "v = 100 * 20\nv = 2000 m/s"), ("Li Wei", "v = 100 / 20\nv = 5 m/s")]:
        assessments.submit_answers(
            db, _ctx(db, _email(name, "victory.edu")), theory["id"],
            [{"q": 0, "text": work}, {"q": 1, "text": "m = 5, a = 2\nF = m + a\nF = 7 N"}, {"q": 2, "text": ""}])

    # grade a few written submissions so progress and analytics have data
    for sub in assessments.list_submissions(db, okafor):
        if sub["status"] == "Ungraded" and sub["student_name"] == "Li Wei":
            assessments.grade_submission(db, okafor, sub["id"], 0.78, "Good method. Check your units.")

    notifications.create_announcement(
        db, okafor, course_ids=[course_ids["GET 201"]], title="Lab session moved",
        body="The Wednesday lab session has moved to Friday at 11:00.")

    # ------------------------------------------------------------ Victory University's registry, courses and results
    from app import seed_university
    seed_university.seed(db, org_id, admin, DEMO_PASSWORD, accounts)

    # ------------------------------------------------------------ Riverside College (a second school)
    school2 = orgs.create_school(
        db, name="Riverside College", admin_name="Mr. Daniel Cole",
        admin_email="admin@riverside.edu", admin_password=DEMO_PASSWORD, enforce_password_rules=False, matric_prefix="RVC")
    org2 = school2["organization_id"]
    db.execute("UPDATE users SET must_change_password = 0 WHERE organization_id = ?", (org2,))
    accounts.append(("Admin", "admin@riverside.edu", "Riverside College"))

    with db.tx() as c:
        teacher2 = _add_user(c, org2, "instructor", "Ms. Hart", "hart@riverside.edu", None, "Science")
        pupil = _add_user(c, org2, "student", "Zane Parker", "zane.parker@riverside.edu", "100", "Science")
    accounts += [("Instructor", "hart@riverside.edu", "Riverside College"),
                 ("Student", "zane.parker@riverside.edu", "Riverside College")]
    admin2 = _ctx(db, "admin@riverside.edu")
    sci = courses.save_course(db, admin2, code="SCI 101", title="General Science", instructor_id=teacher2,
                              lessons_total=20, schedule=[["Mon", "09:00", "Lab 1"]])
    db.execute("INSERT INTO enrollments (course_id, user_id, created_at) VALUES (?, ?, ?)", (sci["id"], pupil, iso()))
    notes.create_note(db, _ctx(db, "hart@riverside.edu"), title="Photosynthesis", body=PHOTO_NOTE,
                      course_id=sci["id"], subject="Science", status="published", generate=with_basics)

    # ------------------------------------------------------------ a rogue learner
    with db.tx() as c:
        insert_user(c, org_id=None, role="rogue", name="Tunde Bakare", email="tunde@example.com", password=DEMO_PASSWORD)
    accounts.append(("Rogue learner", "tunde@example.com", "(no school)"))
    notes.create_note(db, _ctx(db, "tunde@example.com"), title="Photosynthesis notes", body=PHOTO_NOTE,
                      subject="Biology", generate=with_basics)

    return {"password": DEMO_PASSWORD, "accounts": accounts}
