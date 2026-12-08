"""University academics.

- Departments (each in a faculty) and credit-bearing courses (CSC 201, 3 units).
- Course registration each semester: the student (or staff) picks courses
  within the unit limits, failed courses come back as carryovers, and a
  level adviser, HoD or Dean approves.
- Score sheets per course: the lecturer enters CA and exam scores and
  submits; the Head of Department, then the Dean, then Senate approve. Only
  Senate-approved results reach students, sponsors and transcripts. Anyone
  who can approve can send a sheet back to the lecturer with a note.
- GPA per semester and CGPA on the five-point scale, carryovers, probation,
  class of degree, transcripts and the senate result summary.
- Lecture attendance per course, with exam eligibility (75% by default).

Who may approve which step comes from the scope of their results-approve
grant (app/school/permissions.py widest_scope): a department-scoped grant
approves as HoD, a faculty-scoped one as Dean, a whole-school one as Senate.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

from app.core.context import Ctx, require_school
from app.core.db import Conn, Database, dumps, iso, loads, new_id
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.services.auth import audit
from app.services.notifications import notify_many
from app.school import institution as I
from app.school import permissions as P
from app.school.core import check_child, current_term, level_of, org_of, semester_of, text

STAGES = ("draft", "submitted", "department", "faculty", "senate")
STAGE_LABELS = {"draft": "Draft", "submitted": "Waiting for HoD", "department": "Waiting for Dean",
                "faculty": "Waiting for Senate", "senate": "Released"}
# To move a sheet on from a stage, the approver's grant must reach this far.
REACH_NEEDED = {"submitted": "department", "department": "faculty", "faculty": "school", "senate": "school"}
REACH_RANK = {"": 0, "department": 1, "faculty": 2, "school": 3}
ATT_STATUSES = ("present", "absent", "late", "excused")


def _uni(c: Conn, org_id: str) -> None:
    if not I.is_university(c, org_id):
        raise bad_request("This is for universities. An admin can change the institution type in School settings.")


def _names(c: Conn, org_id: str) -> dict:
    return {r["id"]: r["name"] for r in c.query("SELECT id, name FROM users WHERE organization_id = ?", (org_id,))}


def _scope_ok(scope: set[str] | None, department: str) -> bool:
    return scope is None or department in scope


# ---------------------------------------------------------------- departments

def list_departments(db: Database, ctx: Ctx) -> list[dict]:
    org_id = require_school(ctx)
    with db.reader() as c:
        rows = c.query("SELECT * FROM departments WHERE organization_id = ? ORDER BY faculty, name", (org_id,))
        students = {r["department"]: r["n"] for r in c.query(
            "SELECT department, COUNT(*) AS n FROM users WHERE organization_id = ? AND role = 'student' AND status = 'Active' "
            "GROUP BY department", (org_id,))}
        courses = {r["department"]: r["n"] for r in c.query(
            "SELECT department, COUNT(*) AS n FROM academic_courses WHERE organization_id = ? GROUP BY department", (org_id,))}
    return [{"id": r["id"], "name": r["name"], "code": r["code"], "faculty": r["faculty"], "programme": r["programme"],
             "duration_years": r["duration_years"], "students": students.get(r["name"], 0), "courses": courses.get(r["name"], 0)}
            for r in rows]


def save_department(db: Database, ctx: Ctx, dept_id: str | None, data: dict) -> dict:
    org_id = org_of(ctx)
    name, faculty = text(data.get("name"), 80), text(data.get("faculty"), 80)
    code = text(data.get("code"), 8).upper().replace(" ", "")
    if not name or not faculty:
        raise bad_request("A department needs a name and a faculty, for example Computer Science in the Faculty of Science.")
    try:
        years = int(data.get("duration_years") or 4)
    except (TypeError, ValueError) as exc:
        raise bad_request("Programme length is a number of years.") from exc
    if not 1 <= years <= 7:
        raise bad_request("Programme length is between 1 and 7 years.")
    with db.tx() as c:
        _uni(c, org_id)
        P.need(c, ctx, "courses", P.EDIT)
        clash = c.one("SELECT id FROM departments WHERE organization_id = ? AND lower(name) = lower(?)", (org_id, name))
        if clash and clash["id"] != dept_id:
            raise conflict("A department with that name already exists.")
        if dept_id:
            old = c.one("SELECT * FROM departments WHERE id = ? AND organization_id = ?", (dept_id, org_id))
            if not old:
                raise not_found("That department was not found.")
            if not _scope_ok(P.department_scope(c, ctx, "courses", P.EDIT), old["name"]):
                raise forbidden("That department is outside your role's scope.")
            c.execute("UPDATE departments SET name = ?, code = ?, faculty = ?, programme = ?, duration_years = ? WHERE id = ?",
                      (name, code, faculty, text(data.get("programme"), 120), years, dept_id))
            if old["name"] != name:     # carry the new name everywhere the old one was used
                c.execute("UPDATE users SET department = ? WHERE organization_id = ? AND department = ?", (name, org_id, old["name"]))
                c.execute("UPDATE academic_courses SET department = ? WHERE organization_id = ? AND department = ?", (name, org_id, old["name"]))
                c.execute("UPDATE school_classes SET department = ? WHERE organization_id = ? AND department = ?", (name, org_id, old["name"]))
                c.execute("UPDATE staff_roles SET scope = ? WHERE scope = ? AND role_id IN "
                          "(SELECT id FROM school_roles WHERE organization_id = ?)", ("department:" + name, "department:" + old["name"], org_id))
            if old["faculty"] != faculty:
                c.execute("UPDATE school_classes SET section = ? WHERE organization_id = ? AND department = ?", (faculty, org_id, name))
        else:
            if P.department_scope(c, ctx, "courses", P.EDIT) is not None:
                raise forbidden("Only someone whose role covers the whole university can add departments.")
            dept_id = new_id()
            c.execute("INSERT INTO departments (id, organization_id, name, code, faculty, programme, duration_years, created_at) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                      (dept_id, org_id, name, code, faculty, text(data.get("programme"), 120), years, iso()))
        audit(c, org_id, ctx.user_id, "department_saved", f"{name} ({faculty})")
    return next(d for d in list_departments(db, ctx) if d["id"] == dept_id)


def delete_department(db: Database, ctx: Ctx, dept_id: str) -> None:
    org_id = org_of(ctx)
    with db.tx() as c:
        P.need(c, ctx, "courses", P.APPROVE)
        row = c.one("SELECT * FROM departments WHERE id = ? AND organization_id = ?", (dept_id, org_id))
        if not row:
            raise not_found("That department was not found.")
        if c.scalar("SELECT COUNT(*) FROM users WHERE organization_id = ? AND department = ? AND role = 'student'", (org_id, row["name"])) \
                or c.scalar("SELECT COUNT(*) FROM academic_courses WHERE organization_id = ? AND department = ?", (org_id, row["name"])):
            raise conflict("This department still has students or courses. Move them first.")
        c.execute("DELETE FROM departments WHERE id = ?", (dept_id,))
        audit(c, org_id, ctx.user_id, "department_deleted", row["name"])


# ---------------------------------------------------------------- courses

def course_code(value) -> str:
    raw = " ".join(str(value or "")[:40].upper().split())
    m = re.fullmatch(r"([A-Z]{2,5})[ -]{0,3}(\d{3}[A-Z]?)", raw)
    return f"{m.group(1)} {m.group(2)}" if m else raw[:16]


def _course_out(r: dict, names: dict, extra: dict | None = None) -> dict:
    return {"id": r["id"], "code": r["code"], "title": r["title"], "units": r["units"], "department": r["department"],
            "level": r["level"], "semester": r["semester"], "kind": r["kind"], "lecturer_id": r["lecturer_id"],
            "lecturer": names.get(r["lecturer_id"], ""), "space_id": r.get("lms_course_id"), **(extra or {})}


def list_courses(db: Database, ctx: Ctx, *, department: str = "", level: str = "", semester: str = "",
                 term_id: str | None = None) -> list[dict]:
    org_id = org_of(ctx)
    with db.reader() as c:
        _uni(c, org_id)
        if not (P.has(c, ctx, "courses") or P.has(c, ctx, "results") or ctx.role == "instructor"):
            raise forbidden("Your role cannot see the course list.")
        sql, params = "SELECT * FROM academic_courses WHERE organization_id = ?", [org_id]
        for col, val in (("department", department), ("level", level_of(level) if level else ""), ("semester", semester)):
            if val:
                sql += f" AND {col} = ?"
                params.append(val)
        rows = c.query(sql + " ORDER BY code", tuple(params))
        term = c.one("SELECT * FROM terms WHERE id = ? AND organization_id = ?", (term_id, org_id)) if term_id else \
            c.one("SELECT * FROM terms WHERE organization_id = ? AND is_current = 1", (org_id,))
        regs, stages = {}, {}
        if term:
            regs = {r["course_id"]: r["n"] for r in c.query(
                "SELECT course_id, COUNT(*) AS n FROM course_registrations WHERE term_id = ? AND status = 'approved' GROUP BY course_id",
                (term["id"],))}
            stages = {r["course_id"]: r["stage"] for r in c.query("SELECT course_id, stage FROM result_sheets WHERE term_id = ?", (term["id"],))}
        names = _names(c, org_id)
    return [_course_out(r, names, {"registered": regs.get(r["id"], 0), "stage": stages.get(r["id"], "draft"),
                                   "stage_label": STAGE_LABELS[stages.get(r["id"], "draft")]}) for r in rows]


def save_course(db: Database, ctx: Ctx, course_id: str | None, data: dict) -> dict:
    org_id = org_of(ctx)
    code, title = course_code(data.get("code")), text(data.get("title"), 160)
    if not code or not title:
        raise bad_request("A course needs a code (CSC 201) and a title.")
    try:
        units = int(data.get("units") if data.get("units") not in (None, "") else 3)
    except (TypeError, ValueError) as exc:
        raise bad_request("Units must be a whole number.") from exc
    if not 0 <= units <= 30:
        raise bad_request("Units must be between 0 and 30.")
    semester = data.get("semester") or "First"
    kind = data.get("kind") or "Core"
    if semester not in ("First", "Second", "Both"):
        raise bad_request("Semester is First, Second or Both.")
    if kind not in ("Core", "Elective", "Required"):
        raise bad_request("A course is Core, Elective or Required.")
    department, level = text(data.get("department"), 80), level_of(data.get("level"))
    with db.tx() as c:
        _uni(c, org_id)
        P.need(c, ctx, "courses", P.EDIT)
        if not c.one("SELECT id FROM departments WHERE organization_id = ? AND name = ?", (org_id, department)):
            raise bad_request("Choose the department that offers this course.")
        if not _scope_ok(P.department_scope(c, ctx, "courses", P.EDIT), department):
            raise forbidden("That department is outside your role's scope.")
        lecturer = data.get("lecturer_id") or None
        if lecturer and not c.one("SELECT id FROM users WHERE id = ? AND organization_id = ? AND role IN ('instructor', 'staff', 'admin')",
                                  (lecturer, org_id)):
            raise bad_request("The lecturer must be a staff member of this university.")
        clash = c.one("SELECT id FROM academic_courses WHERE organization_id = ? AND code = ?", (org_id, code))
        if clash and clash["id"] != course_id:
            raise conflict(f"{code} already exists.")
        values = (code, title, units, department, level, semester, kind, lecturer)
        if course_id:
            old = c.one("SELECT * FROM academic_courses WHERE id = ? AND organization_id = ?", (course_id, org_id))
            if not old:
                raise not_found("That course was not found.")
            if not _scope_ok(P.department_scope(c, ctx, "courses", P.EDIT), old["department"]):
                raise forbidden("That course is outside your role's scope.")
            c.execute("UPDATE academic_courses SET code = ?, title = ?, units = ?, department = ?, level = ?, semester = ?, "
                      "kind = ?, lecturer_id = ? WHERE id = ?", (*values, course_id))
        else:
            course_id = new_id()
            c.execute("INSERT INTO academic_courses (code, title, units, department, level, semester, kind, lecturer_id, "
                      "id, organization_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (*values, course_id, org_id, iso()))
        if lecturer and lecturer != ctx.user_id:
            notify_many(c, org_id=org_id, user_ids=[lecturer], title=f"You teach {code}",
                        body=f"{code} {title} ({units} units) is assigned to you. Enter its scores under Results.", kind="info")
        audit(c, org_id, ctx.user_id, "course_saved", f"{code} {title}")
        row = c.one("SELECT * FROM academic_courses WHERE id = ?", (course_id,))
        if row["lecturer_id"] or row["lms_course_id"]:
            ensure_space(c, org_id, row)
            row = c.one("SELECT * FROM academic_courses WHERE id = ?", (course_id,))
        names = _names(c, org_id)
    return _course_out(row, names)


def delete_course(db: Database, ctx: Ctx, course_id: str) -> None:
    org_id = org_of(ctx)
    with db.tx() as c:
        P.need(c, ctx, "courses", P.APPROVE)
        row = c.one("SELECT * FROM academic_courses WHERE id = ? AND organization_id = ?", (course_id, org_id))
        if not row:
            raise not_found("That course was not found.")
        if not _scope_ok(P.department_scope(c, ctx, "courses", P.APPROVE), row["department"]):
            raise forbidden("That course is outside your role's scope.")
        if c.scalar("SELECT COUNT(*) FROM course_results WHERE course_id = ?", (course_id,)):
            raise conflict("This course has results, so it stays in the catalogue for transcripts.")
        c.execute("DELETE FROM academic_courses WHERE id = ?", (course_id,))
        audit(c, org_id, ctx.user_id, "course_deleted", row["code"])


# ---------------------------------------------------------------- a student's record

def _term_key(t: dict) -> tuple:
    return (t["session"], 0 if semester_of(t) == "First" else 1, t.get("starts_on") or "", t.get("created_at") or "")


def student_record(c: Conn, org_id: str, student_id: str, *, released_only: bool = True) -> dict:
    """Every semester's results with GPA, and the running CGPA (NUC method:
    every attempt's units count, so a failed course weighs on the CGPA until
    it is passed)."""
    cfg = I.config(c, org_id)
    sql = ("SELECT cr.*, ac.code, ac.title, t.session, t.name AS term_name, t.starts_on, t.created_at AS term_created, "
           "COALESCE(rs.stage, 'draft') AS stage FROM course_results cr "
           "JOIN academic_courses ac ON ac.id = cr.course_id JOIN terms t ON t.id = cr.term_id "
           "LEFT JOIN result_sheets rs ON rs.term_id = cr.term_id AND rs.course_id = cr.course_id "
           "WHERE cr.student_id = ? AND cr.organization_id = ? AND cr.total IS NOT NULL")
    if released_only:
        sql += " AND rs.stage = 'senate'"
    rows = c.query(sql, (student_id, org_id))
    terms: dict[str, dict] = {}
    for r in rows:
        t = terms.setdefault(r["term_id"], {"id": r["term_id"], "session": r["session"], "name": r["term_name"],
                                            "starts_on": r["starts_on"], "created_at": r["term_created"], "courses": []})
        t["courses"].append({"course_id": r["course_id"], "code": r["code"], "title": r["title"], "units": r["units"],
                             "ca": r["ca_score"], "exam": r["exam_score"], "total": r["total"], "grade": r["grade"],
                             "point": r["grade_point"], "credit_points": round(r["units"] * r["grade_point"], 2),
                             "stage": r["stage"], "released": r["stage"] == "senate"})
    out, ctcu, ctcp = [], 0, 0.0
    passed: set[str] = set()
    attempted: dict[str, dict] = {}
    for t in sorted(terms.values(), key=_term_key):
        t["courses"].sort(key=lambda x: x["code"])
        tcu = sum(x["units"] for x in t["courses"])
        tcp = round(sum(x["credit_points"] for x in t["courses"]), 2)
        ctcu += tcu
        ctcp += tcp
        for x in t["courses"]:
            attempted[x["course_id"]] = x
            if x["point"] > 0:
                passed.add(x["course_id"])
        out.append({"id": t["id"], "label": f"{t['session']} {t['name']}", "session": t["session"], "name": t["name"],
                    "courses": t["courses"], "tcu": tcu, "tcp": tcp, "gpa": round(tcp / tcu, 2) if tcu else None,
                    "ctcu": ctcu, "ctcp": round(ctcp, 2), "cgpa": round(ctcp / ctcu, 2) if ctcu else None})
    cgpa = round(ctcp / ctcu, 2) if ctcu else None
    carryovers = [{"course_id": k, "code": v["code"], "title": v["title"], "units": v["units"]}
                  for k, v in attempted.items() if k not in passed]
    standing = ("" if cgpa is None else "Probation" if cgpa < cfg["probation_below"] else
                "Carrying over courses" if carryovers else "Good standing")
    return {"terms": out, "cgpa": cgpa, "ctcu": ctcu, "ctcp": round(ctcp, 2), "carryovers": carryovers,
            "units_passed": sum(attempted[k]["units"] for k in passed), "standing": standing,
            "degree_class": I.degree_class(cgpa)}


def _student_info(c: Conn, org_id: str, student_id: str) -> dict:
    row = c.one("SELECT u.id, u.name, u.email, u.matric, u.department, u.level, o.name AS school, p.programme, p.entry_session, "
                "p.entry_mode, p.academic_status, p.adviser_id, d.faculty, d.programme AS dept_programme, d.duration_years "
                "FROM users u JOIN organizations o ON o.id = u.organization_id "
                "LEFT JOIN student_profiles p ON p.user_id = u.id "
                "LEFT JOIN departments d ON d.organization_id = u.organization_id AND d.name = u.department "
                "WHERE u.id = ? AND u.organization_id = ? AND u.role = 'student'", (student_id, org_id))
    if not row:
        raise not_found("That student was not found.")
    return {"id": row["id"], "name": row["name"], "email": row["email"], "matric": row["matric"] or "",
            "department": row["department"] or "", "faculty": row["faculty"] or "", "level": row["level"] or "",
            "programme": row["programme"] or row["dept_programme"] or "", "entry_session": row["entry_session"] or "",
            "entry_mode": row["entry_mode"] or "", "academic_status": row["academic_status"] or "Active",
            "adviser_id": row["adviser_id"], "school": row["school"], "duration_years": row["duration_years"] or 4}


def _may_see_student(c: Conn, ctx: Ctx, student_id: str, module: str = "results") -> None:
    if ctx.role == "student":
        if student_id != ctx.user_id:
            raise forbidden("You can only see your own record.")
    elif ctx.role == "parent":
        check_child(c, ctx, student_id)
    else:
        P.check_student(c, ctx, module, student_id)


def transcript(db: Database, ctx: Ctx, student_id: str, *, provisional: bool = False) -> dict:
    """Released (Senate-approved) results only, unless a member of staff asks
    for a provisional copy, which also shows results still being approved."""
    org_id = require_school(ctx)
    with db.reader() as c:
        _uni(c, org_id)
        _may_see_student(c, ctx, student_id)
        provisional = provisional and ctx.role not in ("student", "parent")
        info = _student_info(c, org_id, student_id)
        record = student_record(c, org_id, student_id, released_only=not provisional)
    return {"student": info, **record, "provisional": provisional, "issued_at": iso()}


# ---------------------------------------------------------------- registration

def _carryover_ids(c: Conn, org_id: str, student_id: str) -> set[str]:
    return {x["course_id"] for x in student_record(c, org_id, student_id)["carryovers"]}


def _reg_rows(c: Conn, term_id: str, student_id: str) -> list[dict]:
    return c.query("SELECT r.*, ac.code, ac.title, ac.units, ac.kind, ac.department, ac.level, ac.semester FROM course_registrations r "
                   "JOIN academic_courses ac ON ac.id = r.course_id WHERE r.term_id = ? AND r.student_id = ? ORDER BY ac.code",
                   (term_id, student_id))


def _hod_reach(c: Conn, ctx: Ctx, department: str) -> bool:
    """Head of Department or above (Dean, Senate/DVC, admin) for this department's courses."""
    if ctx.role == "admin":
        return True
    return REACH_RANK[P.widest_scope(c, ctx, "courses", P.APPROVE, department or "")] >= REACH_RANK["department"]


