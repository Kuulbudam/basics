"""What kind of institution a school is, and the settings that follow from it.

A school is a "secondary" school (terms, classes, subjects, report cards,
parents) or a "university" (sessions and semesters, faculties and
departments, credit-bearing courses, registration, GPA/CGPA, transcripts,
sponsors). The type is stored in organizations.settings_json as
"institution"; everything else here is a per-school setting with a sensible
Nigerian default that the school can change.
"""

from __future__ import annotations

from app.core.context import Ctx, require_school
from app.core.db import Conn, Database, dumps, loads
from app.core.errors import bad_request
from app.services.auth import audit

KINDS = ("secondary", "university")

# Secondary: WAEC-style letter grades on a 100-point total.
SECONDARY_GRADES = [(70, "A"), (60, "B"), (50, "C"), (45, "D"), (40, "E"), (0, "F")]
# University: the NUC five-point scale (grade, minimum total, grade point).
UNIVERSITY_GRADES = [(70, "A", 5), (60, "B", 4), (50, "C", 3), (45, "D", 2), (40, "E", 1), (0, "F", 0)]
# Class of degree by CGPA on the five-point scale.
DEGREE_CLASSES = [(4.5, "First Class"), (3.5, "Second Class Upper"), (2.4, "Second Class Lower"),
                  (1.5, "Third Class"), (1.0, "Pass")]

WORDS = {
    "secondary": {"term": "term", "terms": "terms", "Term": "Term", "class": "class", "Class": "Class",
                  "parent": "parent", "Parent": "Parent", "head": "Principal", "matric": "Admission no.",
                  "school": "school"},
    "university": {"term": "semester", "terms": "semesters", "Term": "Semester", "class": "level group",
                   "Class": "Level group", "parent": "parent", "Parent": "Parent", "head": "Vice-Chancellor",
                   "matric": "Matric no.", "school": "university"},
}


def kind_of(c: Conn, org_id: str | None) -> str:
    if not org_id:
        return "secondary"
    s = loads(c.scalar("SELECT settings_json FROM organizations WHERE id = ?", (org_id,)), {})
    kind = s.get("institution")
    return kind if kind in KINDS else "secondary"


def is_university(c: Conn, org_id: str | None) -> bool:
    return kind_of(c, org_id) == "university"


def word(c: Conn, org_id: str | None, key: str) -> str:
    return WORDS[kind_of(c, org_id)][key]


def _grades(raw, university: bool) -> list[tuple]:
    out = []
    for g in raw or []:
        if isinstance(g, dict):
            g = (g.get("min"), g.get("grade"), g.get("point", 0))
        try:
            minimum, grade = float(g[0]), str(g[1]).strip()[:3]
            point = float(g[2]) if university and len(g) > 2 else 0.0
        except (TypeError, ValueError, IndexError):
            continue
        if grade and 0 <= minimum <= 100 and 0 <= point <= 10:
            out.append((minimum, grade, point) if university else (minimum, grade))
    out.sort(key=lambda x: -x[0])
    if not out or out[-1][0] > 0:
        return []
    return out


def config(c: Conn, org_id: str) -> dict:
    """Every school setting the academic code needs, defaults filled in."""
    s = loads(c.scalar("SELECT settings_json FROM organizations WHERE id = ?", (org_id,)), {})
    kind = s.get("institution") if s.get("institution") in KINDS else "secondary"
    uni = kind == "university"
    grades = _grades(s.get("uni_grading" if uni else "grading"), uni) or (UNIVERSITY_GRADES if uni else SECONDARY_GRADES)
    return {
        "institution": kind,
        "words": WORDS[kind],
        "ca_max": float(s.get("ca_max", 30 if uni else 40)),
        "exam_max": float(s.get("exam_max", 70 if uni else 60)),
        "grades": grades,
        "positions": bool(s.get("show_positions", kind != "university")),
        "absence_alerts": s.get("absence_alerts", True),
        "subjects": s.get("subjects") or [],
        "min_units": int(s.get("min_units", 15)),
        "max_units": int(s.get("max_units", 24)),
        "registration_open": bool(s.get("registration_open", True)),
        "min_attendance": int(s.get("min_attendance", 75)),
        "probation_below": float(s.get("probation_below", 1.0)),
    }


