"""Roles, staff and parent accounts, classes, terms and the audit log."""

from __future__ import annotations

import logging

from app.core import security
from app.core.config import get_settings
from app.core.context import Ctx, require_school
from app.core.db import Conn, Database, clean_email, dumps, iso, loads, new_id
from app.core.errors import AppError, bad_request, conflict, forbidden, not_found
from app.core.mailer import send_email
from app.services.auth import audit, insert_user
from app.school import institution as I
from app.school import permissions as P

logger = logging.getLogger("basics.school")


def kobo(naira) -> int:
    """Naira (number or text like '25,000.50') to whole kobo."""
    try:
        value = float(str(naira).replace(",", "").replace("₦", "").strip() or 0)
    except ValueError as exc:
        raise bad_request("Amounts must be numbers.") from exc
    if value < 0:
        raise bad_request("Amounts cannot be negative.")
    if value > 1_000_000_000:
        raise bad_request("That amount is too large.")
    return int(round(value * 100))


def naira(amount_kobo: int | None) -> float:
    return round((amount_kobo or 0) / 100, 2)


def text(value, limit: int = 200) -> str:
    return " ".join(str(value or "").split())[:limit]


def log_safe(value, limit: int = 300) -> str:
    """A value fit for one log line: no line breaks that could forge entries."""
    return str(value or "").replace("\r", " ").replace("\n", " ")[:limit]


def email_of(value) -> str:
    try:
        return clean_email(value or "")
    except ValueError as exc:
        raise bad_request(str(exc)) from exc


def org_of(ctx: Ctx) -> str:
    org_id = require_school(ctx)
    if ctx.role in ("student", "parent"):
        raise forbidden("This is for school staff.")
    return org_id


# ---------------------------------------------------------------- roles

def role_templates(db: Database, ctx: Ctx) -> dict:
    org_id = require_school(ctx)
    with db.reader() as c:
        kind = I.kind_of(c, org_id)
        scopes = {"faculties": sorted({r["faculty"] for r in c.query(
                      "SELECT faculty FROM departments WHERE organization_id = ? AND faculty <> ''", (org_id,))}),
                  "departments": [r["name"] for r in c.query(
                      "SELECT name FROM departments WHERE organization_id = ? ORDER BY name", (org_id,))],
                  "sections": sorted({r["section"] for r in c.query(
                      "SELECT section FROM school_classes WHERE organization_id = ? AND section <> ''", (org_id,))})}
    return {
        "institution": kind,
        "modules": [
            {"key": k, "label": v[0], "group": v[1], "description": v[2], "sensitive": v[3]}
            for k, v in P.modules_for(kind).items()
        ],
        "templates": dict(P.templates_for(kind)),
        "scope_hints": P.UNIVERSITY_SCOPES if kind == "university" else P.SECONDARY_SCOPES,
        "scopes": scopes,
        "levels": P.LEVEL_NAMES,
    }


def _role_out(row: dict, holders: int = 0) -> dict:
    return {
        "id": row["id"], "name": row["name"], "description": row["description"],
        "template": row["template"], "permissions": P.clean_permissions(loads(row["permissions_json"], {})),
        "holders": holders,
    }


def list_roles(db: Database, ctx: Ctx) -> list[dict]:
    org_id = org_of(ctx)
    with db.reader() as c:
        rows = c.query(
            "SELECT r.*, (SELECT COUNT(*) FROM staff_roles sr WHERE sr.role_id = r.id) AS holders "
            "FROM school_roles r WHERE r.organization_id = ? ORDER BY r.name", (org_id,))
    return [_role_out(r, r["holders"]) for r in rows]