def _hods_of(c: Conn, org_id: str, department: str) -> list[str]:
    """Staff whose roles can approve this department's courses at department level or wider."""
    out = []
    for u in c.query("SELECT DISTINCT u.id, u.role FROM users u JOIN staff_roles sr ON sr.user_id = u.id "
                     "WHERE u.organization_id = ? AND u.status = 'Active'", (org_id,)):
        ctx = Ctx(user_id=u["id"], org_id=org_id, role=u["role"], name="", email="")
        if _hod_reach(c, ctx, department):
            out.append(u["id"])
    return out[:10]


def _auto_carryovers(c: Conn, org_id: str, term: dict, student_id: str, info: dict) -> None:
    """Failed courses offered this semester are registered for the student first, waiting for approval."""
    if info.get("academic_status") not in ("Active", "Probation"):
        return
    semester = semester_of(term)
    have = {r["course_id"] for r in _reg_rows(c, term["id"], student_id)}
    for cid in _carryover_ids(c, org_id, student_id):
        if cid in have:
            continue
        if c.scalar("SELECT semester FROM academic_courses WHERE id = ?", (cid,)) not in (semester, "Both"):
            continue
        c.execute("INSERT INTO course_registrations (id, organization_id, term_id, student_id, course_id, carryover, status, created_at) "
                  "VALUES (?, ?, ?, ?, ?, 1, 'pending', ?)", (new_id(), org_id, term["id"], student_id, cid, iso()))


