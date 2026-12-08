"""Numbers for the dashboards, computed from real data."""

from collections import Counter
from datetime import date, datetime, timedelta, timezone

from app.core.context import Ctx
from app.core.db import Conn, loads
from app.services import basics as basics_service


def _pct(score, max_score) -> int | None:
    if score is None or not max_score:
        return None
    return round(score / max_score * 100)


def _day(text: str) -> date:
    return datetime.strptime(text[:10], "%Y-%m-%d").date()


def streak(dates: list[str]) -> int:
    days = {_day(d) for d in dates if d}
    today = datetime.now(timezone.utc).date()
    cursor = today if today in days else today - timedelta(days=1)
    count = 0
    while cursor in days:
        count += 1
        cursor -= timedelta(days=1)
    return count


# ---------------------------------------------------------------- learner

def course_progress(c: Conn, user_id: str, course: dict) -> dict:
    """Lessons the student has marked complete out of the lessons published so far, and
    the key concepts (Basics) of those lessons they have mastered."""
    total = c.scalar(
        "SELECT COUNT(*) FROM notes WHERE course_id = ? AND status = 'published'", (course["id"],)) or 0
    done = c.scalar(
        "SELECT COUNT(*) FROM note_progress p JOIN notes n ON n.id = p.note_id "
        "WHERE p.user_id = ? AND p.done = 1 AND n.course_id = ? AND n.status = 'published'",
        (user_id, course["id"])) or 0
    completion = min(100, round(done / total * 100)) if total else 0
    concepts = c.scalar(
        "SELECT COUNT(DISTINCT u.unit_id) FROM basics_units u JOIN notes n ON n.id = u.note_id "
        "WHERE n.course_id = ? AND n.status = 'published'", (course["id"],)) or 0
    mastered = c.scalar(
        "SELECT COUNT(DISTINCT m.unit_id) FROM mastery_attempts m JOIN basics_units u ON u.unit_id = m.unit_id "
        "JOIN notes n ON n.id = u.note_id WHERE m.user_id = ? AND m.mastered = 1 AND n.course_id = ? "
        "AND n.status = 'published'", (user_id, course["id"])) or 0
    return {"completion": completion, "lessons_left": max(total - done, 0), "lessons_total": total,
            "lessons_done": done, "concepts": concepts, "concepts_mastered": mastered}


def learner_dashboard(c: Conn, ctx: Ctx, courses: list[dict]) -> dict:
    totals = basics_service.learner_totals(c, ctx.user_id)
    started = c.scalar("SELECT COUNT(*) FROM basics_progress WHERE user_id = ?", (ctx.user_id,)) or 0
    full = c.scalar("SELECT COUNT(*) FROM basics_progress WHERE user_id = ? AND phases_done >= ?",
                    (ctx.user_id, basics_service.PHASES)) or 0
    stamps = [r["d"] for r in c.query(
        "SELECT updated_at AS d FROM basics_progress WHERE user_id = ? UNION ALL "
        "SELECT created_at AS d FROM mastery_attempts WHERE user_id = ?", (ctx.user_id, ctx.user_id))]
    week = datetime.now(timezone.utc).date() - timedelta(days=6)
    active, review = [0] * 7, [0] * 7

    for r in c.query("SELECT updated_at AS d FROM basics_progress WHERE user_id = ?", (ctx.user_id,)):
        if _day(r["d"]) >= week:
            active[_day(r["d"]).weekday()] += 1
    for r in c.query("SELECT created_at AS d FROM mastery_attempts WHERE user_id = ?", (ctx.user_id,)):
        if _day(r["d"]) >= week:
            review[_day(r["d"]).weekday()] += 1

    overall = [x["completion"] for x in courses if "completion" in x]
    return {
        **totals,
        "basics_completion": round(full / started * 100) if started else 0,
        "course_completion": round(sum(overall) / len(overall)) if overall else 0,
        "streak_days": streak(stamps),
        "activity": {"active": active, "review": review},
    }