def public(c: Conn, org_id: str) -> dict:
    """What the app needs at sign-in, for every account in the school."""
    cfg = config(c, org_id)
    return {"kind": cfg["institution"], "words": cfg["words"], "min_units": cfg["min_units"],
            "max_units": cfg["max_units"], "registration_open": cfg["registration_open"]}


def get_settings(db: Database, ctx: Ctx) -> dict:
    org_id = require_school(ctx)
    with db.reader() as c:
        cfg = config(c, org_id)
        counts = {
            "results": c.scalar("SELECT COUNT(*) FROM results WHERE organization_id = ?", (org_id,)),
            "course_results": c.scalar("SELECT COUNT(*) FROM course_results WHERE organization_id = ?", (org_id,)),
        }
    cfg["grades"] = [list(g) for g in cfg["grades"]]
    return {**cfg, "kinds": list(KINDS), "data": counts, "degree_classes": [list(d) for d in DEGREE_CLASSES]}


def save_settings(db: Database, ctx: Ctx, data: dict) -> dict:
    """Admin only: the institution type changes vocabulary, menus and how
    results work, so it is not a per-role permission."""
    org_id = require_school(ctx)
    if ctx.role != "admin":
        from app.core.errors import forbidden
        raise forbidden("Only a school admin can change the institution settings.")
    with db.tx() as c:
        row = c.one("SELECT settings_json FROM organizations WHERE id = ?", (org_id,))
        s = loads(row["settings_json"], {})
        changes = []
        if "institution" in data:
            if data["institution"] not in KINDS:
                raise bad_request("Institution type is secondary or university.")
            if s.get("institution", "secondary") != data["institution"]:
                changes.append(f"institution -> {data['institution']}")
            s["institution"] = data["institution"]
        uni = s.get("institution") == "university"
        for key, lo, hi in (("ca_max", 0, 100), ("exam_max", 0, 100), ("min_units", 0, 60), ("max_units", 1, 60),
                            ("min_attendance", 0, 100), ("probation_below", 0, 5)):
            if key in data and data[key] not in ("", None):
                try:
                    value = float(data[key])
                except (TypeError, ValueError) as exc:
                    raise bad_request(f"{key.replace('_', ' ').capitalize()} must be a number.") from exc
                if not lo <= value <= hi:
                    raise bad_request(f"{key.replace('_', ' ').capitalize()} must be between {lo} and {hi}.")
                s[key] = value if key in ("ca_max", "exam_max", "probation_below") else int(value)
                changes.append(key)
        ca = float(s.get("ca_max", 30 if uni else 40))
        exam = float(s.get("exam_max", 70 if uni else 60))
        if ca + exam != 100:
            raise bad_request("CA and exam must add up to 100.")
        if int(s.get("min_units", 15)) > int(s.get("max_units", 24)):
            raise bad_request("The minimum units cannot be more than the maximum.")
        for key in ("show_positions", "absence_alerts", "registration_open"):
            if key in data:
                s[key] = bool(data[key])
                changes.append(key)
        if "grades" in data:
            grades = _grades(data["grades"], uni)
            if not grades:
                raise bad_request("The grading scale needs at least one grade and must start from 0.")
            s["uni_grading" if uni else "grading"] = [list(g) for g in grades]
            changes.append("grades")
        c.execute("UPDATE organizations SET settings_json = ? WHERE id = ?", (dumps(s), org_id))
        audit(c, org_id, ctx.user_id, "institution_settings", ", ".join(changes) or "no change")
    return get_settings(db, ctx)


def degree_class(cgpa: float | None) -> str:
    if cgpa is None:
        return ""
    for minimum, label in DEGREE_CLASSES:
        if cgpa >= minimum - 1e-9:
            return label
    return "Fail"