def registration(db: Database, ctx: Ctx, student_id: str | None = None, term_id: str | None = None) -> dict:
    org_id = require_school(ctx)
    student_id = student_id or (ctx.user_id if ctx.role == "student" else None)
    if not student_id:
        raise bad_request("Choose a student.")
    with db.tx() as c:
        _uni(c, org_id)
        _may_see_student(c, ctx, student_id, "courses")
        cfg = I.config(c, org_id)
        term = current_term(c, org_id, term_id)
        info = _student_info(c, org_id, student_id)
        semester = semester_of(term)
        _auto_carryovers(c, org_id, term, student_id, info)
        regs = _reg_rows(c, term["id"], student_id)
        carry = _carryover_ids(c, org_id, student_id)
        taken = {r["course_id"] for r in regs}
        # the department's courses for this level, and university-wide required ones (GST) for the level
        offered = c.query("SELECT * FROM academic_courses WHERE organization_id = ? AND level = ? AND semester IN (?, 'Both') "
                          "AND (department = ? OR kind = 'Required') ORDER BY kind, code",
                          (org_id, level_of(info["level"]), semester, info["department"]))
        carry_rows = c.query(f"SELECT * FROM academic_courses WHERE id IN ({','.join('?' * len(carry))}) AND semester IN (?, 'Both')",
                             (*carry, semester)) if carry else []
        others = c.query("SELECT * FROM academic_courses WHERE organization_id = ? AND semester IN (?, 'Both') ORDER BY code LIMIT 600",
                         (org_id, semester))
        names = _names(c, org_id)
        adviser = names.get(info["adviser_id"], "")
    units = sum(r["units"] for r in regs if r["status"] != "rejected")
    out_reg = [{"course_id": r["course_id"], "code": r["code"], "title": r["title"], "units": r["units"], "kind": r["kind"],
                "status": r["status"], "carryover": bool(r["carryover"]), "note": r["note"]} for r in regs]
    shown = {x["id"] for x in offered} | {x["id"] for x in carry_rows}
    return {"student": info, "term": {"id": term["id"], "label": f"{term['session']} {term['name']}", "semester": semester},
            "open": cfg["registration_open"], "min_units": cfg["min_units"], "max_units": cfg["max_units"],
            "units": units, "registered": out_reg, "adviser": adviser,
            "carryovers": [_course_out(x, names, {"taken": x["id"] in taken}) for x in carry_rows],
            "offered": [_course_out(x, names, {"taken": x["id"] in taken}) for x in offered],
            "others": [_course_out(x, names, {"taken": x["id"] in taken}) for x in others if x["id"] not in shown],
            "status": ("none" if not regs else "approved" if all(r["status"] == "approved" for r in regs if r["status"] != "rejected")
                       and any(r["status"] == "approved" for r in regs) else "pending" if any(r["status"] == "pending" for r in regs)
                       else "rejected")}


