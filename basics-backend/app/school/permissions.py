"""Custom roles. A school names its roles freely ("Bursar", "Head of Admin");
what a role may do is a level per module. The code only ever checks modules
and levels, never role names.

Levels: 0 none, 1 view, 2 edit, 3 approve (approve includes edit and view).
Scope (per person per role): '' whole school, 'section:<name>', 'class:<id>',
and for universities 'faculty:<name>' and 'department:<name>'.
"""

from __future__ import annotations

from app.core.context import Ctx
from app.core.db import Conn, loads
from app.core.errors import forbidden

NONE, VIEW, EDIT, APPROVE = 0, 1, 2, 3
LEVEL_NAMES = {NONE: "none", VIEW: "view", EDIT: "edit", APPROVE: "approve"}
LEVEL_BY_NAME = {v: k for k, v in LEVEL_NAMES.items()}

# key: (label, group, description, sensitive)
MODULES: dict[str, tuple[str, str, str, bool]] = {
    "people": ("Staff and roles", "People", "Create staff accounts, assign roles, staff directory", False),
    "students": ("Students and parents", "People", "Student records, classes, parent accounts", False),
    "admissions": ("Admissions", "People", "Applications, entrance exams, offers", False),
    "hr": ("HR and leave", "People", "Staff profiles, contracts, leave approvals", False),
    "fees": ("Fees and payments", "Money", "Fee items, invoices, payments, receipts, debtors", False),
    "finance": ("Expenses and budgets", "Money", "Expense requests, approvals, spending reports", False),
    "payroll": ("Payroll", "Money", "Salaries, payslips, payroll runs", False),
    "courses": ("Courses and registration", "Academics", "Course catalogue, departments, course registration approvals", False),
    "attendance": ("Attendance", "Academics", "Class registers and absence alerts", False),
    "results": ("Results and report cards", "Academics", "Scores, broadsheets, report cards", False),
    "timetable": ("Timetable", "Academics", "Class and teacher timetables", False),
    "library": ("Library", "Campus", "Books, loans and returns", False),
    "inventory": ("Store and inventory", "Campus", "Stock, issues, reorder levels", False),
    "boarding": ("Boarding", "Campus", "Hostel allocation and exeat", False),
    "transport": ("Transport", "Campus", "Bus routes and riders", False),
    "security": ("Security and gate", "Campus", "Visitor log and pick-up persons", False),
    "facilities": ("Facilities", "Campus", "Maintenance requests", False),
    "discipline": ("Behaviour", "Welfare", "Commendations, incidents, sanctions", False),
    "counselling": ("Counselling", "Welfare", "Private case notes and referrals", True),
    "health": ("Health", "Welfare", "Allergies, medication, sick bay", True),
    "sen": ("Special needs", "Welfare", "Learning plans and accommodations", True),
    "communication": ("Announcements", "School", "Messages to staff, students and parents", False),
    "reports": ("School overview", "School", "Dashboard, AI briefing and school-wide reports", False),
    "audit": ("Audit log", "School", "Who did what, and when", False),
}

# Modules that only make sense for one kind of institution.
ONLY = {"courses": "university"}
# How a university names the same module.
UNIVERSITY_LABELS = {
    "students": ("Students and sponsors", "Student records, departments, levels, sponsor accounts"),
    "attendance": ("Lecture attendance", "Attendance per course and exam eligibility"),
    "results": ("Results and transcripts", "Score sheets, HoD, Dean and Senate approval, GPA, transcripts"),
    "timetable": ("Lecture timetable", "Lecture slots, venues and lecturers"),
    "boarding": ("Hostels", "Hall allocation and exeat"),
    "admissions": ("Admissions", "UTME/Direct Entry applicants, screening, admission offers"),
    "communication": ("Announcements", "Messages to staff, students and sponsors"),
    "reports": ("University overview", "Dashboard, AI briefing and university-wide reports"),
}


def modules_for(kind: str) -> dict[str, tuple[str, str, str, bool]]:
    out = {}
    for key, (label, group, desc, sensitive) in MODULES.items():
        if ONLY.get(key, kind) != kind:
            continue
        if kind == "university" and key in UNIVERSITY_LABELS:
            label, desc = UNIVERSITY_LABELS[key]
        out[key] = (label, group, desc, sensitive)
    return out


