"""Courses, class times, enrolment."""

from app.core import security
from app.core.context import Ctx, require_role, require_school
from app.core.db import Database, iso, new_id
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.services.auth import audit

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _schedule(c, course_ids: list[str]) -> dict[str, list]:
    if not course_ids:
        return {}
    marks = ",".join("?" for _ in course_ids)
    out: dict[str, list] = {i: [] for i in course_ids}
    for r in c.query(
        f"SELECT * FROM course_schedule WHERE course_id IN ({marks}) ORDER BY weekday, start_time",
        course_ids,
    ):
        out[r["course_id"]].append([r["weekday"], r["start_time"], r["room"]])
    return out


def _serialize(rows: list[dict], schedule: dict, extra: dict | None = None) -> list[dict]:
    out = []
    for r in rows:
        item = {
            "id": r["id"],
            "code": r["code"],
            "title": r["title"],
            "instructor_id": r.get("instructor_id"),
            "instructor": r.get("instructor_name") or "Unassigned",
            "lessons_total": r["lessons_total"],
            "join_code": r["join_code"],
            "status": r["status"],
            "schedule": schedule.get(r["id"], []),
            "students": r.get("students", 0),
            "class_id": r.get("school_class_id"),
            "class_name": r.get("class_name") or "",
        }
        if extra and r["id"] in extra:
            item.update(extra[r["id"]])
        out.append(item)
    return out


_BASE = (
    "SELECT c.*, u.name AS instructor_name, k.name AS class_name, "
    "(SELECT COUNT(*) FROM enrollments e WHERE e.course_id = c.id AND e.ended_at IS NULL) AS students "
    "FROM courses c LEFT JOIN users u ON u.id = c.instructor_id LEFT JOIN school_classes k ON k.id = c.school_class_id "
)


def list_courses(db: Database, ctx: Ctx) -> list[dict]:
    org_id = require_school(ctx)

    with db.reader() as c:
        if ctx.role == "admin":
            rows = c.query(_BASE + "WHERE c.organization_id = ? AND c.status <> 'Practice' ORDER BY c.code", (org_id,))
        elif ctx.role == "instructor":
            rows = c.query(
                _BASE + "WHERE c.organization_id = ? AND c.status <> 'Practice' AND c.instructor_id = ? ORDER BY c.code",
                (org_id, ctx.user_id),
            )
        else:
            rows = c.query(
                _BASE + "JOIN enrollments en ON en.course_id = c.id AND en.ended_at IS NULL "
                "WHERE c.organization_id = ? AND c.status <> 'Practice' AND en.user_id = ? ORDER BY c.code",
                (org_id, ctx.user_id),
            )
            kept = kept_course_ids(c, ctx.user_id)
            if kept:
                marks = ",".join("?" * len(kept))
                earlier = c.query(_BASE + f"WHERE c.id IN ({marks}) ORDER BY c.code", tuple(kept))
                out = _serialize(rows, _schedule(c, [r["id"] for r in rows]))
                return out + [{**x, "earlier": True, "schedule": []} for x in _serialize(earlier, {})]
        return _serialize(rows, _schedule(c, [r["id"] for r in rows]))


def stage_of(section: str | None, name: str | None) -> str:
    """Primary, junior secondary or senior secondary, from the class's section or its name
    (JSS 1A, SS 2B, Primary 4, Basic 7...). Unknown classes are their own stage."""
    text = f"{section or ''} {name or ''}".strip().lower().replace(".", "")
    words = text.replace("-", " ").split()
    first = words[0] if words else ""
    if "junior" in text or first.startswith(("jss", "js", "jhs")) or (first == "basic" and any(w in ("7", "8", "9") for w in words)):
        return "junior"
    if "senior" in text or first.startswith(("sss", "ss", "shs")):
        return "senior"
    if "primary" in text or "nursery" in text or first.startswith(("pry", "basic", "kg", "year", "grade")):
        return "primary"
    return "other:" + (name or "").lower()


