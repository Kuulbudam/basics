"""Custom roles. A school names its roles freely ("Bursar", "Head of Admin");
what a role may do is a level per module. The code only ever checks modules
and levels, never role names.

Levels: 0 none, 1 view, 2 edit, 3 approve (approve includes edit and view).
Scope (per person per role): '' whole school, 'section:<name>', 'class:<id>'.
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

V, E, A = VIEW, EDIT, APPROVE
ALL_VIEW = {k: V for k in MODULES if not MODULES[k][3]}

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

# What a teacher (instructor account) can do without any extra role.
TEACHER_DEFAULT = {"students": V, "attendance": E, "results": E, "timetable": V, "discipline": E,
                   "library": V}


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
        out.append((dict(TEACHER_DEFAULT), ""))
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
        elif kind == "section":
            allowed.update(r["id"] for r in c.query(
                "SELECT id FROM school_classes WHERE organization_id = ? AND section = ?",
                (ctx.org_id, value)))
    return allowed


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