V, E, A = VIEW, EDIT, APPROVE
ALL_VIEW = {k: V for k in MODULES if not MODULES[k][3] and k not in ONLY}
UNI_VIEW = {k: V for k in MODULES if not MODULES[k][3]}

TEMPLATES: dict[str, dict] = {
    "Principal": {**ALL_VIEW, "fees": A, "finance": A, "payroll": A, "hr": A, "results": A,
                  "discipline": A, "admissions": A, "communication": E, "reports": A, "audit": V,
                  "people": V, "boarding": V},
    "Vice Principal (Academics)": {"students": V, "attendance": V, "results": A, "timetable": E,
                                   "reports": V, "communication": E},
    "Vice Principal (Admin)": {"students": V, "attendance": V, "discipline": A, "security": V,
                               "facilities": E, "communication": E, "reports": V},
    "Head of Department": {"students": V, "attendance": V, "results": E, "timetable": V},
    "Bursar": {"students": V, "fees": E, "finance": V, "communication": E},
    "Accountant": {"fees": V, "finance": E, "payroll": E, "reports": V},
    "HR Officer": {"people": E, "hr": A, "payroll": V},
    "School Administrator": {"students": E, "admissions": E, "communication": E, "security": V,
                             "timetable": V, "facilities": V},
    "Admissions Officer": {"admissions": E, "students": E},
    "Registrar": {"students": E, "results": V, "admissions": V},
    "Exams Officer": {"students": V, "results": E, "timetable": E},
    "Counsellor": {"students": V, "counselling": E, "discipline": V, "attendance": V, "results": V},
    "Special Needs Coordinator": {"students": V, "sen": E, "results": V, "attendance": V},
    "Boarding / House Staff": {"students": V, "boarding": E, "health": V},
    "School Nurse": {"students": V, "health": E},
    "Store Manager": {"inventory": E},
    "Librarian": {"library": E, "students": V},
    "ICT Administrator": {"people": V, "facilities": E},
    "Lab Technician": {"inventory": E},
    "Facilities Manager": {"facilities": E, "inventory": V},
    "Security": {"security": E, "students": V},
    "Transport Manager": {"transport": E, "students": V},
    "Catering Manager": {"inventory": E, "health": V},
    "Proprietor": {**ALL_VIEW, "fees": A, "finance": A, "payroll": A, "reports": A, "audit": V},
    "Auditor": {"fees": V, "finance": V, "payroll": V, "audit": V, "reports": V},
}