def save_registration(db: Database, ctx: Ctx, student_id: str | None, course_ids: list, term_id: str | None = None) -> dict:
    """Set the courses a student is taking this semester. A student can add
    and drop courses still waiting for approval while registration is open;
    staff can also drop approved ones. Courses added by someone who can
    approve registrations are approved at once."""
    org_id = require_school(ctx)
    self_service = ctx.role == "student"
    student_id = ctx.user_id if self_service else student_id
    if ctx.role == "parent":
        raise forbidden("Students register their own courses.")
    wanted = [x for x in dict.fromkeys(course_ids or []) if x]
    warnings: list[str] = []
    with db.tx() as c:
        _uni(c, org_id)
        cfg = I.config(c, org_id)
        approver = False
        if self_service:
            if not cfg["registration_open"]:
                raise forbidden("Course registration is closed. Ask your level adviser.")
        else:
            P.need(c, ctx, "courses", P.EDIT)
            scope = P.students_in_scope(c, ctx, "courses", P.EDIT)
            if scope is not None and student_id not in scope:
                raise forbidden("That student is outside your role's scope.")
            allowed = P.students_in_scope(c, ctx, "courses", P.APPROVE)
            approver = P.has(c, ctx, "courses", P.APPROVE) and (allowed is None or student_id in allowed)
        term = current_term(c, org_id, term_id)
        info = _student_info(c, org_id, student_id)
        if info["academic_status"] not in ("Active", "Probation"):
            raise conflict(f"This student's status is {info['academic_status']}, so they cannot register courses.")
        semester = semester_of(term)
        courses = {}
        if wanted:
            courses = {r["id"]: r for r in c.query(
                f"SELECT * FROM academic_courses WHERE organization_id = ? AND id IN ({','.join('?' * len(wanted))})", (org_id, *wanted))}
        if len(courses) != len(wanted):
            raise bad_request("One of those courses does not exist.")
        wrong = [x["code"] for x in courses.values() if x["semester"] not in (semester, "Both")]
        if wrong:
            raise bad_request(f"Not offered this semester: {', '.join(sorted(wrong))}.")
        carry = _carryover_ids(c, org_id, student_id)
        existing = {r["course_id"]: r for r in _reg_rows(c, term["id"], student_id)}
        for cid, row in existing.items():
            if cid in courses:
                continue
            if row["status"] == "approved" and self_service:
                raise forbidden(f"{row['code']} is already approved. Ask your level adviser to drop it.")
            if c.one("SELECT id FROM course_results WHERE term_id = ? AND course_id = ? AND student_id = ?", (term["id"], cid, student_id)):
                raise conflict(f"{row['code']} already has a score, so it cannot be dropped.")
            c.execute("DELETE FROM course_registrations WHERE id = ?", (row["id"],))
        for cid, course in courses.items():
            if cid in existing:
                if approver and existing[cid]["status"] != "approved":
                    c.execute("UPDATE course_registrations SET status = 'approved', decided_by = ? WHERE id = ?",
                              (ctx.user_id, existing[cid]["id"]))
                continue
            c.execute("INSERT INTO course_registrations (id, organization_id, term_id, student_id, course_id, carryover, status, "
                      "decided_by, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (new_id(), org_id, term["id"], student_id, cid, 1 if cid in carry else 0,
                       "approved" if approver else "pending", ctx.user_id if approver else None, iso()))
        units = sum(x["units"] for x in courses.values())
        over = units > cfg["max_units"]
        if over and not self_service and not _hod_reach(c, ctx, info["department"]):
            raise bad_request(f"That is {units} units; over the limit of {cfg['max_units']}. Only the Head of Department can approve that.")
        if over and self_service:
            warnings.append(f"{units} units is over the limit of {cfg['max_units']}. Your Head of Department will approve it "
                            f"or drop some courses with you.")
            notify_many(c, org_id=org_id, user_ids=_hods_of(c, org_id, info["department"]),
                        title="Course load over the limit",
                        body=f"{info['name']} ({info['matric'] or info['department']}) registered {units} units "
                             f"(limit {cfg['max_units']}). Approve it or drop courses.", kind="warning")
        # carryovers come first: a student cannot leave out a failed course that is offered this semester
        if self_service:
            offered_carry = [x for x in carry if x not in courses and c.scalar(
                "SELECT semester FROM academic_courses WHERE id = ?", (x,)) in (semester, "Both")]
            if offered_carry:
                codes = [c.scalar("SELECT code FROM academic_courses WHERE id = ?", (x,)) for x in offered_carry]
                raise bad_request(f"Carryover courses must stay registered: {', '.join(codes)}. Ask your Head of Department to drop one.")
        if courses and units < cfg["min_units"]:
            warnings.append(f"{units} units is below the usual minimum of {cfg['min_units']}.")
        missing_carry = [x for x in carry if x not in courses and c.scalar(
            "SELECT semester FROM academic_courses WHERE id = ?", (x,)) in (semester, "Both")]
        if missing_carry:
            warnings.append(f"{len(missing_carry)} carryover course{'s are' if len(missing_carry) > 1 else ' is'} offered this semester but not registered.")
        if self_service and info["adviser_id"] and courses:
            notify_many(c, org_id=org_id, user_ids=[info["adviser_id"]], title="Course registration to approve",
                        body=f"{info['name']} ({info['matric'] or info['department']}) registered {len(courses)} courses, {units} units.",
                        kind="info")
        audit(c, org_id, ctx.user_id, "courses_registered", f"{info['name']}: {len(courses)} courses, {units} units")
        after_registration_change(c, org_id, term["id"], student_id)
    out = registration(db, ctx, student_id, term_id)
    out["warnings"] = warnings
    return out


def registration_queue(db: Database, ctx: Ctx, term_id: str | None = None) -> list[dict]:
    """Students with registrations waiting for this person to approve."""
    org_id = org_of(ctx)
    with db.reader() as c:
        _uni(c, org_id)
        P.need(c, ctx, "courses", P.APPROVE)
        term = current_term(c, org_id, term_id)
        allowed = P.students_in_scope(c, ctx, "courses", P.APPROVE)
        cfg = I.config(c, org_id)
        rows = c.query("SELECT r.student_id, u.name, u.matric, u.department, u.level, ac.code, ac.units, r.status, r.carryover "
                       "FROM course_registrations r JOIN users u ON u.id = r.student_id JOIN academic_courses ac ON ac.id = r.course_id "
                       "WHERE r.term_id = ? AND r.organization_id = ? AND r.status <> 'rejected' ORDER BY u.name, ac.code",
                       (term["id"], org_id))
    out: dict[str, dict] = {}
    for r in rows:
        if allowed is not None and r["student_id"] not in allowed:
            continue
        s = out.setdefault(r["student_id"], {"id": r["student_id"], "name": r["name"], "matric": r["matric"] or "",
                                             "department": r["department"] or "", "level": r["level"] or "",
                                             "units": 0, "pending": 0, "courses": []})
        s["units"] += r["units"]
        s["pending"] += r["status"] == "pending"
        s["courses"].append({"code": r["code"], "units": r["units"], "status": r["status"], "carryover": bool(r["carryover"])})
    limit = cfg["max_units"]
    return [{**s, "max_units": limit, "over": s["units"] > limit} for s in out.values() if s["pending"]]