def _analytics_from(subs: list[dict], totals: dict, notes: list[dict]) -> dict:
    """The analysis shown to an instructor for one student, from its raw rows."""
    graded = [(s, _pct(s["score"], s["max_score"])) for s in subs if s["score"] is not None]
    percents = [p for _, p in graded if p is not None]
    acc = round(sum(percents) / len(percents)) if percents else 0

    per_course: dict[str, list[int]] = {}
    for s, p in graded:
        if p is not None:
            per_course.setdefault(s["code"], []).append(p)

    trend = percents[-6:]
    trend = [trend[0] if trend else acc] * (6 - len(trend)) + trend if trend else [0] * 6

    missed = Counter()
    for s in subs:
        for q in (loads(s["diagnosis_json"], {}) or {}).get("questions", []):
            for f in q.get("failures", []):
                missed[f["name"]] += 1

    note_pct = round(sum(1 for n in notes if n["done"]) / len(notes) * 100) if notes else 0

    if not percents:
        status = "No data yet"
    elif acc < 65 or trend[5] - trend[2] <= -8:
        status = "At risk"
    else:
        status = "On track"

    return {
        "c": [[code, round(sum(v) / len(v))] for code, v in per_course.items()],
        "acc": acc, "t": trend, "m": [[n, k] for n, k in missed.most_common(3)],
        "mas": totals["average_mastery"], "note": note_pct,
        "ns": [[n["title"], 100 if n["done"] else 0] for n in notes[:3]], "st": status,
        "graded": len(percents),
    }


_SUBS_SQL = (
    "SELECT s.student_id, s.score, s.max_score, s.diagnosis_json, s.submitted_at, co.code, t.title "
    "FROM submissions s JOIN tests t ON t.id = s.test_id JOIN courses co ON co.id = t.course_id AND co.status <> 'Practice' "
)


def student_analytics(c: Conn, student_id: str, org_id: str) -> dict:
    """The analysis shown to an instructor for one student."""
    return students_analytics(c, [student_id], org_id)[student_id]


def students_analytics(c: Conn, student_ids: list[str], org_id: str) -> dict[str, dict]:
    """The same analysis for many students with a handful of queries in total
    (an admin dashboard for 2,500 students must not run 12,000 queries)."""
    out: dict[str, dict] = {}
    ids = list(dict.fromkeys(student_ids))
    if not ids:
        return out

    published = c.query(
        "SELECT id, title, course_id FROM notes WHERE organization_id = ? AND status = 'published' "
        "AND course_id IS NOT NULL ORDER BY created_at, id", (org_id,))

    for start in range(0, len(ids), 400):
        chunk = ids[start:start + 400]
        marks = ",".join("?" for _ in chunk)

        subs: dict[str, list] = {i: [] for i in chunk}
        for r in c.query(
                _SUBS_SQL + f"WHERE s.organization_id = ? AND s.student_id IN ({marks}) "
                "ORDER BY s.student_id, s.submitted_at", [org_id, *chunk]):
            subs[r["student_id"]].append(r)

        best: dict[str, list] = {i: [] for i in chunk}
        for r in c.query(
                f"SELECT user_id, unit_id, MAX(score) AS best, MAX(mastered) AS mastered FROM mastery_attempts "
                f"WHERE user_id IN ({marks}) GROUP BY user_id, unit_id", chunk):
            best[r["user_id"]].append(r)

        phases = {r["user_id"]: r for r in c.query(
            f"SELECT user_id, COALESCE(SUM(phases_done), 0) AS phases, COUNT(*) AS units "
            f"FROM basics_progress WHERE user_id IN ({marks}) GROUP BY user_id", chunk)}

        courses: dict[str, set] = {i: set() for i in chunk}
        for r in c.query(f"SELECT user_id, course_id FROM enrollments WHERE user_id IN ({marks}) AND ended_at IS NULL", chunk):
            courses[r["user_id"]].add(r["course_id"])

        done: dict[str, set] = {i: set() for i in chunk}
        for r in c.query(
                f"SELECT user_id, note_id FROM note_progress WHERE done = 1 AND user_id IN ({marks})", chunk):
            done[r["user_id"]].add(r["note_id"])

        for sid in chunk:
            rows = best[sid]
            scores = [r["best"] for r in rows if r["best"] is not None]
            totals = {
                "concepts_mastered": sum(1 for r in rows if r["mastered"]),
                "phases_completed": (phases.get(sid) or {}).get("phases", 0),
                "units_started": (phases.get(sid) or {}).get("units", 0),
                "average_mastery": round((sum(scores) / len(scores) if scores else 0) * 100),
            }
            notes = [
                {"id": n["id"], "title": n["title"], "done": n["id"] in done[sid]}
                for n in published if n["course_id"] in courses[sid]
            ]
            out[sid] = _analytics_from(subs[sid], totals, notes)

    return out