# University roles. The scope a role usually gets is in UNIVERSITY_SCOPES:
# a Dean covers a faculty, a Head of Department a department.
UNIVERSITY_TEMPLATES: dict[str, dict] = {
    "Vice-Chancellor": {**UNI_VIEW, "fees": A, "finance": A, "payroll": A, "hr": A, "results": A, "courses": A,
                        "admissions": A, "discipline": A, "communication": E, "reports": A, "audit": V},
    "Deputy Vice-Chancellor (Academic)": {"students": V, "courses": A, "results": A, "attendance": V, "timetable": E,
                                          "admissions": V, "reports": V, "communication": E},
    "Deputy Vice-Chancellor (Administration)": {"people": V, "hr": A, "discipline": A, "security": V, "facilities": E,
                                                "boarding": V, "communication": E, "reports": V},
    "Registrar": {"people": E, "students": A, "admissions": A, "courses": V, "results": V, "hr": V,
                  "communication": E, "reports": V, "audit": V},
    "Deputy Registrar (Academic Affairs)": {"students": E, "courses": E, "results": V, "admissions": E, "timetable": E},
    "Senate (results approval)": {"students": V, "courses": V, "results": A, "reports": V},
    "Bursar": {"students": V, "fees": A, "finance": A, "payroll": V, "reports": V, "communication": E},
    "Deputy Bursar / Accountant": {"fees": E, "finance": E, "payroll": E, "reports": V},
    "Dean of Faculty": {"students": V, "courses": A, "results": A, "attendance": V, "timetable": V, "reports": V,
                        "communication": E},
    "Faculty Officer": {"students": E, "courses": E, "results": V, "timetable": E},
    "Head of Department": {"students": V, "courses": A, "results": A, "attendance": V, "timetable": E},
    "Departmental Exam Officer": {"students": V, "courses": V, "results": E, "timetable": E},
    "Level Adviser": {"students": V, "courses": A, "results": V, "attendance": V},
    "Admissions Officer": {"admissions": E, "students": E},
    "Dean of Student Affairs": {"students": V, "discipline": A, "boarding": A, "communication": E},
    "Hall Warden / Porter": {"students": V, "boarding": E, "security": V},
    "Director of Health Services": {"students": V, "health": E},
    "Student Counsellor": {"students": V, "counselling": E, "discipline": V},
    "Disability Support Officer": {"students": V, "sen": E, "results": V},
    "University Librarian": {"students": V, "library": A, "inventory": V},
    "Director of Works": {"facilities": A, "inventory": E},
    "Director of ICT": {"people": V, "facilities": E},
    "Chief Security Officer": {"students": V, "security": E},
    "Head of Establishments (HR)": {"people": E, "hr": A, "payroll": V},
    "Payroll Officer": {"people": V, "payroll": E},
    "Internal Auditor": {"fees": V, "finance": V, "payroll": V, "audit": V, "reports": V},
    "SIWES Coordinator": {"students": V, "courses": E},
    "Transport Officer": {"transport": E, "students": V},
    "Store Officer": {"inventory": E},
    "Pro-Chancellor / Council": {**UNI_VIEW, "finance": A, "reports": A, "audit": V},
}
UNIVERSITY_SCOPES = {"Dean of Faculty": "faculty", "Faculty Officer": "faculty", "Head of Department": "department",
                     "Departmental Exam Officer": "department", "Level Adviser": "class", "SIWES Coordinator": "department"}
SECONDARY_SCOPES = {"Head of Department": "section"}


def templates_for(kind: str) -> dict[str, dict]:
    return UNIVERSITY_TEMPLATES if kind == "university" else TEMPLATES


# What a teacher (instructor account) can do without any extra role. At a
# university, a lecturer enters scores and marks attendance only for the
# courses they are assigned (checked in app/school/university.py).
TEACHER_DEFAULT = {"students": V, "attendance": E, "results": E, "timetable": V, "discipline": E,
                   "library": V}
LECTURER_DEFAULT = {"students": V, "courses": V, "timetable": V, "library": V}


def clean_permissions(raw: dict | None) -> dict[str, int]:
    out: dict[str, int] = {}
    for key, level in (raw or {}).items():
        if key not in MODULES:
            continue
        if isinstance(level, str):
            level = LEVEL_BY_NAME.get(level.lower(), 0)
        try:
            level = max(NONE, min(APPROVE, int(level)))
        except (TypeError, ValueError):
            continue
        if level:
            out[key] = level
    return out


def grants(c: Conn, ctx: Ctx) -> list[tuple[dict[str, int], str]]:
    """Every (permissions, scope) pair this person holds."""
    if ctx.org_id is None:
        return []
    if ctx.role == "admin":
        return [({k: APPROVE for k in MODULES}, "")]
    out: list[tuple[dict[str, int], str]] = []
    if ctx.role == "instructor":
        from app.school.institution import is_university
        out.append((dict(LECTURER_DEFAULT if is_university(c, ctx.org_id) else TEACHER_DEFAULT), ""))
    if ctx.role in ("staff", "instructor"):
        for row in c.query(
            "SELECT r.permissions_json, sr.scope FROM staff_roles sr "
            "JOIN school_roles r ON r.id = sr.role_id "
            "WHERE sr.user_id = ? AND r.organization_id = ?", (ctx.user_id, ctx.org_id)):
            out.append((clean_permissions(loads(row["permissions_json"], {})), row["scope"] or ""))
    return out


def levels(c: Conn, ctx: Ctx) -> dict[str, int]:
    """Highest level per module across all of a person's roles."""
    best: dict[str, int] = {}
    for perms, _ in grants(c, ctx):
        for key, level in perms.items():
            best[key] = max(best.get(key, 0), level)
    return best