def decide_registration(db: Database, ctx: Ctx, student_id: str, decision: str, note: str = "",
                        term_id: str | None = None) -> dict:
    org_id = org_of(ctx)
    if decision not in ("approved", "rejected"):
        raise bad_request("Approve or reject.")
    with db.tx() as c:
        _uni(c, org_id)
        P.check_student(c, ctx, "courses", student_id, P.APPROVE)
        term = current_term(c, org_id, term_id)
        cfg = I.config(c, org_id)
        regs = [r for r in _reg_rows(c, term["id"], student_id) if r["status"] == "pending"]
        if not regs:
            raise conflict("Nothing is waiting for approval for this student.")
        if decision == "rejected" and not text(note, 300):
            raise bad_request("Say why, so the student knows what to change.")
        units = sum(r["units"] for r in _reg_rows(c, term["id"], student_id) if r["status"] != "rejected")
        if decision == "approved" and units > cfg["max_units"] and not _hod_reach(c, ctx, _student_info(c, org_id, student_id)["department"]):
            raise conflict(f"{units} units is over the limit of {cfg['max_units']}. Only the Head of Department can approve that.")
        c.execute("UPDATE course_registrations SET status = ?, decided_by = ?, note = ? WHERE term_id = ? AND student_id = ? "
                  "AND status = 'pending'", (decision, ctx.user_id, text(note, 300), term["id"], student_id))
        notify_many(c, org_id=org_id, user_ids=[student_id],
                    title="Course registration approved" if decision == "approved" else "Course registration returned",
                    body=(f"Your {term['session']} {term['name']} registration ({units} units) is approved."
                          if decision == "approved" else f"Please change your registration: {text(note, 300)}"),
                    kind="success" if decision == "approved" else "warning")
        audit(c, org_id, ctx.user_id, "registration_" + decision, f"{student_id}: {len(regs)} courses")
        after_registration_change(c, org_id, term["id"], student_id)
    return registration(db, ctx, student_id, term_id)


def ensure_space(c: Conn, org_id: str, course: dict) -> str:
    """The teaching space (notes, lectures, tests, submissions) of a catalogue course.

    Created on first need with the same code and title, owned by the course's lecturer, and
    linked both ways, so tests marked there can count towards the course's CA score."""
    from app.core import security

    space = None
    if course.get("lms_course_id"):
        space = c.one("SELECT * FROM courses WHERE id = ? AND organization_id = ?", (course["lms_course_id"], org_id))
    if not space:
        space = c.one("SELECT * FROM courses WHERE organization_id = ? AND code = ?", (org_id, course["code"]))
    if not space:
        space_id = new_id()
        prefix = "".join(ch for ch in course["code"] if ch.isalnum())[:4] or "CRS"
        while True:
            join = security.join_code(prefix)
            if not c.one("SELECT id FROM courses WHERE join_code = ?", (join,)):
                break
        c.execute("INSERT INTO courses (id, organization_id, code, title, instructor_id, join_code, status, created_at) "
                  "VALUES (?, ?, ?, ?, ?, ?, 'Published', ?)",
                  (space_id, org_id, course["code"], course["title"], course.get("lecturer_id"), join, iso()))
        space = {"id": space_id, "instructor_id": course.get("lecturer_id"), "title": course["title"]}
    elif course.get("lecturer_id") and space.get("instructor_id") != course["lecturer_id"]:
        c.execute("UPDATE courses SET instructor_id = ? WHERE id = ?", (course["lecturer_id"], space["id"]))
    if course.get("lms_course_id") != space["id"]:
        c.execute("UPDATE academic_courses SET lms_course_id = ? WHERE id = ?", (space["id"], course["id"]))
    return space["id"]


def sync_enrolments(c: Conn, org_id: str, term_id: str, student_id: str) -> None:
    """Approved registrations put the student in each course's teaching space."""
    for row in c.query("SELECT ac.* FROM course_registrations r JOIN academic_courses ac ON ac.id = r.course_id "
                       "WHERE r.term_id = ? AND r.student_id = ? AND r.status = 'approved'", (term_id, student_id)):
        space = ensure_space(c, org_id, row)
        c.execute("INSERT INTO enrollments (course_id, user_id, created_at) VALUES (?, ?, ?) "
                  "ON CONFLICT (course_id, user_id) DO UPDATE SET ended_at = NULL", (space, student_id, iso()))


def new_semester_enrolments(c: Conn, org_id: str, term_id: str) -> None:
    """A new semester: students leave last semester's course spaces (their past work stays,
    read-only) and are put back only in the courses they register for now."""
    c.execute("UPDATE enrollments SET ended_at = ? WHERE ended_at IS NULL AND course_id IN "
              "(SELECT lms_course_id FROM academic_courses WHERE organization_id = ? AND lms_course_id IS NOT NULL)",
              (iso(), org_id))
    for r in c.query("SELECT DISTINCT student_id FROM course_registrations WHERE term_id = ? AND status = 'approved'", (term_id,)):
        sync_enrolments(c, org_id, term_id, r["student_id"])


def after_registration_change(c: Conn, org_id: str, term_id: str, student_id: str) -> None:
    """Keep the student's invoice (per-unit and per-course fees) and course spaces in step."""
    from app.school.money import _refresh_lines

    inv = c.one("SELECT id FROM invoices WHERE term_id = ? AND student_id = ?", (term_id, student_id))
    if inv:
        _refresh_lines(c, inv["id"])
    sync_enrolments(c, org_id, term_id, student_id)


# ---------------------------------------------------------------- score sheets

def _course(c: Conn, org_id: str, course_id: str) -> dict:
    row = c.one("SELECT * FROM academic_courses WHERE id = ? AND organization_id = ?", (course_id, org_id))
    if not row:
        raise not_found("That course was not found.")
    return row


def _reach(c: Conn, ctx: Ctx, department: str) -> str:
    if ctx.role == "admin":
        return "school"
    return P.widest_scope(c, ctx, "results", P.APPROVE, department)


def _is_editor(c: Conn, ctx: Ctx, course: dict) -> bool:
    if course["lecturer_id"] == ctx.user_id:
        return True
    return P.has(c, ctx, "results", P.EDIT) and _scope_ok(P.department_scope(c, ctx, "results", P.EDIT), course["department"])


def _may_view(c: Conn, ctx: Ctx, course: dict) -> None:
    if _is_editor(c, ctx, course):
        return
    if P.has(c, ctx, "results") and _scope_ok(P.department_scope(c, ctx, "results"), course["department"]):
        return
    raise forbidden("You do not teach this course, and it is outside your role's scope.")


def _sheet_row(c: Conn, term_id: str, course_id: str) -> dict:
    row = c.one("SELECT * FROM result_sheets WHERE term_id = ? AND course_id = ?", (term_id, course_id))
    return row or {"id": None, "stage": "draft", "history_json": "[]"}


def _course_students(c: Conn, term_id: str, course_id: str, status: str = "approved") -> list[dict]:
    return c.query("SELECT u.id, u.name, u.matric, u.department, u.level, r.carryover FROM course_registrations r "
                   "JOIN users u ON u.id = r.student_id WHERE r.term_id = ? AND r.course_id = ? AND r.status = ? ORDER BY u.matric, u.name",
                   (term_id, course_id, status))


def _att_rates(c: Conn, term_id: str, course_id: str) -> dict:
    out: dict[str, dict] = {}
    for r in c.query("SELECT student_id, status, COUNT(*) AS n FROM course_attendance WHERE term_id = ? AND course_id = ? "
                     "GROUP BY student_id, status", (term_id, course_id)):
        d = out.setdefault(r["student_id"], {"present": 0, "total": 0})
        d["total"] += r["n"]
        if r["status"] in ("present", "late", "excused"):
            d["present"] += r["n"]
    return {k: round(100 * v["present"] / v["total"]) if v["total"] else None for k, v in out.items()}


