"""Attendance registers, score entry, broadsheets and report cards."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from app.core.context import Ctx
from app.core.db import Conn, Database, iso, new_id
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.services.auth import audit
from app.services.notifications import notify_many
from app.school import permissions as P
from app.school import institution as I
from app.school.core import check_child, current_term, org_of, text

STATUSES = ("present", "absent", "late", "excused")
GRADE_WORDS = {"A": "Excellent", "B": "Very good", "C": "Good", "D": "Fair", "E": "Pass", "F": "Fail"}


def ordinal(n: int) -> str:
    """1 -> 1st, 2 -> 2nd, 11 -> 11th, 23 -> 23rd."""
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def settings_of(c: Conn, org_id: str) -> dict:
    from app.school.institution import config
    return config(c, org_id)


def grade_for(total: float | None, grades) -> str:
    """grades: [(minimum, grade, ...)], highest first."""
    if total is None:
        return ""
    for g in grades:
        if total >= g[0]:
            return g[1]
    return grades[-1][1]


def _class(c: Conn, ctx: Ctx, class_id: str) -> dict:
    row = c.one("SELECT * FROM school_classes WHERE id = ? AND organization_id = ?", (class_id, ctx.org_id))
    if not row:
        raise not_found("That class was not found.")
    return row


def _students(c: Conn, class_id: str) -> list[dict]:
    return c.query("SELECT u.id, u.name, u.matric FROM class_students cs JOIN users u ON u.id = cs.student_id "
                   "WHERE cs.class_id = ? AND u.status = 'Active' ORDER BY u.name", (class_id,))


# ---------------------------------------------------------------- attendance

def register(db: Database, ctx: Ctx, class_id: str, day: str) -> dict:
    org_of(ctx)
    try:
        date.fromisoformat(day)
    except ValueError as exc:
        raise bad_request("Day must be a date.") from exc
    with db.reader() as c:
        P.check_class(c, ctx, "attendance", class_id)
        klass = _class(c, ctx, class_id)
        marks = {r["student_id"]: r["status"] for r in c.query(
            "SELECT student_id, status FROM attendance WHERE class_id = ? AND day = ?", (class_id, day))}
        students = _students(c, class_id)
    return {"class": {"id": klass["id"], "name": klass["name"]}, "day": day, "marked": bool(marks),
            "students": [{**s, "matric": s["matric"] or "", "status": marks.get(s["id"], "")} for s in students]}


def save_register(db: Database, ctx: Ctx, class_id: str, day: str, marks: dict) -> dict:
    org_id = org_of(ctx)
    try:
        when = date.fromisoformat(day)
    except ValueError as exc:
        raise bad_request("Day must be a date.") from exc
    if when > datetime.now(timezone.utc).date() + timedelta(days=1):
        raise bad_request("You cannot mark a register for a future day.")
    absent = []
    with db.tx() as c:
        P.check_class(c, ctx, "attendance", class_id, P.EDIT)
        klass = _class(c, ctx, class_id)
        members = {s["id"]: s["name"] for s in _students(c, class_id)}
        for sid, status in (marks or {}).items():
            if sid not in members:
                continue
            if status not in STATUSES:
                raise bad_request("Each mark is present, absent, late or excused.")
            before = c.scalar("SELECT status FROM attendance WHERE class_id = ? AND student_id = ? AND day = ?", (class_id, sid, day))
            c.execute("DELETE FROM attendance WHERE class_id = ? AND student_id = ? AND day = ?", (class_id, sid, day))
            c.execute("INSERT INTO attendance (id, organization_id, class_id, student_id, day, status, marked_by, created_at) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (new_id(), org_id, class_id, sid, day, status, ctx.user_id, iso()))
            if status == "absent" and before != "absent":
                absent.append(sid)
        if absent and settings_of(c, org_id)["absence_alerts"]:
            for sid in absent:
                parents = [r["parent_id"] for r in c.query("SELECT parent_id FROM guardians WHERE student_id = ?", (sid,))]
                notify_many(c, org_id=org_id, user_ids=parents, title="Absent today",
                            body=f"{members[sid]} was marked absent from {klass['name']} on {day}. Please contact the school if this is unexpected.",
                            kind="warning")
        audit(c, org_id, ctx.user_id, "register_marked", f"{klass['name']} {day}: {len(marks or {})} marks")
    return register(db, ctx, class_id, day)


def attendance_rate(c: Conn, student_id: str, since: str | None = None) -> dict:
    sql, params = "SELECT status, COUNT(*) AS n FROM attendance WHERE student_id = ?", [student_id]
    if since:
        sql += " AND day >= ?"
        params.append(since)
    counts = {r["status"]: r["n"] for r in c.query(sql + " GROUP BY status", tuple(params))}
    days = sum(counts.values())
    present = counts.get("present", 0) + counts.get("late", 0)
    return {"days": days, "present": counts.get("present", 0), "late": counts.get("late", 0),
            "absent": counts.get("absent", 0), "excused": counts.get("excused", 0),
            "rate": round(100 * present / days) if days else None}


def class_attendance(db: Database, ctx: Ctx, class_id: str, since: str = "") -> dict:
    with db.reader() as c:
        P.check_class(c, ctx, "attendance", class_id)
        klass = _class(c, ctx, class_id)
        since = since or (datetime.now(timezone.utc).date() - timedelta(days=30)).isoformat()
        return {"class": klass["name"], "since": since,
                "students": [{"id": s["id"], "name": s["name"], **attendance_rate(c, s["id"], since)} for s in _students(c, class_id)]}


# ---------------------------------------------------------------- results

def subjects_for(db: Database, ctx: Ctx, class_id: str, term_id: str | None = None) -> list[str]:
    with db.reader() as c:
        P.check_class(c, ctx, "results", class_id)
        term = current_term(c, ctx.org_id, term_id)
        found = [r["subject"] for r in c.query("SELECT DISTINCT subject FROM results WHERE term_id = ? AND class_id = ? ORDER BY subject",
                                               (term["id"], class_id))]
        found += [r["title"] for r in c.query("SELECT DISTINCT title FROM school_records WHERE organization_id = ? AND module = 'timetable' "
                                              "AND class_id = ?", (ctx.org_id, class_id))]
        found += settings_of(c, ctx.org_id)["subjects"]
    return sorted(dict.fromkeys(s for s in found if s))


def score_sheet(db: Database, ctx: Ctx, class_id: str, subject: str, term_id: str | None = None) -> dict:
    subject = text(subject, 60)
    if not subject:
        raise bad_request("Choose a subject.")
    with db.reader() as c:
        P.check_class(c, ctx, "results", class_id)
        term = current_term(c, ctx.org_id, term_id)
        klass = _class(c, ctx, class_id)
        cfg = settings_of(c, ctx.org_id)
        scores = {r["student_id"]: r for r in c.query("SELECT * FROM results WHERE term_id = ? AND class_id = ? AND subject = ?",
                                                      (term["id"], class_id, subject))}
        published = {r["student_id"] for r in c.query("SELECT student_id FROM report_cards WHERE term_id = ? AND status = 'published'", (term["id"],))}
        students = _students(c, class_id)
        # this class's courses (and any not tied to a class), with this term's published tests
        spaces = c.query("SELECT id, code, title FROM courses WHERE organization_id = ? AND status <> 'Practice' "
                         "AND (school_class_id = ? OR school_class_id IS NULL)"
                         + ("" if ctx.role in ("admin", "staff") else " AND instructor_id = ?") + " ORDER BY code",
                         (ctx.org_id, class_id) if ctx.role in ("admin", "staff") else (ctx.org_id, class_id, ctx.user_id))
        for sp in spaces:
            sp["tests"] = c.query("SELECT id, title, kind FROM tests WHERE course_id = ? AND status <> 'Draft' "
                                  "AND (term_id = ? OR term_id IS NULL) ORDER BY created_at", (sp["id"], term["id"]))
    return {"class": klass["name"], "subject": subject, "term_id": term["id"], "ca_max": cfg["ca_max"], "exam_max": cfg["exam_max"],
            "spaces": [sp for sp in spaces if sp["tests"]],
            "rows": [{"id": s["id"], "name": s["name"], "ca": (scores.get(s["id"]) or {}).get("ca_score"),
                      "exam": (scores.get(s["id"]) or {}).get("exam_score"), "total": (scores.get(s["id"]) or {}).get("total"),
                      "grade": (scores.get(s["id"]) or {}).get("grade", ""), "locked": s["id"] in published} for s in students]}


def save_scores(db: Database, ctx: Ctx, class_id: str, subject: str, rows: list[dict], term_id: str | None = None) -> dict:
    org_id = org_of(ctx)
    subject = text(subject, 60)
    if not subject:
        raise bad_request("Choose a subject.")
    with db.tx() as c:
        P.check_class(c, ctx, "results", class_id, P.EDIT)
        term = current_term(c, org_id, term_id)
        klass = _class(c, ctx, class_id)
        cfg = settings_of(c, org_id)
        members = {s["id"] for s in _students(c, class_id)}
        approver = P.has(c, ctx, "results", P.APPROVE)
        changed = 0
        for row in rows or []:
            sid = row.get("id")
            if sid not in members:
                continue
            if not approver and c.one("SELECT id FROM report_cards WHERE term_id = ? AND student_id = ? AND status = 'published'",
                                      (term["id"], sid)):
                raise conflict("A report card is already published for one of these students. Ask the exams officer to change it.")
            ca, exam = _score(row.get("ca"), cfg["ca_max"], "CA"), _score(row.get("exam"), cfg["exam_max"], "Exam")
            if ca is None and exam is None:
                c.execute("DELETE FROM results WHERE term_id = ? AND student_id = ? AND subject = ?", (term["id"], sid, subject))
                continue
            total = round((ca or 0) + (exam or 0), 1)
            c.execute("DELETE FROM results WHERE term_id = ? AND student_id = ? AND subject = ?", (term["id"], sid, subject))
            c.execute("INSERT INTO results (id, organization_id, term_id, class_id, student_id, subject, ca_score, exam_score, total, "
                      "grade, entered_by, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (new_id(), org_id, term["id"], class_id, sid, subject, ca, exam, total, grade_for(total, cfg["grades"]),
                       ctx.user_id, iso()))
            changed += 1
        audit(c, org_id, ctx.user_id, "scores_saved", f"{klass['name']} {subject}: {changed} students")
    return score_sheet(db, ctx, class_id, subject, term_id)


def fill_ca_from_tests(db: Database, ctx: Ctx, class_id: str, subject: str, course_id: str, test_ids: list,
                       term_id: str | None = None) -> dict:
    """CA for a subject from the class's marks on tests in one of the teacher's courses, scaled to
    the CA maximum. A missing or unmarked test counts as 0. Exam scores are kept."""
    with db.reader() as c:
        P.check_class(c, ctx, "results", class_id, P.EDIT)
        space = c.one("SELECT * FROM courses WHERE id = ? AND organization_id = ?", (course_id, ctx.org_id))
        if not space or (ctx.role == "instructor" and space["instructor_id"] != ctx.user_id):
            raise not_found("That course was not found.")
        term = current_term(c, ctx.org_id, term_id)
        tests = [t["id"] for t in c.query("SELECT id FROM tests WHERE course_id = ? AND status <> 'Draft' "
                                          "AND (term_id = ? OR term_id IS NULL)", (course_id, term["id"]))
                 if not test_ids or t["id"] in set(test_ids)]
        if not tests:
            raise bad_request(f"Choose at least one published test from this {I.word(c, ctx.org_id, 'term')}.")
        cfg = settings_of(c, ctx.org_id)
        students = _students(c, class_id)
        holes = ",".join("?" * len(tests))
        best: dict[str, dict[str, float]] = {}
        for r in c.query(f"SELECT test_id, student_id, MAX(score * 1.0 / max_score) AS pct FROM submissions WHERE test_id IN ({holes}) "
                         f"AND status = 'Graded' AND score IS NOT NULL AND max_score > 0 GROUP BY test_id, student_id", tuple(tests)):
            best.setdefault(r["student_id"], {})[r["test_id"]] = max(0.0, min(1.0, float(r["pct"])))
        existing = {r["student_id"]: r for r in c.query("SELECT * FROM results WHERE term_id = ? AND class_id = ? AND subject = ?",
                                                        (term["id"], class_id, text(subject, 60)))}
    rows = [{"id": s["id"], "exam": (existing.get(s["id"]) or {}).get("exam_score"),
             "ca": round(sum(best.get(s["id"], {}).get(t, 0.0) for t in tests) / len(tests) * cfg["ca_max"], 1)} for s in students]
    return save_scores(db, ctx, class_id, subject, rows, term_id)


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


def class_ranking(c: Conn, term_id: str, class_id: str) -> dict[str, tuple[int, float, int]]:
    """student_id -> (position, total score across subjects, class size). Equal totals share a place."""
    members = [r["student_id"] for r in c.query("SELECT student_id FROM class_students WHERE class_id = ?", (class_id,))]
    sums = {r["student_id"]: round(r["t"] or 0, 1) for r in c.query(
        "SELECT student_id, SUM(total) AS t FROM results WHERE term_id = ? AND class_id = ? AND total IS NOT NULL GROUP BY student_id",
        (term_id, class_id))}
    return {sid: (1 + sum(1 for v in sums.values() if v > t), t, len(members)) for sid, t in sums.items()}


def broadsheet(db: Database, ctx: Ctx, class_id: str, term_id: str | None = None) -> dict:
    with db.reader() as c:
        P.check_class(c, ctx, "results", class_id)
        term = current_term(c, ctx.org_id, term_id)
        klass = _class(c, ctx, class_id)
        cfg = settings_of(c, ctx.org_id)
        students = _students(c, class_id)
        results = c.query("SELECT student_id, subject, ca_score, exam_score, total, grade FROM results WHERE term_id = ? AND class_id = ?",
                          (term["id"], class_id))
        cards = {r["student_id"]: r for r in c.query("SELECT * FROM report_cards WHERE term_id = ?", (term["id"],))}
    subjects = sorted({r["subject"] for r in results})
    by = {(r["student_id"], r["subject"]): r for r in results}
    rows = []
    for s in students:
        scores = {sub: by[(s["id"], sub)]["total"] for sub in subjects if (s["id"], sub) in by}
        totals = [v for v in scores.values() if v is not None]
        rows.append({"id": s["id"], "name": s["name"], "scores": scores,
                     "grades": {sub: by[(s["id"], sub)]["grade"] for sub in subjects if (s["id"], sub) in by},
                     "total": round(sum(totals), 1), "average": round(sum(totals) / len(totals), 1) if totals else None,
                     "missing": [sub for sub in subjects if (s["id"], sub) not in by],
                     "card": (cards.get(s["id"]) or {}).get("status", "none")})
    ranked = sorted([r for r in rows if r["average"] is not None], key=lambda r: -r["total"])
    for r in ranked:   # by total score across all subjects; equal totals share a position
        r["position"] = 1 + sum(1 for x in ranked if x["total"] > r["total"])
        r["position_label"] = ordinal(r["position"])
        r["out_of"] = len(students)
    checks = []
    for r in rows:
        if r["missing"]:
            checks.append(f"{r['name']} has no score in {', '.join(r['missing'][:4])}.")
    for sub in subjects:
        vals = [by[(s['id'], sub)]['total'] for s in students if (s["id"], sub) in by]
        if vals and len(set(vals)) == 1 and len(vals) > 3:
            checks.append(f"Every student has the same {sub} score ({vals[0]:g}); check it was entered correctly.")
    return {"class": klass["name"], "term_id": term["id"], "term": f"{term['session']} {term['name']}", "subjects": subjects,
            "rows": sorted(rows, key=lambda r: r.get("position") or 10**6), "show_positions": cfg["positions"], "checks": checks,
            "class_size": len(students),
            "class_average": round(sum(r["average"] for r in ranked) / len(ranked), 1) if ranked else None}


# ---------------------------------------------------------------- report cards

def report_card(db: Database, ctx: Ctx, student_id: str, term_id: str | None = None) -> dict:
    with db.reader() as c:
        if ctx.role == "parent":
            check_child(c, ctx, student_id)
        elif ctx.role == "student":
            if student_id != ctx.user_id:
                raise forbidden("You can only see your own report card.")
        else:
            P.check_student(c, ctx, "results", student_id)
        term = current_term(c, ctx.org_id, term_id)
        card = c.one("SELECT * FROM report_cards WHERE term_id = ? AND student_id = ?", (term["id"], student_id))
        if ctx.role in ("parent", "student") and (not card or card["status"] != "published"):
            raise not_found("This term's report card has not been published yet.")
        student = c.one("SELECT u.name, u.matric, o.name AS school FROM users u JOIN organizations o ON o.id = u.organization_id "
                        "WHERE u.id = ? AND u.organization_id = ?", (student_id, ctx.org_id))
        if not student:
            raise not_found("That student was not found.")
        rows = c.query("SELECT * FROM results WHERE term_id = ? AND student_id = ? ORDER BY subject", (term["id"], student_id))
        klass = c.one("SELECT k.id, k.name FROM class_students cs JOIN school_classes k ON k.id = cs.class_id WHERE cs.student_id = ?",
                      (student_id,))
        since = term["starts_on"] or None
        att = attendance_rate(c, student_id, since)
        cfg = settings_of(c, ctx.org_id)
    position = out_of = grand = None
    if klass and cfg["positions"]:
        with db.reader() as c:
            rank = class_ranking(c, term["id"], klass["id"]).get(student_id)
        if rank:
            position, grand, out_of = rank
    totals = [r["total"] for r in rows if r["total"] is not None]
    return {"student_id": student_id, "student": student["name"], "matric": student["matric"] or "", "school": student["school"],
            "class_name": (klass or {}).get("name", ""), "term_id": term["id"], "term": f"{term['session']} {term['name']}",
            "subjects": [{"subject": r["subject"], "ca": r["ca_score"], "exam": r["exam_score"], "total": r["total"],
                          "grade": r["grade"], "remark": GRADE_WORDS.get(r["grade"], "")} for r in rows],
            "average": round(sum(totals) / len(totals), 1) if totals else None, "position": position,
            "position_label": ordinal(position) if position else "", "out_of": out_of,
            "total": grand if grand is not None else round(sum(totals), 1), "attendance": att, "teacher_comment": (card or {}).get("teacher_comment", ""),
            "principal_comment": (card or {}).get("principal_comment", ""), "status": (card or {}).get("status", "draft")}


def save_card(db: Database, ctx: Ctx, student_id: str, data: dict, term_id: str | None = None) -> dict:
    org_id = org_of(ctx)
    with db.tx() as c:
        P.check_student(c, ctx, "results", student_id, P.EDIT)
        term = current_term(c, org_id, term_id)
        card = c.one("SELECT * FROM report_cards WHERE term_id = ? AND student_id = ?", (term["id"], student_id))
        approver = P.has(c, ctx, "results", P.APPROVE)
        if card and card["status"] == "published" and not approver:
            raise conflict("This report card is published. Ask the exams officer or principal to change it.")
        teacher = text(data.get("teacher_comment", (card or {}).get("teacher_comment", "")), 600)
        principal = (card or {}).get("principal_comment", "")
        if "principal_comment" in data:
            if not approver:
                raise forbidden("Only the principal or exams officer writes the principal's comment.")
            principal = text(data["principal_comment"], 600)
        status = (card or {}).get("status", "draft")
        if data.get("status") in ("draft", "published"):
            if not approver:
                raise forbidden("Only someone who can approve results can publish report cards.")
            status = data["status"]
        if card:
            c.execute("UPDATE report_cards SET teacher_comment = ?, principal_comment = ?, status = ?, updated_at = ? WHERE id = ?",
                      (teacher, principal, status, iso(), card["id"]))
        else:
            c.execute("INSERT INTO report_cards (id, organization_id, term_id, student_id, teacher_comment, principal_comment, status, updated_at) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (new_id(), org_id, term["id"], student_id, teacher, principal, status, iso()))
        if status == "published" and (not card or card["status"] != "published"):
            parents = [r["parent_id"] for r in c.query("SELECT parent_id FROM guardians WHERE student_id = ?", (student_id,))]
            notify_many(c, org_id=org_id, user_ids=[student_id, *parents], title="Report card published",
                        body=f"The {term['session']} {term['name']} report card is ready.", kind="success")
            audit(c, org_id, ctx.user_id, "report_card_published", student_id)
    return report_card(db, ctx, student_id, term_id)


def publish_class(db: Database, ctx: Ctx, class_id: str, term_id: str | None = None) -> dict:
    with db.reader() as c:
        P.check_class(c, ctx, "results", class_id, P.APPROVE)
        students = [s["id"] for s in _students(c, class_id)]
    for sid in students:
        save_card(db, ctx, sid, {"status": "published"}, term_id)
    return {"published": len(students)}


def student_terms(db: Database, ctx: Ctx, student_id: str) -> list[dict]:
    with db.reader() as c:
        if ctx.role == "parent":
            check_child(c, ctx, student_id)
        elif ctx.role == "student" and student_id != ctx.user_id:
            raise forbidden("You can only see your own results.")
        rows = c.query("SELECT t.id, t.session, t.name FROM report_cards r JOIN terms t ON t.id = r.term_id "
                       "WHERE r.student_id = ? AND r.status = 'published' ORDER BY t.starts_on DESC", (student_id,))
    return [{"id": r["id"], "label": f"{r['session']} {r['name']}"} for r in rows]


def draft_comments(db: Database, ctx: Ctx, class_id: str, term_id: str | None = None) -> list[dict]:
    """Draft each student's form-teacher comment from their results and
    attendance. Drafts only: the teacher edits and saves them."""
    from app.school import ai
    sheet = broadsheet(db, ctx, class_id, term_id)
    with db.reader() as c:
        P.check_class(c, ctx, "results", class_id, P.EDIT)
        term = current_term(c, ctx.org_id, term_id)
        att = {r["id"]: attendance_rate(c, r["id"], term["starts_on"] or None) for r in sheet["rows"]}
    out = []
    for r in sheet["rows"][:60]:
        if not r["scores"]:
            continue
        first = r["name"].split()[0]
        best = max(r["scores"], key=r["scores"].get)
        weak = min(r["scores"], key=r["scores"].get)
        a = att[r["id"]]
        level = "an excellent" if (r["average"] or 0) >= 70 else "a good" if (r["average"] or 0) >= 55 else "a fair" if (r["average"] or 0) >= 45 else "a difficult"
        fallback = (f"{first} had {level} term with an average of {r['average']:g}. {first} did best in {best}"
                    + (f" and should give more attention to {weak}." if weak != best else ".")
                    + (f" Attendance was {a['rate']}%." if a["rate"] is not None else ""))
        facts = (f"Student first name: {first}. Average {r['average']:g}. Subjects: "
                 + ", ".join(f"{s} {v:g}" for s, v in r["scores"].items())
                 + (f". Attendance {a['rate']}%." if a["rate"] is not None else "."))
        text_, by_ai = ai.write(db, ctx, "report_comment",
                                "Write one encouraging, specific form-teacher comment (2 sentences, under 45 words) for a report card. "
                                "Name one strength and one thing to work on. Facts: " + facts, fallback, 120)
        out.append({"id": r["id"], "name": r["name"], "comment": text_, "ai": by_ai})
    return out
