"""In-app notifications and instructor announcements."""

from app.core.context import Ctx, require_role, require_school
from app.core.db import Conn, Database, iso, new_id
from app.core.errors import bad_request, forbidden


def notify(
    c: Conn, *, org_id: str | None, user_id: str, title: str, body: str = "", kind: str = "info"
) -> None:
    c.execute(
        "INSERT INTO notifications (id, organization_id, user_id, title, body, kind, is_read, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
        (new_id(), org_id, user_id, title[:200], body[:500], kind, iso()),
    )


def notify_many(
    c: Conn, *, org_id: str | None, user_ids: list[str], title: str, body: str = "", kind: str = "info"
) -> None:
    for user_id in dict.fromkeys(user_ids):
        notify(c, org_id=org_id, user_id=user_id, title=title, body=body, kind=kind)


def list_notifications(db: Database, ctx: Ctx, limit: int = 100) -> list[dict]:
    rows = db.query(
        "SELECT id, title, body, kind, is_read, created_at FROM notifications "
        "WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
        (ctx.user_id, limit),
    )
    return [
        {"id": r["id"], "title": r["title"], "body": r["body"], "kind": r["kind"],
         "unread": not r["is_read"], "created_at": r["created_at"]}
        for r in rows
    ]


def mark_all_read(db: Database, ctx: Ctx) -> int:
    return db.execute(
        "UPDATE notifications SET is_read = 1 WHERE user_id = ? AND is_read = 0", (ctx.user_id,)
    )


# ---------------------------------------------------------------- announcements

def create_announcement(
    db: Database, ctx: Ctx, *, course_ids: list[str], title: str, body: str
) -> dict:
    require_role(ctx, "instructor", "admin")
    org_id = require_school(ctx)
    title, body = (title or "").strip(), (body or "").strip()

    if not title or not body:
        raise bad_request("Add a title and a message.")

    with db.tx() as c:
        if course_ids:
            marks = ",".join("?" for _ in course_ids)
            courses = c.query(
                f"SELECT id, code, instructor_id FROM courses WHERE organization_id = ? AND id IN ({marks})",
                [org_id, *course_ids],
            )
            if len(courses) != len(set(course_ids)):
                raise bad_request("One of those courses was not found.")
            if ctx.role == "instructor" and any(x["instructor_id"] != ctx.user_id for x in courses):
                raise forbidden("You can only announce to your own courses.")
        elif ctx.role == "instructor":
            courses = c.query(
                "SELECT id, code, instructor_id FROM courses WHERE organization_id = ? AND instructor_id = ?",
                (org_id, ctx.user_id),
            )
        else:
            courses = [None]   # admin broadcast to the whole school

        recipients: list[str] = []

        for course in courses:
            c.execute(
                "INSERT INTO announcements (id, organization_id, course_id, author_id, title, body, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (new_id(), org_id, course["id"] if course else None, ctx.user_id, title, body, iso()),
            )
            if course:
                recipients += [r["user_id"] for r in c.query(
                    "SELECT user_id FROM enrollments WHERE course_id = ? AND ended_at IS NULL", (course["id"],))]
            else:
                recipients += [r["id"] for r in c.query(
                    "SELECT id FROM users WHERE organization_id = ? AND role = 'student' AND status = 'Active'",
                    (org_id,))]

        notify_many(c, org_id=org_id, user_ids=recipients, title=title, body=body, kind="announcement")

    return {"sent_to": len(set(recipients))}


def list_announcements(db: Database, ctx: Ctx, limit: int = 30) -> list[dict]:
    org_id = require_school(ctx)

    if ctx.role in ("parent", "staff"):
        rows = db.query(
            "SELECT a.*, NULL AS course_code FROM announcements a "
            "WHERE a.organization_id = ? AND a.course_id IS NULL ORDER BY a.created_at DESC LIMIT ?",
            (org_id, limit),
        )
    elif ctx.role == "student":
        rows = db.query(
            "SELECT a.*, c.code AS course_code FROM announcements a "
            "LEFT JOIN courses c ON c.id = a.course_id "
            "WHERE a.organization_id = ? AND (a.course_id IS NULL OR a.course_id IN "
            "(SELECT course_id FROM enrollments WHERE user_id = ? AND ended_at IS NULL)) ORDER BY a.created_at DESC LIMIT ?",
            (org_id, ctx.user_id, limit),
        )
    else:
        rows = db.query(
            "SELECT a.*, c.code AS course_code FROM announcements a "
            "LEFT JOIN courses c ON c.id = a.course_id "
            "WHERE a.organization_id = ? ORDER BY a.created_at DESC LIMIT ?",
            (org_id, limit),
        )

    return [
        {"id": r["id"], "title": r["title"], "body": r["body"],
         "course": r["course_code"] or "All", "created_at": r["created_at"]}
        for r in rows
    ]