def need(c: Conn, ctx: Ctx, module: str, level: int = VIEW) -> None:
    if levels(c, ctx).get(module, 0) < level:
        word = {VIEW: "see", EDIT: "change", APPROVE: "approve"}[level]
        raise forbidden(f"Your role cannot {word} {MODULES[module][0].lower()}.")


def _classes_for_scope(c: Conn, org_id: str, kind: str, value: str) -> set[str]:
    column = {"section": "section", "faculty": "section", "department": "department"}[kind]
    return {r["id"] for r in c.query(f"SELECT id FROM school_classes WHERE organization_id = ? AND {column} = ?",
                                     (org_id, value))}


def has(c: Conn, ctx: Ctx, module: str, level: int = VIEW) -> bool:
    return levels(c, ctx).get(module, 0) >= level


def class_scope(c: Conn, ctx: Ctx, module: str, level: int = VIEW) -> set[str] | None:
    """Class ids this person may act on in `module` at `level`; None = all."""
    allowed: set[str] = set()
    for perms, scope in grants(c, ctx):
        if perms.get(module, 0) < level:
            continue
        if not scope:
            return None
        kind, _, value = scope.partition(":")
        if kind == "class":
            allowed.add(value)
        elif kind in ("section", "faculty", "department"):
            allowed.update(_classes_for_scope(c, ctx.org_id, kind, value))
    return allowed


def department_scope(c: Conn, ctx: Ctx, module: str, level: int = VIEW) -> set[str] | None:
    """Department names this person may act on in `module`; None = all."""
    allowed: set[str] = set()
    for perms, scope in grants(c, ctx):
        if perms.get(module, 0) < level:
            continue
        if not scope:
            return None
        kind, _, value = scope.partition(":")
        if kind == "department":
            allowed.add(value)
        elif kind in ("faculty", "section"):
            allowed.update(r["name"] for r in c.query(
                "SELECT name FROM departments WHERE organization_id = ? AND faculty = ?", (ctx.org_id, value)))
        elif kind == "class":
            dept = c.scalar("SELECT department FROM school_classes WHERE id = ? AND organization_id = ?", (value, ctx.org_id))
            if dept:
                allowed.add(dept)
    return allowed


def widest_scope(c: Conn, ctx: Ctx, module: str, level: int, department: str) -> str:
    """How far up a department this person's grant reaches for `module`:
    'school', 'faculty', 'department' or '' (not at all). Used for the
    results approval chain: HoD, then Dean, then Senate."""
    faculty = c.scalar("SELECT faculty FROM departments WHERE organization_id = ? AND name = ?", (ctx.org_id, department)) or ""
    best = ""
    rank = {"": 0, "department": 1, "faculty": 2, "school": 3}
    for perms, scope in grants(c, ctx):
        if perms.get(module, 0) < level:
            continue
        kind, _, value = scope.partition(":")
        got = ("school" if not scope else
               "faculty" if kind in ("faculty", "section") and value == faculty and faculty else
               "department" if kind == "department" and value == department else "")
        if rank[got] > rank[best]:
            best = got
    return best


def students_in_scope(c: Conn, ctx: Ctx, module: str, level: int = VIEW) -> set[str] | None:
    classes = class_scope(c, ctx, module, level)
    if classes is None:
        return None
    if not classes:
        return set()
    marks = ",".join("?" * len(classes))
    return {r["student_id"] for r in c.query(
        f"SELECT student_id FROM class_students WHERE class_id IN ({marks})", tuple(classes))}


def check_student(c: Conn, ctx: Ctx, module: str, student_id: str, level: int = VIEW) -> None:
    need(c, ctx, module, level)
    allowed = students_in_scope(c, ctx, module, level)
    if allowed is not None and student_id not in allowed:
        raise forbidden("That student is outside the classes your role covers.")


def check_class(c: Conn, ctx: Ctx, module: str, class_id: str, level: int = VIEW) -> None:
    need(c, ctx, module, level)
    allowed = class_scope(c, ctx, module, level)
    if allowed is not None and class_id not in allowed:
        raise forbidden("That class is outside your role's scope.")