# ---------------------------------------------------------------- instructor / admin

def _missed_counter(rows: list[dict]) -> Counter:
    missed = Counter()
    for r in rows:
        for q in (loads(r["diagnosis_json"], {}) or {}).get("questions", []):
            for f in q.get("failures", []):
                missed[f["name"]] += 1
    return missed


def instructor_stats(c: Conn, ctx: Ctx, analytics: dict) -> dict:
    students = c.scalar(
        "SELECT COUNT(DISTINCT e.user_id) FROM enrollments e JOIN courses co ON co.id = e.course_id AND e.ended_at IS NULL "
        "WHERE co.instructor_id = ? AND co.organization_id = ?", (ctx.user_id, ctx.org_id)) or 0
    rows = c.query(
        "SELECT s.status, s.score, s.max_score, s.submitted_at, s.diagnosis_json, s.graded_at "
        "FROM submissions s JOIN tests t ON t.id = s.test_id JOIN courses co ON co.id = t.course_id "
        "WHERE co.instructor_id = ? AND s.organization_id = ?", (ctx.user_id, ctx.org_id))
    cutoff = (datetime.now(timezone.utc) - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
    pending = [r for r in rows if r["status"] == "Ungraded"]
    weekly = [[] for _ in range(7)]
    for r in rows:
        p = _pct(r["score"], r["max_score"])
        if p is not None and r["graded_at"]:
            weekly[_day(r["graded_at"]).weekday()].append(p)

    distribution = c.query(
        "SELECT co.code, COUNT(e.user_id) AS n FROM courses co LEFT JOIN enrollments e ON e.course_id = co.id AND e.ended_at IS NULL "
        "WHERE co.instructor_id = ? AND co.organization_id = ? GROUP BY co.code ORDER BY co.code",
        (ctx.user_id, ctx.org_id))

    return {
        "students": students,
        "pending": len(pending),
        "overdue": sum(1 for r in pending if r["submitted_at"] < cutoff),
        "at_risk": sum(1 for a in analytics.values() if a["st"] == "At risk"),
        "missed_concepts": [[n, k] for n, k in _missed_counter(rows).most_common(3)],
        "weekly": [round(sum(w) / len(w)) if w else 0 for w in weekly],
        "distribution": [[d["code"], d["n"]] for d in distribution],
    }


def admin_stats(c: Conn, ctx: Ctx) -> dict:
    org = ctx.org_id
    one = lambda sql, *p: c.scalar(sql, p) or 0
    per_day = [0] * 7
    week = datetime.now(timezone.utc).date() - timedelta(days=6)
    for r in c.query("SELECT created_at AS d FROM basics_units WHERE organization_id = ?", (org,)):
        if _day(r["d"]) >= week:
            per_day[_day(r["d"]).weekday()] += 1

    gaps: Counter = Counter()
    for r in c.query(
        "SELECT u.department, s.diagnosis_json FROM submissions s JOIN users u ON u.id = s.student_id "
        "WHERE s.organization_id = ?", (org,)):
        gaps[r["department"] or "Unassigned"] += sum(_missed_counter([r]).values())

    return {
        "students": one("SELECT COUNT(*) FROM users WHERE organization_id = ? AND role = 'student' AND status = 'Active'", org),
        "instructors": one("SELECT COUNT(*) FROM users WHERE organization_id = ? AND role = 'instructor'", org),
        "courses": one("SELECT COUNT(*) FROM courses WHERE organization_id = ? AND status <> 'Practice'", org),
        "missed_flagged": sum(gaps.values()),
        "basics_per_day": per_day,
        "gaps_by_department": [[d, n] for d, n in gaps.most_common(6)],
        "failed_items": [
            {"title": r["title"], "kind": "submission", "error": r["error"]}
            for r in c.query(
                "SELECT t.title, s.error FROM submissions s JOIN tests t ON t.id = s.test_id "
                "WHERE s.organization_id = ? AND s.status = 'failed' ORDER BY s.submitted_at DESC LIMIT 5", (org,))
        ] + [
            {"title": r["title"], "kind": "note", "error": r["basics_error"]}
            for r in c.query(
                "SELECT title, basics_error FROM notes WHERE organization_id = ? AND basics_status = 'failed' LIMIT 5", (org,))
        ],
    }