def course_sheet(db: Database, ctx: Ctx, course_id: str, term_id: str | None = None) -> dict:
    org_id = org_of(ctx)
    with db.reader() as c:
        _uni(c, org_id)
        course = _course(c, org_id, course_id)
        _may_view(c, ctx, course)
        term = current_term(c, org_id, term_id)
        cfg = I.config(c, org_id)
        sheet = _sheet_row(c, term["id"], course_id)
        scores = {r["student_id"]: r for r in c.query("SELECT * FROM course_results WHERE term_id = ? AND course_id = ?",
                                                      (term["id"], course_id))}
        students = _course_students(c, term["id"], course_id)
        pending = len(_course_students(c, term["id"], course_id, "pending"))
        rates = _att_rates(c, term["id"], course_id)
        editor = _is_editor(c, ctx, course)
        reach = _reach(c, ctx, course["department"])
        names = _names(c, org_id)
        tests, test_avg = _space_tests(c, course, [s["id"] for s in students], term_id=term["id"])
    stage = sheet["stage"]
    history = loads(sheet["history_json"], [])
    last_by = history[-1]["by_id"] if history else None
    needed = REACH_NEEDED.get(stage)
    can_approve = (stage in ("submitted", "department", "faculty") and REACH_RANK[reach] >= REACH_RANK[needed]
                   and (last_by != ctx.user_id or ctx.role == "admin"))
    rows = []
    for s in students:
        r = scores.get(s["id"]) or {}
        rate = rates.get(s["id"])
        rows.append({"id": s["id"], "name": s["name"], "matric": s["matric"] or "", "carryover": bool(s["carryover"]),
                     "ca": r.get("ca_score"), "exam": r.get("exam_score"), "total": r.get("total"), "grade": r.get("grade", ""),
                     "point": r.get("grade_point"), "attendance": rate, "tests": test_avg.get(s["id"]),
                     "eligible": rate is None or rate >= cfg["min_attendance"]})
    totals = [r["total"] for r in rows if r["total"] is not None]
    dist: dict[str, int] = {}
    for r in rows:
        if r["grade"]:
            dist[r["grade"]] = dist.get(r["grade"], 0) + 1
    passed = sum(1 for r in rows if r["point"] and r["point"] > 0)
    return {"course": _course_out(course, names), "term_id": term["id"], "term": f"{term['session']} {term['name']}",
            "ca_max": cfg["ca_max"], "exam_max": cfg["exam_max"], "min_attendance": cfg["min_attendance"],
            "stage": stage, "stage_label": STAGE_LABELS[stage], "history": history, "rows": rows,
            "pending_registrations": pending, "missing": sum(1 for r in rows if r["total"] is None),
            "average": round(sum(totals) / len(totals), 1) if totals else None,
            "pass_rate": round(100 * passed / len(totals)) if totals else None, "distribution": dist,
            "can_edit": editor and stage == "draft", "can_submit": editor and stage == "draft" and bool(rows),
            "can_approve": can_approve, "can_return": stage != "draft" and (
                REACH_RANK[reach] >= REACH_RANK[needed or "school"] or (stage == "submitted" and REACH_RANK[reach] >= 1)),
            "approves_as": {"submitted": "HoD", "department": "Dean", "faculty": "Senate"}.get(stage, ""),
            "space_id": course.get("lms_course_id"), "space_tests": tests}


def _space_tests(c: Conn, course: dict, student_ids: list[str], only: list[str] | None = None,
                 term_id: str | None = None) -> tuple[list[dict], dict]:
    """This semester's tests in the course's teaching space, and each student's average mark on
    them (0-100). Tests set in earlier semesters don't count.

    A test counts once it has been published; a student with no marked submission for a
    counted test scores 0 on it, as with a missed test in class."""
    if not course.get("lms_course_id"):
        return [], {}
    tests = c.query("SELECT id, title, kind, status, due_at FROM tests WHERE course_id = ? AND status <> 'Draft' "
                    "AND (term_id = ? OR term_id IS NULL) ORDER BY created_at", (course["lms_course_id"], term_id or ""))
    if only is not None:
        tests = [t for t in tests if t["id"] in set(only)]
    if not tests or not student_ids:
        return [{"id": t["id"], "title": t["title"], "kind": t["kind"], "marked": 0} for t in tests], {}
    marks: dict[str, dict[str, float]] = {}
    marked: dict[str, int] = {}
    ids = [t["id"] for t in tests]
    holes = ",".join("?" * len(ids))
    for r in c.query(f"SELECT test_id, student_id, MAX(score * 1.0 / max_score) AS pct FROM submissions "
                     f"WHERE test_id IN ({holes}) AND status = 'Graded' AND score IS NOT NULL AND max_score > 0 "
                     f"GROUP BY test_id, student_id", tuple(ids)):
        marks.setdefault(r["student_id"], {})[r["test_id"]] = max(0.0, min(1.0, float(r["pct"])))
        marked[r["test_id"]] = marked.get(r["test_id"], 0) + 1
    avg = {sid: round(100 * sum(marks.get(sid, {}).get(t, 0.0) for t in ids) / len(ids), 1) for sid in student_ids}
    return [{"id": t["id"], "title": t["title"], "kind": t["kind"], "marked": marked.get(t["id"], 0)} for t in tests], avg


def fill_ca_from_tests(db: Database, ctx: Ctx, course_id: str, test_ids: list, term_id: str | None = None) -> dict:
    """Set every registered student's CA score from their average on the chosen tests, scaled to the
    CA maximum (e.g. 80% average with CA out of 30 gives 24). Exam scores are kept."""
    org_id = org_of(ctx)
    with db.reader() as c:
        _uni(c, org_id)
        course = _course(c, org_id, course_id)
        if not _is_editor(c, ctx, course):
            raise forbidden("Only the course lecturer or the department's exam officer enters these scores.")
        term = current_term(c, org_id, term_id)
        cfg = I.config(c, org_id)
        students = _course_students(c, term["id"], course_id)
        chosen = [str(t) for t in (test_ids or [])]
        tests, avg = _space_tests(c, course, [s["id"] for s in students], chosen or None, term_id=term["id"])
        if not tests:
            raise bad_request("There are no published tests in this course's space to count yet.")
        existing = {r["student_id"]: r for r in c.query("SELECT * FROM course_results WHERE term_id = ? AND course_id = ?",
                                                        (term["id"], course_id))}
    rows = [{"id": s["id"], "ca": round(avg.get(s["id"], 0.0) * cfg["ca_max"] / 100, 1),
             "exam": (existing.get(s["id"]) or {}).get("exam_score")} for s in students]
    out = save_course_scores(db, ctx, course_id, rows, term["id"])
    with db.tx() as c:
        audit(c, org_id, ctx.user_id, "ca_from_tests", f"{course['code']}: {len(tests)} tests, {len(rows)} students")
    return out


def _score(value, maximum: float, label: str) -> float | None:
    if value in (None, ""):
        return None
    try:
        v = float(value)
    except (TypeError, ValueError) as exc:
        raise bad_request(f"{label} scores must be numbers.") from exc
    if v < 0 or v > maximum:
        raise bad_request(f"{label} scores must be between 0 and {maximum:g}.")
    return round(v, 1)


def _grade(total: float, grades) -> tuple[str, float]:
    for g in grades:
        if total >= g[0]:
            return g[1], float(g[2]) if len(g) > 2 else 0.0
    return grades[-1][1], 0.0


