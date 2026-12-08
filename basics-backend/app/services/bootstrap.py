"""Everything the front end needs right after sign-in, in one request."""

from app.core.context import Ctx
from app.core.db import Database
from app.school import core as school_core
from app.school import institution as school_institution
from app.school import records as school_records
from app.services import (
    assessments, auth, basics, courses, learner, notes, notifications, people, stats,
)
from app.services.orgs import get_org


def status(db: Database, ctx: Ctx) -> dict:
    """Ids of the things still being processed that this person can see, and
    the number of unread notifications. Three small indexed queries."""
    with db.reader() as c:
        if ctx.role == "student":
            subs = c.query("SELECT id FROM submissions WHERE student_id = ? AND status = 'processing'",
                           (ctx.user_id,))
            notes_ = []
        elif ctx.role == "instructor":
            subs = c.query(
                "SELECT s.id FROM submissions s JOIN tests t ON t.id = s.test_id JOIN courses co ON co.id = t.course_id "
                "WHERE s.organization_id = ? AND s.status = 'processing' AND co.instructor_id = ?",
                (ctx.org_id, ctx.user_id))
            notes_ = c.query(
                "SELECT n.id FROM notes n LEFT JOIN courses co ON co.id = n.course_id "
                "WHERE n.organization_id = ? AND n.basics_status = 'processing' "
                "AND (n.owner_id = ? OR co.instructor_id = ?)", (ctx.org_id, ctx.user_id, ctx.user_id))
        elif ctx.role == "admin":
            subs = c.query("SELECT id FROM submissions WHERE organization_id = ? AND status = 'processing'",
                           (ctx.org_id,))
            notes_ = c.query("SELECT id FROM notes WHERE organization_id = ? AND basics_status = 'processing'",
                             (ctx.org_id,))
        else:
            subs = [{"id": i} for i in learner.processing_ids(c, ctx.user_id)]
            notes_ = c.query("SELECT id FROM notes WHERE owner_id = ? AND organization_id IS NULL "
                             "AND basics_status = 'processing'", (ctx.user_id,))
        unread = c.scalar("SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
                          (ctx.user_id,)) or 0

    processing = sorted([r["id"] for r in subs] + [r["id"] for r in notes_])
    return {"processing": processing[:500], "unread": unread}


def bootstrap(db: Database, ctx: Ctx) -> dict:
    data: dict = {"me": auth.me(db, ctx)}
    data["notifications"] = notifications.list_notifications(db, ctx)

    if ctx.role == "rogue":
        data["learner_courses"] = learner.list_courses(db, ctx)
        data["learner_scripts"] = learner.list_scripts(db, ctx)
        data["notes"] = notes.list_notes(db, ctx)
        data["flows"] = basics.list_flows(db, ctx)
        with db.reader() as c:
            data["dashboard"] = stats.learner_dashboard(c, ctx, [])
        return data

    org = get_org(db, ctx.org_id)
    with db.reader() as c:
        data["institution"] = school_institution.public(c, ctx.org_id)

    if ctx.role in ("staff", "parent"):
        # Office staff and parents: the school app loads its own data per page.
        data["school"] = {"name": org["name"], "slug": org["slug"]}
        data["announcements"] = notifications.list_announcements(db, ctx)
        if ctx.role == "staff":
            data["access"] = school_core.my_access(db, ctx)
            data["records"] = school_records.meta(db, ctx)
        return data

    data["school"] = {"name": org["name"], "slug": org["slug"], "settings": org["settings"],
                      "licence": people.licence(db, ctx)}
    if ctx.role in ("instructor", "admin"):
        data["access"] = school_core.my_access(db, ctx)
        data["records"] = school_records.meta(db, ctx)
    data["courses"] = courses.list_courses(db, ctx)
    data["tests"] = assessments.list_tests(db, ctx)
    data["submissions"] = assessments.list_submissions(db, ctx)
    data["announcements"] = notifications.list_announcements(db, ctx)

    if ctx.role == "student":
        data["notes"] = notes.list_notes(db, ctx)
        data["flows"] = basics.list_flows(db, ctx)
        with db.reader() as c:
            for course in data["courses"]:
                course.update(stats.course_progress(c, ctx.user_id, course))
            data["dashboard"] = stats.learner_dashboard(c, ctx, data["courses"])
        return data

    data["notes"] = notes.list_notes(db, ctx)

    if ctx.role == "instructor":
        data["people"] = people.list_people(db, ctx, limit=5000)
        with db.reader() as c:
            analytics = stats.students_analytics(c, [p["id"] for p in data["people"]], ctx.org_id)
            data["analytics"] = analytics
            data["stats"] = stats.instructor_stats(c, ctx, analytics)
        # which courses each student is in (for the instructor's filters)
        rows = db.query(
            "SELECT e.user_id, co.code FROM enrollments e JOIN courses co ON co.id = e.course_id AND e.ended_at IS NULL "
            "WHERE co.instructor_id = ? AND co.organization_id = ?", (ctx.user_id, ctx.org_id))
        enrol: dict[str, list[str]] = {}
        for r in rows:
            enrol.setdefault(r["user_id"], []).append(r["code"])
        data["enrolments"] = enrol
        return data

    # admin
    data["people"] = people.list_people(db, ctx, limit=5000)
    data["instructors"] = [p for p in data["people"] if p["role"] == "instructor"]
    with db.reader() as c:
        data["stats"] = stats.admin_stats(c, ctx)
        students = [p["id"] for p in data["people"] if p["role"] == "student"]
        data["analytics"] = stats.students_analytics(c, students, ctx.org_id)
        enrol: dict[str, list[str]] = {}
        for r in c.query(
            "SELECT e.user_id, co.code FROM enrollments e JOIN courses co ON co.id = e.course_id AND e.ended_at IS NULL "
            "WHERE co.organization_id = ?", (ctx.org_id,)):
            enrol.setdefault(r["user_id"], []).append(r["code"])
        data["enrolments"] = enrol
    return data
