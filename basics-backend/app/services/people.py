"""Administering people inside one school."""

import csv
import io

from app.core import security
from app.core.context import Ctx, require_role, require_school
from app.core.db import Database, clean_email, iso
from app.core.errors import bad_request, forbidden, not_found
from app.services.auth import audit, insert_user
from app.services.orgs import get_org, initials

LEVELS = ["100", "200", "300", "400", "500"]
CREATABLE_ROLES = ("student", "instructor", "admin")


def public(row: dict) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "role": row["role"],
        "level": row["level"] or "",
        "department": row["department"] or "",
        "matric": row["matric"] or "",
        "status": row["status"],
        "last_login_at": row.get("last_login_at"),
    }


def _next_matric(c, org: dict, department: str) -> str:
    prefix = org["settings"].get("matric_prefix") or initials(org["name"])
    dept = initials(department or "XXX")
    year = iso()[2:4]
    n = 3300 + c.scalar("SELECT COUNT(*) FROM users WHERE organization_id = ?", (org["id"],))

    while True:
        matric = f"{prefix}/{dept}/{year}/{n}"
        if not c.one(
            "SELECT id FROM users WHERE organization_id = ? AND matric = ?", (org["id"], matric)
        ):
            return matric
        n += 1


def _licence_check(c, org: dict) -> None:
    used = c.scalar(
        "SELECT COUNT(*) FROM users WHERE organization_id = ? AND role = 'student'", (org["id"],)
    )
    if used >= org["licence_limit"]:
        raise forbidden("Your school has reached its student licence limit.")


def create_person(
    db: Database,
    ctx: Ctx,
    *,
    name: str,
    email: str,
    role: str = "student",
    level: str = "",
    department: str = "",
    matric: str = "",
) -> dict:
    """Admin adds a person. Returns the person and a one-time temporary password."""

    require_role(ctx, "admin")
    org_id = require_school(ctx)

    if role not in CREATABLE_ROLES:
        raise bad_request("Choose student, instructor or admin.")

    if role == "student":
        if level not in LEVELS:
            raise bad_request("Level must be 100 to 500.")
        if not (department or "").strip():
            raise bad_request("Add a department.")

    password = security.temp_password()

    with db.tx() as c:
        org = get_org_in(c, org_id)

        if role == "student":
            _licence_check(c, org)
            matric = (matric or "").strip().upper() or _next_matric(c, org, department)
        else:
            matric = None

        user_id = insert_user(
            c, org_id=org_id, role=role, name=name, email=email, password=password,
            level=level or None, department=(department or "").strip() or None,
            matric=matric, must_change_password=True,
        )
        audit(c, org_id, ctx.user_id, "user_created", f"{role}:{email}")
        row = c.one("SELECT * FROM users WHERE id = ?", (user_id,))

    return {"user": public(row), "temporary_password": password}


def get_org_in(c, org_id: str) -> dict:
    import json

    row = c.one("SELECT * FROM organizations WHERE id = ?", (org_id,))
    row["settings"] = json.loads(row["settings_json"] or "{}")
    return row


def list_people(
    db: Database,
    ctx: Ctx,
    *,
    role: str | None = None,
    limit: int = 500,
    offset: int = 0,
) -> list[dict]:
    """Admins see everyone in their school. Instructors see the students
    enrolled in the courses they teach."""

    org_id = require_school(ctx)
    limit = max(1, min(limit, 2000))

    if ctx.role == "admin":
        sql, params = "SELECT * FROM users WHERE organization_id = ?", [org_id]
        if role:
            sql += " AND role = ?"
            params.append(role)
        sql += " ORDER BY name LIMIT ? OFFSET ?"
        return [public(r) for r in db.query(sql, params + [limit, offset])]

    require_role(ctx, "instructor")
    rows = db.query(
        "SELECT DISTINCT u.* FROM users u "
        "JOIN enrollments e ON e.user_id = u.id AND e.ended_at IS NULL "
        "JOIN courses c ON c.id = e.course_id "
        "WHERE u.organization_id = ? AND c.instructor_id = ? AND u.role = 'student' "
        "ORDER BY u.name LIMIT ? OFFSET ?",
        (org_id, ctx.user_id, limit, offset),
    )
    return [public(r) for r in rows]


def set_status(db: Database, ctx: Ctx, user_id: str, status: str) -> dict:
    require_role(ctx, "admin")
    org_id = require_school(ctx)

    if status not in ("Active", "Disabled"):
        raise bad_request("Status must be Active or Disabled.")
    if user_id == ctx.user_id:
        raise forbidden("You cannot disable your own account.")

    with db.tx() as c:
        row = c.one(
            "SELECT * FROM users WHERE id = ? AND organization_id = ?", (user_id, org_id)
        )
        if row is None:
            raise not_found("That person was not found.")

        c.execute("UPDATE users SET status = ? WHERE id = ?", (status, user_id))
        if status == "Disabled":
            c.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        audit(c, org_id, ctx.user_id, "user_status", f"{user_id}:{status}")
        row["status"] = status

    return public(row)


def parse_students_csv(text: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(text or ""))
    needed = {"name", "email", "level", "department"}
    headers = {(h or "").strip().lower() for h in (reader.fieldnames or [])}

    if not needed <= headers:
        raise bad_request("Missing column: " + ", ".join(sorted(needed - headers)))

    rows = []
    for raw in reader:
        rows.append({(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()})
    return rows


def import_students(db: Database, ctx: Ctx, rows: list[dict]) -> dict:
    """Create many students. Bad rows are reported, good rows are created."""

    require_role(ctx, "admin")
    org_id = require_school(ctx)
    created, skipped = [], []

    for index, row in enumerate(rows[:2000], start=2):
        name = (row.get("name") or "").strip()
        try:
            email = clean_email(row.get("email", ""))
        except ValueError:
            skipped.append({"row": index, "name": name or "(blank)", "problem": "invalid email"})
            continue

        try:
            result = create_person(
                db, ctx, name=name, email=email, role="student",
                level=(row.get("level") or "").strip(),
                department=(row.get("department") or "").strip(),
                matric=(row.get("matric") or "").strip(),
            )
            created.append({**result["user"], "temporary_password": result["temporary_password"]})
        except Exception as exc:
            detail = getattr(exc, "detail", str(exc))
            skipped.append({"row": index, "name": name or "(blank)", "problem": detail})

    return {"created": created, "skipped": skipped}


def licence(db: Database, ctx: Ctx) -> dict:
    org_id = require_school(ctx)
    org = get_org(db, org_id)
    used = db.scalar(
        "SELECT COUNT(*) FROM users WHERE organization_id = ? AND role = 'student'", (org_id,)
    )
    return {"used": used, "limit": org["licence_limit"]}