def save_role(db: Database, ctx: Ctx, role_id: str | None, *, name: str, description: str = "",
              template: str = "", permissions: dict | None = None) -> dict:
    org_id = org_of(ctx)
    name = text(name, 80)
    if not name:
        raise bad_request("Give the role a name.")
    with db.tx() as c:
        templates = P.templates_for(I.kind_of(c, org_id))
        if template and template not in templates:
            template = ""
        perms = P.clean_permissions(permissions if permissions is not None else templates.get(template, {}))
        P.need(c, ctx, "people", P.APPROVE)
        clash = c.one("SELECT id FROM school_roles WHERE organization_id = ? AND lower(name) = lower(?)",
                      (org_id, name))
        if clash and clash["id"] != role_id:
            raise conflict("A role with that name already exists.")
        if role_id:
            if not c.one("SELECT id FROM school_roles WHERE id = ? AND organization_id = ?", (role_id, org_id)):
                raise not_found("That role was not found.")
            c.execute("UPDATE school_roles SET name = ?, description = ?, template = ?, permissions_json = ?, "
                      "updated_at = ? WHERE id = ?",
                      (name, text(description, 300), template, dumps(perms), iso(), role_id))
            audit(c, org_id, ctx.user_id, "role_updated", f"{name}: {dumps(perms)}")
        else:
            role_id = new_id()
            c.execute("INSERT INTO school_roles (id, organization_id, name, description, template, "
                      "permissions_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                      (role_id, org_id, name, text(description, 300), template, dumps(perms), iso(), iso()))
            audit(c, org_id, ctx.user_id, "role_created", f"{name}: {dumps(perms)}")
        row = c.one("SELECT * FROM school_roles WHERE id = ?", (role_id,))
    return _role_out(row)


def delete_role(db: Database, ctx: Ctx, role_id: str) -> None:
    org_id = org_of(ctx)
    with db.tx() as c:
        P.need(c, ctx, "people", P.APPROVE)
        row = c.one("SELECT name FROM school_roles WHERE id = ? AND organization_id = ?", (role_id, org_id))
        if not row:
            raise not_found("That role was not found.")
        c.execute("DELETE FROM school_roles WHERE id = ?", (role_id,))
        audit(c, org_id, ctx.user_id, "role_deleted", row["name"])


# ---------------------------------------------------------------- staff

PROFILE_FIELDS = ("staff_no", "phone", "job_title", "employment_type", "date_employed", "next_of_kin")
PRIVATE_FIELDS = ("bank_name", "bank_account")


def _can_see_pay(c: Conn, ctx: Ctx) -> bool:
    return P.has(c, ctx, "payroll", P.VIEW) or P.has(c, ctx, "hr", P.EDIT)


def _staff_out(c: Conn, ctx: Ctx, user: dict, profile: dict | None, roles: list[dict], pay: bool) -> dict:
    profile = profile or {}
    out = {
        "id": user["id"], "name": user["name"], "email": user["email"], "account": user["role"],
        "status": user["status"], "department": user.get("department") or "",
        "last_login_at": user.get("last_login_at"),
        "roles": roles,
        **{f: profile.get(f, "") or "" for f in PROFILE_FIELDS},
    }
    if pay or user["id"] == ctx.user_id:
        out.update({f: profile.get(f, "") or "" for f in PRIVATE_FIELDS})
        out["basic_salary"] = naira(profile.get("basic_salary_kobo"))
        out["allowances"] = loads(profile.get("allowances_json"), [])
        out["deductions"] = loads(profile.get("deductions_json"), [])
    return out


def list_staff(db: Database, ctx: Ctx) -> list[dict]:
    org_id = org_of(ctx)
    with db.reader() as c:
        if not (P.has(c, ctx, "people") or P.has(c, ctx, "hr") or P.has(c, ctx, "payroll")):
            raise forbidden("Your role cannot see the staff list.")
        pay = _can_see_pay(c, ctx)
        users = c.query("SELECT * FROM users WHERE organization_id = ? AND role IN ('staff', 'instructor', 'admin') "
                        "ORDER BY name", (org_id,))
        profiles = {p["user_id"]: p for p in c.query("SELECT * FROM staff_profiles WHERE organization_id = ?", (org_id,))}
        roles: dict[str, list[dict]] = {}
        for r in c.query("SELECT sr.user_id, sr.scope, r.id, r.name FROM staff_roles sr JOIN school_roles r "
                         "ON r.id = sr.role_id WHERE r.organization_id = ?", (org_id,)):
            roles.setdefault(r["user_id"], []).append({"id": r["id"], "name": r["name"], "scope": r["scope"]})
        return [_staff_out(c, ctx, u, profiles.get(u["id"]), roles.get(u["id"], []), pay) for u in users]


def _set_roles(c: Conn, org_id: str, user_id: str, roles: list) -> None:
    c.execute("DELETE FROM staff_roles WHERE user_id = ?", (user_id,))
    seen = set()
    for item in roles or []:
        role_id = item.get("id") if isinstance(item, dict) else str(item)
        scope = text(item.get("scope", ""), 80) if isinstance(item, dict) else ""
        if not role_id or role_id in seen:
            continue
        if not c.one("SELECT id FROM school_roles WHERE id = ? AND organization_id = ?", (role_id, org_id)):
            raise bad_request("One of the roles does not exist.")
        if scope and not scope.startswith(("section:", "class:", "faculty:", "department:")):
            raise bad_request("A scope is a section, class, faculty or department.")
        if scope.startswith("class:") and not c.one(
                "SELECT id FROM school_classes WHERE id = ? AND organization_id = ?", (scope[6:], org_id)):
            raise bad_request("That class does not exist.")
        if scope.startswith("department:") and not c.one(
                "SELECT id FROM departments WHERE organization_id = ? AND name = ?", (org_id, scope[11:])):
            raise bad_request("That department does not exist. Add it on the Course catalogue page first.")
        if scope.startswith("faculty:") and not c.one(
                "SELECT id FROM departments WHERE organization_id = ? AND faculty = ?", (org_id, scope[8:])):
            raise bad_request("No department belongs to that faculty yet.")
        seen.add(role_id)
        c.execute("INSERT INTO staff_roles (user_id, role_id, scope) VALUES (?, ?, ?)", (user_id, role_id, scope))


def _pay_lines(items) -> list[dict]:
    out = []
    for item in items or []:
        label = text((item or {}).get("label"), 60)
        if not label:
            continue
        line = {"label": label}
        if (item or {}).get("percent") not in (None, ""):
            pct = float(item["percent"])
            if not 0 <= pct <= 100:
                raise bad_request("A percentage must be between 0 and 100.")
            line["percent"] = pct
        else:
            line["amount"] = naira(kobo(item.get("amount", 0)))
        out.append(line)
    return out[:20]


def _save_profile(c: Conn, ctx: Ctx, org_id: str, user_id: str, data: dict) -> None:
    current = c.one("SELECT * FROM staff_profiles WHERE user_id = ?", (user_id,))
    values = {f: text(data.get(f, (current or {}).get(f, "")), 120) for f in PROFILE_FIELDS}
    pay_fields = {}
    if P.has(c, ctx, "payroll", P.EDIT) or P.has(c, ctx, "hr", P.EDIT):
        for f in PRIVATE_FIELDS:
            pay_fields[f] = text(data.get(f, (current or {}).get(f, "")), 60)
        if "basic_salary" in data:
            pay_fields["basic_salary_kobo"] = kobo(data["basic_salary"])
        if "allowances" in data:
            pay_fields["allowances_json"] = dumps(_pay_lines(data["allowances"]))
        if "deductions" in data:
            pay_fields["deductions_json"] = dumps(_pay_lines(data["deductions"]))
    if current is None:
        c.execute("INSERT INTO staff_profiles (user_id, organization_id, created_at, updated_at) VALUES (?, ?, ?, ?)",
                  (user_id, org_id, iso(), iso()))
    fields = {**values, **pay_fields}
    sets = ", ".join(f"{k} = ?" for k in fields)
    c.execute(f"UPDATE staff_profiles SET {sets}, updated_at = ? WHERE user_id = ?",
              (*fields.values(), iso(), user_id))


def _invite(email: str, name: str, password: str, school: str, kind: str) -> bool:
    settings = get_settings()
    if not (settings.smtp_host or settings.brevo_api_key):
        return False
    url = (settings.public_url or "").rstrip("/") + "/app/"
    body = (f"Hello {name},\n\n{school} has created a Basics {kind} account for you.\n\n"
            f"Sign in at {url} with this email and the temporary password below. "
            f"You will choose your own password the first time you sign in.\n\n"
            f"Temporary password: {password}\n")
    try:
        send_email(settings, email, f"Your {school} account on Basics", body, secret=password)
        return True
    except Exception:  # the account exists either way; the admin can share the password
        logger.exception("invite email failed for %s", log_safe(email))
        return False


def create_staff(db: Database, ctx: Ctx, data: dict) -> dict:
    org_id = org_of(ctx)
    account = data.get("account") or "staff"
    if account not in ("staff", "instructor"):
        raise bad_request("A staff account is 'staff' or 'instructor' (teaching).")
    name = text(data.get("name"), 120)
    if not name:
        raise bad_request("Add the person's name.")
    password = security.temp_password()
    with db.tx() as c:
        P.need(c, ctx, "people", P.EDIT)
        if data.get("roles") and not P.has(c, ctx, "people", P.APPROVE):
            raise forbidden("Only someone who can approve staff roles can assign them.")
        user_id = insert_user(c, org_id=org_id, role=account, name=name, email=data.get("email", ""),
                              password=password, department=text(data.get("department"), 80) or None,
                              must_change_password=True)
        _save_profile(c, ctx, org_id, user_id, data)
        _set_roles(c, org_id, user_id, data.get("roles") or [])
        audit(c, org_id, ctx.user_id, "staff_created", f"{account}:{email_of(data.get('email'))}")
        school = c.scalar("SELECT name FROM organizations WHERE id = ?", (org_id,))
    emailed = _invite(email_of(data.get("email")), name, password, school, "staff")
    return {"id": user_id, "temporary_password": password, "emailed": emailed}


def update_staff(db: Database, ctx: Ctx, user_id: str, data: dict) -> dict:
    org_id = org_of(ctx)
    with db.tx() as c:
        user = c.one("SELECT * FROM users WHERE id = ? AND organization_id = ? AND role IN ('staff', 'instructor', 'admin')",
                     (user_id, org_id))
        if not user:
            raise not_found("That staff member was not found.")
        if not (P.has(c, ctx, "people", P.EDIT) or P.has(c, ctx, "hr", P.EDIT) or P.has(c, ctx, "payroll", P.EDIT)):
            raise forbidden("Your role cannot change staff records.")
        if "name" in data and text(data["name"], 120):
            c.execute("UPDATE users SET name = ? WHERE id = ?", (text(data["name"], 120), user_id))
        if "department" in data:
            c.execute("UPDATE users SET department = ? WHERE id = ?", (text(data["department"], 80) or None, user_id))
        _save_profile(c, ctx, org_id, user_id, data)
        if "roles" in data:
            P.need(c, ctx, "people", P.APPROVE)
            if user["role"] == "admin":
                raise bad_request("Admins already have every permission.")
            _set_roles(c, org_id, user_id, data["roles"])
        if data.get("status") in ("Active", "Disabled"):
            if user_id == ctx.user_id:
                raise bad_request("You cannot disable your own account.")
            P.need(c, ctx, "people", P.EDIT)
            c.execute("UPDATE users SET status = ? WHERE id = ?", (data["status"], user_id))
        audit(c, org_id, ctx.user_id, "staff_updated", f"{user['email']}: {', '.join(sorted(data))}")
    return next(s for s in list_staff(db, ctx) if s["id"] == user_id)


def reset_password(db: Database, ctx: Ctx, user_id: str) -> dict:
    """Give someone in this school a new temporary password, shown once to the person resetting it.

    For when email cannot reach them (no email service, a paused provider, a wrong inbox). They
    must choose their own password at their next sign-in, and every device they were signed in
    on is signed out.
    """
    org_id = org_of(ctx)
    if user_id == ctx.user_id:
        raise bad_request("Change your own password from your profile instead.")
    password = security.temp_password()
    with db.tx() as c:
        user = c.one("SELECT id, role, name, email FROM users WHERE id = ? AND organization_id = ?", (user_id, org_id))
        if not user:
            raise not_found("That person was not found.")
        if user["role"] == "admin":
            if ctx.role != "admin":
                raise forbidden("Only an administrator can reset another administrator's password.")
        elif user["role"] in ("staff", "instructor"):
            P.need(c, ctx, "people", P.EDIT)
        elif user["role"] in ("student", "parent"):
            P.need(c, ctx, "students", P.EDIT)
        else:
            raise forbidden("This account cannot be reset here.")
        c.execute("UPDATE users SET password_hash = ?, must_change_password = 1 WHERE id = ?",
                  (security.hash_password(password), user_id))
        c.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        audit(c, org_id, ctx.user_id, "password_reset_by_admin", f"{user['role']}:{user['email']}")
    return {"id": user_id, "name": user["name"], "email": user["email"], "temporary_password": password}


# ---------------------------------------------------------------- classes and terms

def list_classes(db: Database, ctx: Ctx) -> list[dict]:
    org_id = require_school(ctx)
    with db.reader() as c:
        rows = c.query(
            "SELECT k.*, u.name AS form_teacher, (SELECT COUNT(*) FROM class_students cs WHERE cs.class_id = k.id) AS size "
            "FROM school_classes k LEFT JOIN users u ON u.id = k.form_teacher_id "
            "WHERE k.organization_id = ? ORDER BY k.section, k.name", (org_id,))
        members: dict[str, list[str]] = {}
        for r in c.query("SELECT cs.class_id, cs.student_id FROM class_students cs JOIN school_classes k "
                         "ON k.id = cs.class_id WHERE k.organization_id = ?", (org_id,)):
            members.setdefault(r["class_id"], []).append(r["student_id"])
    return [{"id": r["id"], "name": r["name"], "section": r["section"], "form_teacher_id": r["form_teacher_id"],
             "form_teacher": r["form_teacher"] or "", "size": r["size"], "students": members.get(r["id"], []),
             "department": r["department"], "level": r["level"]}
            for r in rows]


def save_class(db: Database, ctx: Ctx, class_id: str | None, data: dict) -> dict:
    org_id = org_of(ctx)
    name, section = text(data.get("name"), 40), text(data.get("section"), 40)
    department, level = text(data.get("department"), 80), level_of(data.get("level"))
    with db.tx() as c:
        P.need(c, ctx, "students", P.EDIT)
        if department:
            dept = c.one("SELECT * FROM departments WHERE organization_id = ? AND name = ?", (org_id, department))
            if not dept:
                raise bad_request("That department does not exist.")
            section = dept["faculty"]
            name = name or group_name(dept, level)
        if not name:
            raise bad_request(f"Give the {I.word(c, org_id, 'class')} a name, for example "
                              f"{'CSC 200L' if I.is_university(c, org_id) else 'JSS 1A'}.")
        teacher = data.get("form_teacher_id") or None
        if teacher and not c.one("SELECT id FROM users WHERE id = ? AND organization_id = ? AND role IN ('instructor', 'staff', 'admin')",
                                 (teacher, org_id)):
            raise bad_request("The form teacher must be a staff member of this school.")
        clash = c.one("SELECT id FROM school_classes WHERE organization_id = ? AND lower(name) = lower(?)", (org_id, name))
        if clash and clash["id"] != class_id:
            raise conflict("A class with that name already exists.")
        if class_id:
            if not c.one("SELECT id FROM school_classes WHERE id = ? AND organization_id = ?", (class_id, org_id)):
                raise not_found("That class was not found.")
            c.execute("UPDATE school_classes SET name = ?, section = ?, form_teacher_id = ?, department = ?, level = ? WHERE id = ?",
                      (name, section, teacher, department, level, class_id))
        else:
            class_id = new_id()
            c.execute("INSERT INTO school_classes (id, organization_id, name, section, form_teacher_id, department, level, created_at) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (class_id, org_id, name, section, teacher, department, level, iso()))
        if "students" in data:
            before = {r["student_id"] for r in c.query("SELECT student_id FROM class_students WHERE class_id = ?", (class_id,))}
            ids = [s for s in dict.fromkeys(data.get("students") or []) if s]
            if ids:
                marks = ",".join("?" * len(ids))
                found = {r["id"] for r in c.query(
                    f"SELECT id FROM users WHERE organization_id = ? AND role = 'student' AND id IN ({marks})",
                    (org_id, *ids))}
                if len(found) != len(ids):
                    raise bad_request("Some of those students are not in this school.")
                # a student sits in one class at a time
                c.execute(f"DELETE FROM class_students WHERE student_id IN ({marks})", tuple(ids))
            c.execute("DELETE FROM class_students WHERE class_id = ?", (class_id,))
            for sid in ids:
                c.execute("INSERT INTO class_students (class_id, student_id) VALUES (?, ?)", (class_id, sid))
            from app.services.courses import enrol_class, leave_class_courses
            for sid in ids:
                leave_class_courses(c, sid, class_id)
            for sid in before - set(ids):
                leave_class_courses(c, sid, None)
            enrol_class(c, class_id)
        audit(c, org_id, ctx.user_id, "class_saved", name)
    return next(k for k in list_classes(db, ctx) if k["id"] == class_id)


def delete_class(db: Database, ctx: Ctx, class_id: str) -> None:
    org_id = org_of(ctx)
    with db.tx() as c:
        P.need(c, ctx, "students", P.APPROVE)
        row = c.one("SELECT name FROM school_classes WHERE id = ? AND organization_id = ?", (class_id, org_id))
        if not row:
            raise not_found("That class was not found.")
        if c.scalar("SELECT COUNT(*) FROM results WHERE class_id = ?", (class_id,)):
            raise conflict("This class has results. Move its students instead of deleting it.")
        c.execute("DELETE FROM school_classes WHERE id = ?", (class_id,))
        audit(c, org_id, ctx.user_id, "class_deleted", row["name"])


def level_of(value) -> str:
    """'200', '200L', '200 Level' -> '200'. Anything else is kept as typed."""
    raw = text(value, 20)
    digits = "".join(ch for ch in raw if ch.isdigit())
    return digits if digits and len(digits) <= 3 and raw.upper().replace(" ", "").rstrip("LEVEL").rstrip("L") == digits else raw


def group_name(dept: dict, level: str) -> str:
    return f"{dept['code'] or dept['name']} {level}L" if level.isdigit() else f"{dept['code'] or dept['name']} {level}".strip()


def ensure_group(c: Conn, org_id: str, department: str, level: str) -> str | None:
    """The level group (class) for a department and level, created if needed."""
    if not department or not level:
        return None
    dept = c.one("SELECT * FROM departments WHERE organization_id = ? AND name = ?", (org_id, department))
    if not dept:
        return None
    row = c.one("SELECT id FROM school_classes WHERE organization_id = ? AND department = ? AND level = ?",
                (org_id, department, level))
    if row:
        return row["id"]
    name, n = group_name(dept, level), 1
    while c.one("SELECT id FROM school_classes WHERE organization_id = ? AND lower(name) = lower(?)", (org_id, name)):
        n += 1
        name = f"{group_name(dept, level)} ({n})"
    class_id = new_id()
    c.execute("INSERT INTO school_classes (id, organization_id, name, section, department, level, created_at) "
              "VALUES (?, ?, ?, ?, ?, ?, ?)", (class_id, org_id, name, dept["faculty"], department, level, iso()))
    return class_id


def class_of(c: Conn, student_id: str) -> dict | None:
    return c.one("SELECT k.id, k.name, k.section, k.department, k.level FROM class_students cs "
                 "JOIN school_classes k ON k.id = cs.class_id WHERE cs.student_id = ?", (student_id,))


def list_terms(db: Database, ctx: Ctx) -> list[dict]:
    org_id = require_school(ctx)
    with db.reader() as c:
        rows = c.query("SELECT * FROM terms WHERE organization_id = ? ORDER BY is_current DESC, starts_on DESC, created_at DESC",
                       (org_id,))
    return [{"id": r["id"], "session": r["session"], "name": r["name"], "starts_on": r["starts_on"],
             "ends_on": r["ends_on"], "current": bool(r["is_current"]), "label": f"{r['session']} {r['name']}"}
            for r in rows]


def semester_of(term: dict) -> str:
    """'First Semester' -> 'First', 'Second semester' -> 'Second'."""
    name = (term.get("name") or "").lower()
    return "Second" if name.startswith(("second", "2nd")) else "First"


def save_term(db: Database, ctx: Ctx, term_id: str | None, data: dict) -> dict:
    org_id = org_of(ctx)
    session, name = text(data.get("session"), 20), text(data.get("name"), 30)
    with db.tx() as c:
        if not session or not name:
            example = "First Semester" if I.is_university(c, org_id) else "First term"
            raise bad_request(f"A {I.word(c, org_id, 'term')} needs a session (2026/2027) and a name ({example}).")
        if not (P.has(c, ctx, "fees", P.EDIT) or P.has(c, ctx, "results", P.EDIT) or P.has(c, ctx, "students", P.EDIT)):
            raise forbidden(f"Your role cannot change {I.word(c, org_id, 'terms')}.")
        if term_id:
            if not c.one("SELECT id FROM terms WHERE id = ? AND organization_id = ?", (term_id, org_id)):
                raise not_found(f"That {I.word(c, org_id, 'term')} was not found.")
            c.execute("UPDATE terms SET session = ?, name = ?, starts_on = ?, ends_on = ? WHERE id = ?",
                      (session, name, text(data.get("starts_on"), 10), text(data.get("ends_on"), 10), term_id))
        else:
            if c.one("SELECT id FROM terms WHERE organization_id = ? AND session = ? AND name = ?", (org_id, session, name)):
                raise conflict(f"That {I.word(c, org_id, 'term')} already exists.")
            term_id = new_id()
            c.execute("INSERT INTO terms (id, organization_id, session, name, starts_on, ends_on, created_at) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?)",
                      (term_id, org_id, session, name, text(data.get("starts_on"), 10), text(data.get("ends_on"), 10), iso()))
        was = c.one("SELECT id FROM terms WHERE organization_id = ? AND is_current = 1", (org_id,))
        changed = False
        if data.get("current") or not was:
            c.execute("UPDATE terms SET is_current = CASE WHEN id = ? THEN 1 ELSE 0 END WHERE organization_id = ?",
                      (term_id, org_id))
            changed = bool(was) and was["id"] != term_id
        if changed and I.is_university(c, org_id):
            from app.school.university import new_semester_enrolments
            new_semester_enrolments(c, org_id, term_id)
        audit(c, org_id, ctx.user_id, "term_saved", f"{session} {name}")
    out = next(t for t in list_terms(db, ctx) if t["id"] == term_id)
    return {**out, "started": changed}


def current_term(c: Conn, org_id: str, term_id: str | None = None) -> dict:
    if term_id:
        row = c.one("SELECT * FROM terms WHERE id = ? AND organization_id = ?", (term_id, org_id))
    else:
        row = c.one("SELECT * FROM terms WHERE organization_id = ? AND is_current = 1", (org_id,))
    if not row:
        if I.is_university(c, org_id):
            raise bad_request("No semester is running yet. The university starts one in University settings, "
                              "under Sessions and semesters.")
        raise bad_request("No term is running yet. The school starts one in School settings, under Sessions and terms.")
    return row


# ---------------------------------------------------------------- students and parents

def list_students(db: Database, ctx: Ctx) -> list[dict]:
    org_id = org_of(ctx)
    with db.reader() as c:
        P.need(c, ctx, "students")
        allowed = P.students_in_scope(c, ctx, "students")
        rows = c.query("SELECT u.id, u.name, u.email, u.matric, u.level, u.department, u.status, k.id AS class_id, k.name AS class_name, "
                       "p.programme, p.entry_session, p.entry_mode, p.academic_status, p.adviser_id, d.faculty "
                       "FROM users u LEFT JOIN class_students cs ON cs.student_id = u.id "
                       "LEFT JOIN school_classes k ON k.id = cs.class_id "
                       "LEFT JOIN student_profiles p ON p.user_id = u.id "
                       "LEFT JOIN departments d ON d.organization_id = u.organization_id AND d.name = u.department "
                       "WHERE u.organization_id = ? AND u.role = 'student' ORDER BY k.name, u.name", (org_id,))
        parents: dict[str, list[dict]] = {}
        for g in c.query("SELECT g.student_id, g.relation, g.phone, u.id, u.name, u.email FROM guardians g "
                         "JOIN users u ON u.id = g.parent_id WHERE g.organization_id = ?", (org_id,)):
            parents.setdefault(g["student_id"], []).append(
                {"id": g["id"], "name": g["name"], "email": g["email"], "relation": g["relation"], "phone": g["phone"]})
    return [{**r, "matric": r["matric"] or "", "level": r["level"] or "", "department": r["department"] or "",
             "class_name": r["class_name"] or "", "programme": r["programme"] or "", "faculty": r["faculty"] or "",
             "entry_session": r["entry_session"] or "", "entry_mode": r["entry_mode"] or "",
             "academic_status": r["academic_status"] or "Active", "parents": parents.get(r["id"], [])}
            for r in rows if allowed is None or r["id"] in allowed]


ACADEMIC_STATUSES = ("Active", "Probation", "Suspended studies", "Deferred", "Withdrawn", "Rusticated", "Graduated")
ENTRY_MODES = ("UTME", "Direct Entry", "Transfer", "Pre-degree", "Postgraduate")


def save_student_profile(db: Database, ctx: Ctx, student_id: str, data: dict) -> dict:
    """Matric number, department, level and the academic record fields. At a
    university the student is placed in their department-and-level group."""
    org_id = org_of(ctx)
    with db.tx() as c:
        P.need(c, ctx, "students", P.EDIT)
        if c.one("SELECT 1 AS x FROM class_students WHERE student_id = ?", (student_id,)):
            P.check_student(c, ctx, "students", student_id, P.EDIT)   # a student with no group yet: anyone who edits students
        user = c.one("SELECT * FROM users WHERE id = ? AND organization_id = ? AND role = 'student'", (student_id, org_id))
        if not user:
            raise not_found("That student was not found.")
        matric = text(data.get("matric", user["matric"] or ""), 40)
        if matric and c.one("SELECT id FROM users WHERE organization_id = ? AND matric = ? AND id <> ?", (org_id, matric, student_id)):
            raise conflict(f"Another student already has {I.word(c, org_id, 'matric').rstrip('.')} {matric}.")
        department = text(data.get("department", user["department"] or ""), 80)
        level = level_of(data.get("level", user["level"] or ""))
        uni = I.is_university(c, org_id)
        if uni and department and not c.one("SELECT id FROM departments WHERE organization_id = ? AND name = ?", (org_id, department)):
            raise bad_request("That department does not exist. Add it on the Course catalogue page first.")
        c.execute("UPDATE users SET matric = ?, department = ?, level = ? WHERE id = ?",
                  (matric or None, department or None, level or None, student_id))
        current = c.one("SELECT * FROM student_profiles WHERE user_id = ?", (student_id,)) or {}
        status = data.get("academic_status", current.get("academic_status") or "Active")
        if status not in ACADEMIC_STATUSES:
            raise bad_request("Choose one of the academic statuses.")
        mode = text(data.get("entry_mode", current.get("entry_mode", "")), 30)
        adviser = data.get("adviser_id", current.get("adviser_id")) or None
        if adviser and not c.one("SELECT id FROM users WHERE id = ? AND organization_id = ? AND role IN ('staff', 'instructor', 'admin')",
                                 (adviser, org_id)):
            raise bad_request("The adviser must be a staff member.")
        values = (text(data.get("programme", current.get("programme", "")), 120),
                  text(data.get("entry_session", current.get("entry_session", "")), 20), mode, status, adviser, iso())
        if current:
            c.execute("UPDATE student_profiles SET programme = ?, entry_session = ?, entry_mode = ?, academic_status = ?, "
                      "adviser_id = ?, updated_at = ? WHERE user_id = ?", (*values, student_id))
        else:
            c.execute("INSERT INTO student_profiles (programme, entry_session, entry_mode, academic_status, adviser_id, updated_at, "
                      "user_id, organization_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (*values, student_id, org_id))
        if uni:
            group = ensure_group(c, org_id, department, level)
            if group:
                c.execute("DELETE FROM class_students WHERE student_id = ?", (student_id,))
                c.execute("INSERT INTO class_students (class_id, student_id) VALUES (?, ?)", (group, student_id))
        elif "class_id" in data:
            class_id = data.get("class_id") or None
            if class_id and not c.one("SELECT id FROM school_classes WHERE id = ? AND organization_id = ?", (class_id, org_id)):
                raise bad_request("That class does not exist.")
            c.execute("DELETE FROM class_students WHERE student_id = ?", (student_id,))
            from app.services.courses import enrol_class, leave_class_courses
            leave_class_courses(c, student_id, class_id)
            if class_id:
                c.execute("INSERT INTO class_students (class_id, student_id) VALUES (?, ?)", (class_id, student_id))
                enrol_class(c, class_id, student_id)
        audit(c, org_id, ctx.user_id, "student_profile_saved", f"{user['name']}: {', '.join(sorted(data))}")
    return next(s for s in list_students(db, ctx) if s["id"] == student_id)


def _place_student(c: Conn, org_id: str, student_id: str, *, uni: bool, department: str, level: str, class_id: str | None) -> None:
    if uni:
        group = ensure_group(c, org_id, department, level)
    else:
        group = class_id
    c.execute("DELETE FROM class_students WHERE student_id = ?", (student_id,))
    from app.services.courses import enrol_class, leave_class_courses
    leave_class_courses(c, student_id, group)
    if group:
        c.execute("INSERT INTO class_students (class_id, student_id) VALUES (?, ?)", (group, student_id))
        enrol_class(c, group, student_id)


def _new_student(c: Conn, ctx: Ctx, org_id: str, data: dict) -> tuple[str, str, str]:
    """Create one student inside an open transaction. Returns (id, email, temporary password)."""
    from app.services.people import _licence_check, _next_matric, get_org_in

    uni = I.is_university(c, org_id)
    name = text(data.get("name"), 120)
    email = email_of(data.get("email"))
    if not name or not email:
        raise bad_request("Add the student's name and email.")
    department = text(data.get("department"), 80)
    level = level_of(data.get("level") or "")
    class_id = data.get("class_id") or None
    if uni:
        if not department or not c.one("SELECT id FROM departments WHERE organization_id = ? AND name = ?", (org_id, department)):
            raise bad_request("Choose a department that exists. Add departments on the Course catalogue page first.")
        if not level.isdigit():
            raise bad_request("Choose a level such as 100.")
    elif class_id and not c.one("SELECT id FROM school_classes WHERE id = ? AND organization_id = ?", (class_id, org_id)):
        raise bad_request("That class does not exist.")
    org = get_org_in(c, org_id)
    _licence_check(c, org)
    matric = text(data.get("matric"), 40).upper() or _next_matric(c, org, department or "STU")
    if c.one("SELECT id FROM users WHERE organization_id = ? AND matric = ?", (org_id, matric)):
        raise conflict(f"Another student already has {matric}.")
    password = security.temp_password()
    student_id = insert_user(c, org_id=org_id, role="student", name=name, email=email, password=password,
                             level=level or None, department=department or None, matric=matric, must_change_password=True)
    c.execute("INSERT INTO student_profiles (user_id, organization_id, entry_session, entry_mode, updated_at) VALUES (?, ?, ?, ?, ?)",
              (student_id, org_id, text(data.get("entry_session"), 20), text(data.get("entry_mode"), 30), iso()))
    _place_student(c, org_id, student_id, uni=uni, department=department, level=level, class_id=class_id)
    return student_id, email, password


def create_student(db: Database, ctx: Ctx, data: dict) -> dict:
    """Add a student the school way: a department and level at a university (placed in the
    level group), a class at a secondary school. The temporary password is shown once and emailed."""
    org_id = org_of(ctx)
    _parent_info(data)
    with db.tx() as c:
        P.need(c, ctx, "students", P.EDIT)
        student_id, email, password = _new_student(c, ctx, org_id, data)
        audit(c, org_id, ctx.user_id, "student_created", email)
        school = c.scalar("SELECT name FROM organizations WHERE id = ?", (org_id,))
    emailed = _invite(email, text(data.get("name"), 120), password, school, "student")
    return {"id": student_id, "name": text(data.get("name"), 120), "email": email,
            "temporary_password": password, "emailed": emailed, **_parent_for(db, ctx, student_id, data)}


def _parent_info(data: dict) -> dict | None:
    """The optional parent typed in with a new student (form or CSV), checked before anything is saved."""
    pemail = (data.get("parent_email") or "").strip()
    pname = text(data.get("parent_name"), 120)
    if not (pemail or pname):
        return None
    if not (pemail and pname):
        raise bad_request("Give the parent's name and email, or leave both empty.")
    return {"name": pname, "email": email_of(pemail), "phone": text(data.get("parent_phone"), 30),
            "relation": text(data.get("relation") or data.get("parent_relation") or "Parent", 30)}


def _parent_for(db: Database, ctx: Ctx, student_id: str, data: dict) -> dict:
    info = _parent_info(data)
    if not info:
        return {}
    try:
        r = create_parent(db, ctx, {**info, "children": [student_id]})
    except AppError as exc:
        return {"parent_error": exc.detail}
    return {"parent": {"name": info["name"], "email": info["email"], "created": r["created"], "emailed": r["emailed"],
                       "temporary_password": r["temporary_password"]}}


def import_school_students(db: Database, ctx: Ctx, rows: list[dict]) -> dict:
    """CSV import: name, email, then department + level (university) or class (secondary). Each row
    succeeds or is skipped on its own, with the reason."""
    org_id = org_of(ctx)
    created, skipped = [], []
    with db.reader() as c:
        P.need(c, ctx, "students", P.EDIT)
        classes = {r["name"].lower(): r["id"] for r in c.query("SELECT id, name FROM school_classes WHERE organization_id = ?", (org_id,))}
        school = c.scalar("SELECT name FROM organizations WHERE id = ?", (org_id,))
    for row in rows[:2000]:
        data = {k: (row.get(k) or "").strip() for k in ("name", "email", "department", "level", "matric", "class",
                                                          "parent_name", "parent_email", "parent_phone", "relation")}
        if data["class"]:
            data["class_id"] = classes.get(data["class"].lower())
            if not data["class_id"]:
                skipped.append({"name": data["name"] or data["email"], "problem": f"no class called {data['class']}"})
                continue
        try:
            _parent_info(data)
            with db.tx() as c:
                student_id, email, password = _new_student(c, ctx, org_id, data)
                audit(c, org_id, ctx.user_id, "student_created", email + " (import)")
        except AppError as exc:
            skipped.append({"name": data["name"] or data["email"], "problem": exc.detail})
            continue
        emailed = _invite(email, data["name"], password, school, "student")
        created.append({"id": student_id, "name": data["name"], "email": email, "temporary_password": password, "emailed": emailed,
                        **_parent_for(db, ctx, student_id, data)})
    return {"created": created, "skipped": skipped}


def set_account_status(db: Database, ctx: Ctx, user_id: str, status: str) -> dict:
    """Switch a student's or parent's account off or back on (staff use the Staff page)."""
    org_id = org_of(ctx)
    if status not in ("Active", "Disabled"):
        raise bad_request("Active or Disabled.")
    with db.tx() as c:
        user = c.one("SELECT id, role, email FROM users WHERE id = ? AND organization_id = ?", (user_id, org_id))
        if not user or user["role"] not in ("student", "parent"):
            raise not_found("That account was not found.")
        P.need(c, ctx, "students", P.EDIT)
        c.execute("UPDATE users SET status = ? WHERE id = ?", (status, user_id))
        if status == "Disabled":
            c.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        audit(c, org_id, ctx.user_id, "account_" + status.lower(), user["email"])
    return {"id": user_id, "status": status}


def promote_students(db: Database, ctx: Ctx, *, dry_run: bool = True) -> dict:
    """End of session at a university: every active student moves up 100
    levels and into the matching level group. Final-year students (by the
    department's programme length) stay and are listed for graduation."""
    org_id = org_of(ctx)
    with db.tx() as c:
        P.need(c, ctx, "students", P.APPROVE)
        if not I.is_university(c, org_id):
            raise bad_request("Promotion by level is for universities. Move secondary students between classes instead.")
        durations = {r["name"]: r["duration_years"] for r in c.query("SELECT name, duration_years FROM departments WHERE organization_id = ?", (org_id,))}
        rows = c.query("SELECT u.id, u.name, u.department, u.level, COALESCE(p.academic_status, 'Active') AS st FROM users u "
                       "LEFT JOIN student_profiles p ON p.user_id = u.id WHERE u.organization_id = ? AND u.role = 'student' "
                       "AND u.status = 'Active'", (org_id,))
        moved, final, skipped = [], [], []
        for r in rows:
            level = level_of(r["level"] or "")
            if r["st"] not in ("Active", "Probation") or not level.isdigit() or not r["department"]:
                skipped.append(r["name"])
                continue
            top = 100 * int(durations.get(r["department"], 4) or 4)
            if int(level) >= top:
                final.append(r["name"])
                continue
            moved.append(r["name"])
            if not dry_run:
                new = str(int(level) + 100)
                c.execute("UPDATE users SET level = ? WHERE id = ?", (new, r["id"]))
                group = ensure_group(c, org_id, r["department"], new)
                if group:
                    c.execute("DELETE FROM class_students WHERE student_id = ?", (r["id"],))
                    c.execute("INSERT INTO class_students (class_id, student_id) VALUES (?, ?)", (group, r["id"]))
        if not dry_run:
            audit(c, org_id, ctx.user_id, "students_promoted", f"{len(moved)} moved up a level")
    return {"moved": len(moved), "final_year": final, "skipped": len(skipped), "done": not dry_run}


def create_parent(db: Database, ctx: Ctx, data: dict) -> dict:
    org_id = org_of(ctx)
    name = text(data.get("name"), 120)
    children = [s for s in dict.fromkeys(data.get("children") or []) if s]
    if not name:
        raise bad_request("Add the parent's name.")
    if not children:
        raise bad_request("Link at least one child.")
    email = email_of(data.get("email"))
    password = security.temp_password()
    created = False
    with db.tx() as c:
        P.need(c, ctx, "students", P.EDIT)
        existing = c.one("SELECT id, role, organization_id FROM users WHERE email = ?", (email,))
        if existing:
            if existing["role"] != "parent" or existing["organization_id"] != org_id:
                raise conflict("That email already belongs to another kind of account.")
            parent_id = existing["id"]
        else:
            parent_id = insert_user(c, org_id=org_id, role="parent", name=name, email=email,
                                    password=password, must_change_password=True)
            created = True
        for sid in children:
            P.check_student(c, ctx, "students", sid, P.EDIT)
            if not c.one("SELECT id FROM users WHERE id = ? AND organization_id = ? AND role = 'student'", (sid, org_id)):
                raise bad_request("One of the children is not a student of this school.")
            c.execute("DELETE FROM guardians WHERE parent_id = ? AND student_id = ?", (parent_id, sid))
            c.execute("INSERT INTO guardians (parent_id, student_id, organization_id, relation, phone, created_at) "
                      "VALUES (?, ?, ?, ?, ?, ?)",
                      (parent_id, sid, org_id, text(data.get("relation") or "Parent", 30), text(data.get("phone"), 30), iso()))
        audit(c, org_id, ctx.user_id, "parent_linked", f"{email} -> {len(children)} child(ren)")
        school = c.scalar("SELECT name FROM organizations WHERE id = ?", (org_id,))
    emailed = created and _invite(email, name, password, school, "parent")
    return {"id": parent_id, "created": created, "emailed": emailed,
            "temporary_password": password if created else None}


def unlink_parent(db: Database, ctx: Ctx, parent_id: str, student_id: str) -> None:
    org_id = org_of(ctx)
    with db.tx() as c:
        P.check_student(c, ctx, "students", student_id, P.EDIT)
        c.execute("DELETE FROM guardians WHERE parent_id = ? AND student_id = ? AND organization_id = ?",
                  (parent_id, student_id, org_id))
        audit(c, org_id, ctx.user_id, "parent_unlinked", f"{parent_id} / {student_id}")


def children_of(c: Conn, ctx: Ctx) -> list[dict]:
    return c.query("SELECT u.id, u.name, u.matric FROM guardians g JOIN users u ON u.id = g.student_id "
                   "WHERE g.parent_id = ? AND g.organization_id = ? ORDER BY u.name", (ctx.user_id, ctx.org_id))


def check_child(c: Conn, ctx: Ctx, student_id: str) -> None:
    if not c.one("SELECT 1 AS ok FROM guardians WHERE parent_id = ? AND student_id = ? AND organization_id = ?",
                 (ctx.user_id, student_id, ctx.org_id)):
        raise not_found("That child was not found.")


# ---------------------------------------------------------------- audit log

def list_audit(db: Database, ctx: Ctx, *, q: str = "", limit: int = 300) -> list[dict]:
    org_id = org_of(ctx)
    with db.reader() as c:
        P.need(c, ctx, "audit")
        where, params = "a.organization_id = ?", [org_id]
        if q:
            where += " AND (a.action LIKE ? OR a.detail LIKE ? OR u.name LIKE ?)"
            params += [f"%{q[:60]}%"] * 3
        rows = c.query(f"SELECT a.action, a.detail, a.created_at, u.name FROM audit_log a "
                       f"LEFT JOIN users u ON u.id = a.user_id WHERE {where} "
                       f"ORDER BY a.created_at DESC LIMIT ?", (*params, max(1, min(limit, 1000))))
    return [{"action": r["action"], "detail": r["detail"], "at": r["created_at"], "by": r["name"] or "System"}
            for r in rows]


def my_access(db: Database, ctx: Ctx) -> dict:
    with db.reader() as c:
        lv = P.levels(c, ctx)
        roles = c.query("SELECT r.name, sr.scope FROM staff_roles sr JOIN school_roles r ON r.id = sr.role_id "
                        "WHERE sr.user_id = ?", (ctx.user_id,)) if ctx.role in ("staff", "instructor") else []
    return {"levels": {k: P.LEVEL_NAMES[v] for k, v in lv.items()}, "roles": [r["name"] for r in roles]}


# ---------------------------------------------------------------- school-wide announcements

AUDIENCES = {"everyone": ("student", "parent", "staff", "instructor", "admin"), "staff": ("staff", "instructor", "admin"),
             "parents": ("parent",), "students": ("student",)}


def announce(db: Database, ctx: Ctx, data: dict) -> dict:
    from app.services.notifications import notify_many
    org_id = org_of(ctx)
    title, body = text(data.get("title"), 160), str(data.get("body") or "").strip()[:2000]
    audience = data.get("audience") or "everyone"
    if not title or not body:
        raise bad_request("An announcement needs a title and a message.")
    if audience not in AUDIENCES:
        raise bad_request("Audience is everyone, staff, parents or students.")
    roles = AUDIENCES[audience]
    with db.tx() as c:
        P.need(c, ctx, "communication", P.EDIT)
        if audience == "everyone":
            c.execute("INSERT INTO announcements (id, organization_id, course_id, author_id, title, body, created_at) "
                      "VALUES (?, ?, NULL, ?, ?, ?, ?)", (new_id(), org_id, ctx.user_id, title, body, iso()))
        marks = ",".join("?" * len(roles))
        users = [r["id"] for r in c.query(f"SELECT id FROM users WHERE organization_id = ? AND status = 'Active' AND role IN ({marks})",
                                          (org_id, *roles))]
        notify_many(c, org_id=org_id, user_ids=users, title=title, body=body[:500], kind="announcement")
        audit(c, org_id, ctx.user_id, "announcement_sent", f"{audience}: {title}")
    return {"sent_to": len(users)}


def directory(db: Database, ctx: Ctx) -> dict:
    """Names only, for the pickers in forms: staff, students (with class) and classes."""
    org_id = org_of(ctx)
    with db.reader() as c:
        staff = c.query("SELECT id, name FROM users WHERE organization_id = ? AND role IN ('staff', 'instructor', 'admin') "
                        "AND status = 'Active' ORDER BY name", (org_id,))
        students = c.query("SELECT u.id, u.name, k.id AS class_id, k.name AS class_name FROM users u "
                           "LEFT JOIN class_students cs ON cs.student_id = u.id LEFT JOIN school_classes k ON k.id = cs.class_id "
                           "WHERE u.organization_id = ? AND u.role = 'student' AND u.status = 'Active' ORDER BY u.name", (org_id,))
        classes = c.query("SELECT id, name, section, department, level FROM school_classes WHERE organization_id = ? "
                          "ORDER BY section, name", (org_id,))
        departments = c.query("SELECT name, code, faculty FROM departments WHERE organization_id = ? ORDER BY faculty, name", (org_id,))
        courses = c.query("SELECT code AS id, id AS course_id, code, title, department, level, semester FROM academic_courses "
                          "WHERE organization_id = ? ORDER BY code", (org_id,))
    return {"courses": courses, "staff": staff, "students": [{**s, "class_name": s["class_name"] or ""} for s in students], "classes": classes,
            "departments": departments, "faculties": sorted({d["faculty"] for d in departments if d["faculty"]})}


# ---------------------------------------------------------------- test accounts
# For trying the school out: one staff account per role (plus a teacher), all
# with the admin's own email + "+test-<role>" (Gmail and most providers deliver
# those to the admin's inbox) and one shared password. No emails are sent.
# "Remove test accounts" deletes them again.

def _test_prefix(c: Conn, ctx: Ctx) -> tuple[str, str]:
    email = c.scalar("SELECT email FROM users WHERE id = ?", (ctx.user_id,)) or ""
    local, _, domain = email.partition("@")
    return local.split("+")[0], domain


def _test_slug(name: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30] or "role"


def _test_accounts(c: Conn, org_id: str, local: str, domain: str) -> list[dict]:
    rows = c.query("SELECT u.id, u.name, u.email, u.role FROM users u WHERE u.organization_id = ? "
                   "AND u.role IN ('staff', 'instructor') AND u.email LIKE ? ORDER BY u.name",
                   (org_id, f"{local}+test-%@{domain}"))
    out = []
    for r in rows:
        roles = [x["name"] for x in c.query("SELECT r.name FROM staff_roles s JOIN school_roles r ON r.id = s.role_id "
                                            "WHERE s.user_id = ?", (r["id"],))]
        out.append({"id": r["id"], "name": r["name"], "email": r["email"],
                    "role": ", ".join(roles) or ("Teacher" if r["role"] == "instructor" else "Staff")})
    return out


def list_test_accounts(db: Database, ctx: Ctx) -> dict:
    org_id = org_of(ctx)
    if ctx.role != "admin":
        raise forbidden("Only the school admin can manage test accounts.")
    with db.reader() as c:
        local, domain = _test_prefix(c, ctx)
        return {"accounts": _test_accounts(c, org_id, local, domain), "pattern": f"{local}+test-…@{domain}"}


def create_test_accounts(db: Database, ctx: Ctx) -> dict:
    org_id = org_of(ctx)
    if ctx.role != "admin":
        raise forbidden("Only the school admin can create test accounts.")
    password = security.temp_password(10)
    made = 0
    with db.tx() as c:
        local, domain = _test_prefix(c, ctx)
        if not local or not domain:
            raise bad_request("Your own account needs an email address first.")
        wanted = [(f"Test {r['name']}", "staff", _test_slug(r["name"]), r["id"])
                  for r in c.query("SELECT id, name FROM school_roles WHERE organization_id = ? ORDER BY name", (org_id,))]
        wanted.append(("Test Teacher", "instructor", "teacher", None))
        for name, account, slug, role_id in wanted:
            email = f"{local}+test-{slug}@{domain}"
            existing = c.one("SELECT id FROM users WHERE email = ?", (email,))
            if existing:   # already there: give it the new shared password
                c.execute("UPDATE users SET password_hash = ?, must_change_password = 0, status = 'Active' WHERE id = ?",
                          (security.hash_password(password), existing["id"]))
                continue
            user_id = insert_user(c, org_id=org_id, role=account, name=name, email=email, password=password)
            if role_id:
                _set_roles(c, org_id, user_id, [role_id])
            made += 1
        audit(c, org_id, ctx.user_id, "test_accounts_created", f"{made} new")
        accounts = _test_accounts(c, org_id, local, domain)
    return {"accounts": accounts, "password": password, "created": made}


def delete_test_accounts(db: Database, ctx: Ctx) -> dict:
    """Delete the test accounts. One that left records behind (a payment it
    recorded, a result it entered) cannot be deleted without losing them, so it
    is switched off and its email freed instead."""
    org_id = org_of(ctx)
    if ctx.role != "admin":
        raise forbidden("Only the school admin can remove test accounts.")
    with db.reader() as c:
        local, domain = _test_prefix(c, ctx)
        accounts = _test_accounts(c, org_id, local, domain)
    deleted = disabled = 0
    for a in accounts:
        try:
            with db.tx() as c:          # sessions, roles, profile and notifications go with it (ON DELETE CASCADE)
                c.execute("DELETE FROM users WHERE id = ?", (a["id"],))
            deleted += 1
        except Exception:
            with db.tx() as c:
                c.execute("UPDATE users SET status = 'Disabled', email = ? WHERE id = ?",
                          (f"removed-{a['id'][:12]}@test.invalid", a["id"]))
            disabled += 1
    with db.tx() as c:
        audit(c, org_id, ctx.user_id, "test_accounts_removed", f"{deleted} deleted, {disabled} switched off")
    return {"deleted": deleted, "disabled": disabled}