def kept_course_ids(c, student_id: str) -> list[str]:
    """Courses from a student's earlier classes in the same stage (JSS 1 and JSS 2 for a JSS 3
    student): theirs to revise, read-only, until they move to the next stage."""
    now = c.one("SELECT k.section, k.name FROM class_students cs JOIN school_classes k ON k.id = cs.class_id "
                "WHERE cs.student_id = ?", (student_id,))
    if not now:
        return []
    stage = stage_of(now["section"], now["name"])
    rows = c.query("SELECT co.id, k.section, k.name FROM enrollments e JOIN courses co ON co.id = e.course_id "
                   "JOIN school_classes k ON k.id = co.school_class_id WHERE e.user_id = ? AND e.ended_at IS NOT NULL "
                   "AND co.status <> 'Practice'", (student_id,))
    return [r["id"] for r in rows if stage_of(r["section"], r["name"]) == stage]


def get_course(c, ctx: Ctx, course_id: str) -> dict:
    """Fetch one course in the caller's school or raise not_found."""
    org_id = require_school(ctx)
    row = c.one("SELECT * FROM courses WHERE id = ? AND organization_id = ?", (course_id, org_id))
    if row is None:
        raise not_found("Course not found.")
    return row


def _clean_schedule(schedule) -> list[list[str]]:
    out = []
    for item in schedule or []:
        day, start, room = (list(item) + ["", "", ""])[:3]
        if day in WEEKDAYS and str(start).strip():
            out.append([day, str(start).strip(), str(room or "").strip()])
    return out


def _resolve_instructor(c, org_id: str, instructor_id: str | None, instructor_name: str | None):
    if instructor_id:
        row = c.one(
            "SELECT id FROM users WHERE id = ? AND organization_id = ? AND role = 'instructor'",
            (instructor_id, org_id),
        )
        if row is None:
            raise bad_request("That instructor is not in your school.")
        return row["id"]

    name = (instructor_name or "").strip().lower()
    if name:
        row = c.one(
            "SELECT id FROM users WHERE organization_id = ? AND role = 'instructor' "
            "AND LOWER(name) = ?",
            (org_id, name),
        )
        return row["id"] if row else None
    return None


def save_course(
    db: Database,
    ctx: Ctx,
    *,
    course_id: str | None = None,
    code: str,
    title: str,
    instructor_id: str | None = None,
    instructor_name: str | None = None,
    lessons_total: int = 0,
    schedule: list | None = None,
    class_id: str | None = None,
) -> dict:
    require_role(ctx, "admin")
    org_id = require_school(ctx)

    code = (code or "").strip().upper()
    title = (title or "").strip()
    if not code or not title:
        raise bad_request("Add a course code and title.")

    with db.tx() as c:
        instructor = _resolve_instructor(c, org_id, instructor_id, instructor_name)
        class_id = class_id or None
        if class_id and not c.one("SELECT id FROM school_classes WHERE id = ? AND organization_id = ?", (class_id, org_id)):
            raise bad_request("That class does not exist.")
        clash = c.one(
            "SELECT id FROM courses WHERE organization_id = ? AND code = ?", (org_id, code)
        )

        if course_id is None:
            if clash:
                raise conflict("A course with that code already exists.")
            course_id = new_id()
            c.execute(
                "INSERT INTO courses (id, organization_id, code, title, instructor_id, "
                "lessons_total, join_code, school_class_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (course_id, org_id, code, title, instructor, max(0, int(lessons_total or 0)),
                 _unique_join_code(c, code), class_id, iso()),
            )
        else:
            get_course(c, ctx, course_id)
            if clash and clash["id"] != course_id:
                raise conflict("A course with that code already exists.")
            c.execute(
                "UPDATE courses SET code = ?, title = ?, instructor_id = ?, lessons_total = ?, school_class_id = ? "
                "WHERE id = ? AND organization_id = ?",
                (code, title, instructor, max(0, int(lessons_total or 0)), class_id, course_id, org_id),
            )
            c.execute("DELETE FROM course_schedule WHERE course_id = ?", (course_id,))

        for day, start, room in _clean_schedule(schedule):
            c.execute(
                "INSERT INTO course_schedule (id, course_id, weekday, start_time, room) "
                "VALUES (?, ?, ?, ?, ?)",
                (new_id(), course_id, day, start, room),
            )
        if class_id:
            enrol_class(c, class_id)
        audit(c, org_id, ctx.user_id, "course_saved", code)

    return next(x for x in list_courses(db, ctx) if x["id"] == course_id)