def save_course_scores(db: Database, ctx: Ctx, course_id: str, rows: list[dict], term_id: str | None = None) -> dict:
    org_id = org_of(ctx)
    with db.tx() as c:
        _uni(c, org_id)
        course = _course(c, org_id, course_id)
        if not _is_editor(c, ctx, course):
            raise forbidden("Only the course lecturer or the department's exam officer enters these scores.")
        term = current_term(c, org_id, term_id)
        if _sheet_row(c, term["id"], course_id)["stage"] != "draft":
            raise conflict("These scores have been submitted. Ask the HoD to send the sheet back if something must change.")
        cfg = I.config(c, org_id)
        members = {s["id"] for s in _course_students(c, term["id"], course_id)}
        changed = 0
        for row in rows or []:
            sid = row.get("id")
            if sid not in members:
                continue
            ca, exam = _score(row.get("ca"), cfg["ca_max"], "CA"), _score(row.get("exam"), cfg["exam_max"], "Exam")
            c.execute("DELETE FROM course_results WHERE term_id = ? AND course_id = ? AND student_id = ?", (term["id"], course_id, sid))
            if ca is None and exam is None:
                continue
            total = round((ca or 0) + (exam or 0), 1)
            grade, point = _grade(total, cfg["grades"])
            c.execute("INSERT INTO course_results (id, organization_id, term_id, course_id, student_id, ca_score, exam_score, total, "
                      "grade, grade_point, units, entered_by, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (new_id(), org_id, term["id"], course_id, sid, ca, exam, total, grade, point, course["units"], ctx.user_id, iso()))
            changed += 1
        audit(c, org_id, ctx.user_id, "course_scores_saved", f"{course['code']}: {changed} students")
    return course_sheet(db, ctx, course_id, term_id)


def act_on_sheet(db: Database, ctx: Ctx, course_id: str, action: str, note: str = "", term_id: str | None = None) -> dict:
    """submit (lecturer), approve (HoD, then Dean, then Senate) or return (back to the lecturer)."""
    org_id = org_of(ctx)
    note = text(note, 400)
    with db.tx() as c:
        _uni(c, org_id)
        course = _course(c, org_id, course_id)
        term = current_term(c, org_id, term_id)
        sheet = _sheet_row(c, term["id"], course_id)
        stage, history = sheet["stage"], loads(sheet["history_json"], [])
        reach = _reach(c, ctx, course["department"])
        if action == "submit":
            if stage != "draft":
                raise conflict("This sheet is already submitted.")
            if not _is_editor(c, ctx, course):
                raise forbidden("Only the course lecturer or the department's exam officer submits these scores.")
            students = _course_students(c, term["id"], course_id)
            if not students:
                raise conflict("No student is registered for this course yet.")
            scored = {r["student_id"] for r in c.query("SELECT student_id FROM course_results WHERE term_id = ? AND course_id = ? "
                                                       "AND total IS NOT NULL", (term["id"], course_id))}
            missing = [s["name"] for s in students if s["id"] not in scored]
            if missing:
                raise conflict(f"{len(missing)} student{'s have' if len(missing) > 1 else ' has'} no score yet, for example "
                               f"{', '.join(missing[:3])}. Enter 0 for a student who sat but scored nothing.")
            new = "submitted"
        elif action == "approve":
            if stage not in ("submitted", "department", "faculty"):
                raise conflict("There is nothing to approve at this stage.")
            if REACH_RANK[reach] < REACH_RANK[REACH_NEEDED[stage]]:
                who = {"submitted": "the Head of Department", "department": "the Dean of the faculty",
                       "faculty": "Senate (a role covering the whole university)"}[stage]
                raise forbidden(f"This step is for {who}.")
            if history and history[-1].get("by_id") == ctx.user_id and ctx.role != "admin":
                raise forbidden("You did the last step on this sheet, so someone else must approve the next one.")
            new = STAGES[STAGES.index(stage) + 1]
        elif action == "return":
            if stage == "draft":
                raise conflict("This sheet is already with the lecturer.")
            needed = "school" if stage == "senate" else REACH_NEEDED[stage]
            if REACH_RANK[reach] < REACH_RANK[needed] and not (stage == "submitted" and REACH_RANK[reach] >= 1):
                raise forbidden("Only the person who approves this step can send it back.")
            if not note:
                raise bad_request("Say what needs changing.")
            new = "draft"
        else:
            raise bad_request("Action is submit, approve or return.")
        history.append({"action": action, "stage": new, "by": ctx.name, "by_id": ctx.user_id, "at": iso(), "note": note})
        if sheet["id"]:
            c.execute("UPDATE result_sheets SET stage = ?, history_json = ?, updated_at = ? WHERE id = ?",
                      (new, dumps(history[-30:]), iso(), sheet["id"]))
        else:
            c.execute("INSERT INTO result_sheets (id, organization_id, term_id, course_id, stage, history_json, updated_at) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?)", (new_id(), org_id, term["id"], course_id, new, dumps(history), iso()))
        label = f"{course['code']} ({term['session']} {term['name']})"
        if new == "senate":
            students = [s["id"] for s in _course_students(c, term["id"], course_id)]
            notify_many(c, org_id=org_id, user_ids=students, title=f"{course['code']} result released",
                        body=f"Your {label} result is out. See Results.", kind="success")
        if action == "return" and course["lecturer_id"] and course["lecturer_id"] != ctx.user_id:
            notify_many(c, org_id=org_id, user_ids=[course["lecturer_id"]], title=f"{course['code']} scores sent back",
                        body=note, kind="warning")
        audit(c, org_id, ctx.user_id, f"result_sheet_{action}", f"{label}: {stage} -> {new}")
    return course_sheet(db, ctx, course_id, term_id)


def results_board(db: Database, ctx: Ctx, term_id: str | None = None) -> dict:
    """Every course sheet this person can see this semester, and which wait for them."""
    org_id = org_of(ctx)
    with db.reader() as c:
        _uni(c, org_id)
        term = current_term(c, org_id, term_id)
        semester = semester_of(term)
        view_scope = P.department_scope(c, ctx, "results") if P.has(c, ctx, "results") else set()
        courses = c.query("SELECT * FROM academic_courses WHERE organization_id = ? AND semester IN (?, 'Both') ORDER BY code",
                          (org_id, semester))
        stages = {r["course_id"]: r for r in c.query("SELECT * FROM result_sheets WHERE term_id = ?", (term["id"],))}
        regs = {r["course_id"]: r["n"] for r in c.query("SELECT course_id, COUNT(*) AS n FROM course_registrations WHERE term_id = ? "
                                                        "AND status = 'approved' GROUP BY course_id", (term["id"],))}
        scored = {r["course_id"]: r["n"] for r in c.query("SELECT course_id, COUNT(*) AS n FROM course_results WHERE term_id = ? "
                                                          "GROUP BY course_id", (term["id"],))}
        reach_by_dept: dict[str, str] = {}
        out = []
        names = _names(c, org_id)
        for course in courses:
            mine = course["lecturer_id"] == ctx.user_id
            if not mine and not (view_scope is None or course["department"] in view_scope):
                continue
            dept = course["department"]
            if dept not in reach_by_dept:
                reach_by_dept[dept] = _reach(c, ctx, dept)
            sheet = stages.get(course["id"]) or {"stage": "draft", "history_json": "[]"}
            stage, history = sheet["stage"], loads(sheet["history_json"], [])
            waiting = (stage in ("submitted", "department", "faculty")
                       and REACH_RANK[reach_by_dept[dept]] >= REACH_RANK[REACH_NEEDED[stage]]
                       and (not history or history[-1].get("by_id") != ctx.user_id or ctx.role == "admin"))
            out.append(_course_out(course, names, {
                "mine": mine, "stage": stage, "stage_label": STAGE_LABELS[stage], "registered": regs.get(course["id"], 0),
                "scored": scored.get(course["id"], 0), "waiting_for_me": waiting or (mine and stage == "draft" and regs.get(course["id"], 0) > 0)}))
    counts = {s: sum(1 for x in out if x["stage"] == s) for s in STAGES}
    return {"term": f"{term['session']} {term['name']}", "term_id": term["id"], "courses": out, "counts": counts,
            "stage_labels": STAGE_LABELS}


def result_summary(db: Database, ctx: Ctx, class_id: str, term_id: str | None = None) -> dict:
    """The senate summary for one department and level: each student's
    units, GPA, CGPA, failed courses and remark, from every score entered so
    far (released or not), with the approval stage of each course."""
    org_id = org_of(ctx)
    with db.reader() as c:
        _uni(c, org_id)
        P.check_class(c, ctx, "results", class_id)
        klass = c.one("SELECT * FROM school_classes WHERE id = ? AND organization_id = ?", (class_id, org_id))
        if not klass:
            raise not_found("That level group was not found.")
        term = current_term(c, org_id, term_id)
        cfg = I.config(c, org_id)
        students = c.query("SELECT u.id, u.name, u.matric FROM class_students cs JOIN users u ON u.id = cs.student_id "
                           "WHERE cs.class_id = ? AND u.status = 'Active' ORDER BY u.matric, u.name", (class_id,))
        rows, course_stage = [], {}
        for s in students:
            rec = student_record(c, org_id, s["id"], released_only=False)
            this = next((t for t in rec["terms"] if t["id"] == term["id"]), None)
            for x in (this or {}).get("courses", []):
                course_stage[x["code"]] = x["stage"]
            failed = [x["code"] for x in (this or {}).get("courses", []) if not x["point"]]
            remark = ("Probation" if rec["cgpa"] is not None and rec["cgpa"] < cfg["probation_below"] else
                      "Pass" if this and not failed else f"Carry over {', '.join(failed)}" if failed else "No results")
            rows.append({"id": s["id"], "name": s["name"], "matric": s["matric"] or "",
                         "tcu": (this or {}).get("tcu", 0), "tcp": (this or {}).get("tcp", 0), "gpa": (this or {}).get("gpa"),
                         "ctcu": rec["ctcu"], "cgpa": rec["cgpa"], "failed": failed, "outstanding": [x["code"] for x in rec["carryovers"]],
                         "remark": remark, "class": I.degree_class(rec["cgpa"])})
    gpas = [r["gpa"] for r in rows if r["gpa"] is not None]
    return {"group": klass["name"], "department": klass["department"], "level": klass["level"], "term": f"{term['session']} {term['name']}",
            "rows": rows, "courses": [{"code": k, "stage": v, "stage_label": STAGE_LABELS[v]} for k, v in sorted(course_stage.items())],
            "average_gpa": round(sum(gpas) / len(gpas), 2) if gpas else None,
            "probation": sum(1 for r in rows if r["remark"] == "Probation"),
            "all_released": bool(course_stage) and all(v == "senate" for v in course_stage.values())}


# ---------------------------------------------------------------- lecture attendance

def course_register(db: Database, ctx: Ctx, course_id: str, day: str, term_id: str | None = None) -> dict:
    org_id = org_of(ctx)
    try:
        date.fromisoformat(day)
    except ValueError as exc:
        raise bad_request("Day must be a date.") from exc
    with db.reader() as c:
        _uni(c, org_id)
        course = _course(c, org_id, course_id)
        _may_mark(c, ctx, course, P.VIEW)
        term = current_term(c, org_id, term_id)
        marks = {r["student_id"]: r["status"] for r in c.query(
            "SELECT student_id, status FROM course_attendance WHERE course_id = ? AND day = ?", (course_id, day))}
        students = _course_students(c, term["id"], course_id)
        rates = _att_rates(c, term["id"], course_id)
        cfg = I.config(c, org_id)
        names = _names(c, org_id)
        can_mark = _may_mark(c, ctx, course, P.EDIT, quiet=True)
    return {"course": _course_out(course, names), "day": day, "marked": bool(marks), "can_mark": can_mark,
            "min_attendance": cfg["min_attendance"],
            "students": [{"id": s["id"], "name": s["name"], "matric": s["matric"] or "", "status": marks.get(s["id"], ""),
                          "rate": rates.get(s["id"]), "eligible": rates.get(s["id"]) is None or rates[s["id"]] >= cfg["min_attendance"]}
                         for s in students]}


def _may_mark(c: Conn, ctx: Ctx, course: dict, level: int, quiet: bool = False) -> bool:
    ok = course["lecturer_id"] == ctx.user_id or (
        P.has(c, ctx, "attendance", level) and _scope_ok(P.department_scope(c, ctx, "attendance", level), course["department"]))
    if not ok and not quiet:
        raise forbidden("Only the course lecturer, or staff whose role covers this department, can see this register.")
    return ok


def save_course_register(db: Database, ctx: Ctx, course_id: str, day: str, marks: dict, term_id: str | None = None) -> dict:
    org_id = org_of(ctx)
    try:
        when = date.fromisoformat(day)
    except ValueError as exc:
        raise bad_request("Day must be a date.") from exc
    if when > datetime.now(timezone.utc).date() + timedelta(days=1):
        raise bad_request("You cannot mark a register for a future day.")
    with db.tx() as c:
        _uni(c, org_id)
        course = _course(c, org_id, course_id)
        _may_mark(c, ctx, course, P.EDIT)
        term = current_term(c, org_id, term_id)
        members = {s["id"] for s in _course_students(c, term["id"], course_id)}
        n = 0
        for sid, status in (marks or {}).items():
            if sid not in members or not status:
                continue
            if status not in ATT_STATUSES:
                raise bad_request("Each mark is present, absent, late or excused.")
            c.execute("DELETE FROM course_attendance WHERE course_id = ? AND student_id = ? AND day = ?", (course_id, sid, day))
            c.execute("INSERT INTO course_attendance (id, organization_id, term_id, course_id, student_id, day, status, marked_by, created_at) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (new_id(), org_id, term["id"], course_id, sid, day, status, ctx.user_id, iso()))
            n += 1
        audit(c, org_id, ctx.user_id, "lecture_register_marked", f"{course['code']} {day}: {n} marks")
    return course_register(db, ctx, course_id, day, term_id)


def my_courses(db: Database, ctx: Ctx, term_id: str | None = None) -> list[dict]:
    """Courses a lecturer, or staff with attendance rights, can take registers for."""
    org_id = org_of(ctx)
    with db.reader() as c:
        _uni(c, org_id)
        term = current_term(c, org_id, term_id)
        scope = P.department_scope(c, ctx, "attendance") if P.has(c, ctx, "attendance") else set()
        rows = c.query("SELECT * FROM academic_courses WHERE organization_id = ? AND semester IN (?, 'Both') ORDER BY code",
                       (org_id, semester_of(term)))
        regs = {r["course_id"]: r["n"] for r in c.query("SELECT course_id, COUNT(*) AS n FROM course_registrations WHERE term_id = ? "
                                                        "AND status = 'approved' GROUP BY course_id", (term["id"],))}
        names = _names(c, org_id)
    return [_course_out(r, names, {"registered": regs.get(r["id"], 0), "mine": r["lecturer_id"] == ctx.user_id})
            for r in rows if r["lecturer_id"] == ctx.user_id or scope is None or r["department"] in scope]


# ---------------------------------------------------------------- the student's (and sponsor's) view

def my_academics(db: Database, ctx: Ctx, student_id: str | None = None) -> dict:
    org_id = require_school(ctx)
    student_id = student_id or ctx.user_id
    with db.reader() as c:
        _uni(c, org_id)
        _may_see_student(c, ctx, student_id)
        info = _student_info(c, org_id, student_id)
        rec = student_record(c, org_id, student_id)
        term = c.one("SELECT * FROM terms WHERE organization_id = ? AND is_current = 1", (org_id,))
        att = []
        if term:
            for r in _reg_rows(c, term["id"], student_id):
                if r["status"] != "approved":
                    continue
                rate = _att_rates(c, term["id"], r["course_id"]).get(student_id)
                course = _course(c, org_id, r["course_id"])
                tests, avg = _space_tests(c, course, [student_id], term_id=term["id"])
                att.append({"course_id": r["course_id"], "code": r["code"], "title": r["title"], "units": course["units"],
                            "rate": rate, "tests": len(tests), "test_average": avg.get(student_id) if tests else None,
                            "space_id": course.get("lms_course_id")})
        cfg = I.config(c, org_id)
    return {"student": info, **rec, "attendance": att, "min_attendance": cfg["min_attendance"],
            "term": f"{term['session']} {term['name']}" if term else ""}


def inbox_items(c: Conn, ctx: Ctx, org_id: str) -> list[dict]:
    """University items for the overview's 'waiting for you' list."""
    out: list[dict] = []
    term = c.one("SELECT * FROM terms WHERE organization_id = ? AND is_current = 1", (org_id,))
    if not term:
        return out
    if P.has(c, ctx, "courses", P.APPROVE):
        allowed = P.students_in_scope(c, ctx, "courses", P.APPROVE)
        ids = {r["student_id"] for r in c.query("SELECT DISTINCT student_id FROM course_registrations WHERE term_id = ? AND status = 'pending'",
                                                (term["id"],))}
        n = len(ids if allowed is None else ids & allowed)
        if n:
            out.append({"kind": "registration", "count": n, "label": f"{n} course registration{'s' if n > 1 else ''} to approve",
                        "page": "registration"})
    if P.has(c, ctx, "results", P.APPROVE) or ctx.role == "admin":
        n = 0
        for row in c.query("SELECT rs.stage, rs.history_json, ac.department FROM result_sheets rs JOIN academic_courses ac "
                           "ON ac.id = rs.course_id WHERE rs.term_id = ? AND rs.stage IN ('submitted', 'department', 'faculty')",
                           (term["id"],)):
            history = loads(row["history_json"], [])
            if REACH_RANK[_reach(c, ctx, row["department"])] >= REACH_RANK[REACH_NEEDED[row["stage"]]] and \
                    (not history or history[-1].get("by_id") != ctx.user_id or ctx.role == "admin"):
                n += 1
        if n:
            out.append({"kind": "result_sheets", "count": n, "label": f"{n} result sheet{'s' if n > 1 else ''} to approve",
                        "page": "results"})
    return out