def enrol_class(c, class_id: str, student_id: str | None = None) -> None:
    """Enrol a class's students (or one new member) in every course taught to that class."""
    sql = ("INSERT INTO enrollments (course_id, user_id, created_at) "
           "SELECT co.id, cs.student_id, ? FROM courses co JOIN class_students cs ON cs.class_id = co.school_class_id "
           "WHERE co.school_class_id = ?")
    params: list = [iso(), class_id]
    if student_id:
        sql += " AND cs.student_id = ?"
        params.append(student_id)
    c.execute(sql + " ON CONFLICT (course_id, user_id) DO UPDATE SET ended_at = NULL", tuple(params))


def leave_class_courses(c, student_id: str, keep_class_id: str | None = None) -> None:
    """A student who left a class drops out of that class's courses (their past work stays)."""
    c.execute("UPDATE enrollments SET ended_at = ? WHERE user_id = ? AND ended_at IS NULL AND course_id IN "
              "(SELECT id FROM courses WHERE school_class_id IS NOT NULL AND school_class_id <> ?)",
              (iso(), student_id, keep_class_id or ""))


def _unique_join_code(c, code: str) -> str:
    prefix = "".join(ch for ch in code if ch.isalnum())[:4] or "CRS"
    while True:
        candidate = security.join_code(prefix)
        if not c.one("SELECT id FROM courses WHERE join_code = ?", (candidate,)):
            return candidate


def delete_course(db: Database, ctx: Ctx, course_id: str) -> None:
    require_role(ctx, "admin")
    from app.services import storage

    with db.tx() as c:
        course = get_course(c, ctx, course_id)
        for sub in c.query(
                "SELECT s.id FROM submissions s JOIN tests t ON t.id = s.test_id WHERE t.course_id = ?",
                (course["id"],)):
            storage.remove_for_submission(c, sub["id"])
        c.execute("DELETE FROM courses WHERE id = ?", (course["id"],))
        audit(c, ctx.org_id, ctx.user_id, "course_deleted", course["code"])


def join_course(db: Database, ctx: Ctx, join_code: str) -> dict:
    """A student joins a course with the code from their instructor."""
    require_role(ctx, "student")
    org_id = require_school(ctx)
    code = (join_code or "").strip().upper()

    with db.tx() as c:
        # The code is looked up inside the student's own school only.
        course = c.one(
            "SELECT * FROM courses WHERE join_code = ? AND organization_id = ?", (code, org_id)
        )
        if course is None:
            raise not_found("That course code was not recognised.")

        if c.one(
            "SELECT 1 AS x FROM enrollments WHERE course_id = ? AND user_id = ? AND ended_at IS NULL",
            (course["id"], ctx.user_id),
        ):
            raise conflict("You are already in that course.")

        c.execute(
            "INSERT INTO enrollments (course_id, user_id, created_at) VALUES (?, ?, ?) "
            "ON CONFLICT (course_id, user_id) DO UPDATE SET ended_at = NULL",
            (course["id"], ctx.user_id, iso()),
        )

    return {"id": course["id"], "code": course["code"], "title": course["title"]}


def enrol(db: Database, ctx: Ctx, course_id: str, student_id: str) -> None:
    require_role(ctx, "admin", "instructor")
    org_id = require_school(ctx)

    with db.tx() as c:
        course = get_course(c, ctx, course_id)
        if ctx.role == "instructor" and course["instructor_id"] != ctx.user_id:
            raise forbidden("You can only enrol students in your own courses.")
        student = c.one(
            "SELECT id FROM users WHERE id = ? AND organization_id = ? AND role = 'student'",
            (student_id, org_id),
        )
        if student is None:
            raise not_found("Student not found.")
        c.execute(
            "INSERT INTO enrollments (course_id, user_id, created_at) VALUES (?, ?, ?) "
            "ON CONFLICT (course_id, user_id) DO UPDATE SET ended_at = NULL",
            (course_id, student_id, iso()),
        )
