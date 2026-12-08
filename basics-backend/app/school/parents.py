"""The parent's side: each child's fees, attendance, report cards and Basics
progress, online payment, and an assistant that answers from those figures."""

from __future__ import annotations

from app.core.context import Ctx
from app.core.db import Conn, Database
from app.core.errors import forbidden
from app.school import ai
from app.school.academics import attendance_rate, student_terms
from app.school.institution import is_university
from app.school.core import children_of, class_of
from app.school.money import _invoice_out, online_ready


def _child(c: Conn, ctx: Ctx, child: dict) -> dict:
    term = c.one("SELECT * FROM terms WHERE organization_id = ? AND is_current = 1", (ctx.org_id,))
    inv = c.one("SELECT i.*, '' AS student_name, '' AS class_name FROM invoices i WHERE i.student_id = ? AND i.term_id = ?",
                (child["id"], term["id"])) if term else None
    mastered = c.scalar("SELECT COUNT(DISTINCT unit_id) FROM mastery_attempts WHERE user_id = ? AND mastered = 1", (child["id"],)) or 0
    started = c.scalar("SELECT COUNT(*) FROM basics_progress WHERE user_id = ?", (child["id"],)) or 0
    klass = class_of(c, child["id"])
    return {"work": _work(c, child["id"]), "practice": _practice(c, child["id"]),"id": child["id"], "name": child["name"], "matric": child["matric"] or "", "class_name": (klass or {}).get("name", ""),
            "term": f"{term['session']} {term['name']}" if term else "",
            "invoice": _invoice_out(c, inv) if inv else None,
            "attendance": attendance_rate(c, child["id"], (term or {}).get("starts_on") or None),
            "basics": {"started": started, "mastered": mastered}}


def _work(c: Conn, student_id: str) -> dict:
    """Assignments in the child's current courses: how many are done, waiting or overdue,
    their average mark, and the latest marked ones."""
    tests = c.query("SELECT t.id, t.title, t.due_at, co.code FROM tests t JOIN courses co ON co.id = t.course_id "
                    "JOIN enrollments e ON e.course_id = co.id AND e.user_id = ? AND e.ended_at IS NULL "
                    "WHERE t.status = 'Published' AND co.status <> 'Practice'", (student_id,))
    subs = {r["test_id"]: r for r in c.query(
        "SELECT s.test_id, s.status, s.score, s.max_score, s.submitted_at, s.graded_at FROM submissions s "
        "JOIN tests t ON t.id = s.test_id WHERE s.student_id = ? AND t.kind <> 'Practice'", (student_id,))}
    from app.core.db import iso
    now = iso()
    done = [t for t in tests if t["id"] in subs]
    waiting = [t for t in tests if t["id"] not in subs]
    overdue = [t for t in waiting if t["due_at"] and t["due_at"] < now]
    marked = [s for s in subs.values() if s["status"] == "Graded" and s["score"] is not None and s["max_score"]]
    avg = round(100 * sum(s["score"] / s["max_score"] for s in marked) / len(marked)) if marked else None
    names = {r["id"]: r for r in c.query("SELECT t.id, t.title, co.code FROM tests t JOIN courses co ON co.id = t.course_id "
                                         "WHERE t.id IN (SELECT test_id FROM submissions WHERE student_id = ?)", (student_id,))}
    recent = sorted((s for s in marked if s["test_id"] in names), key=lambda s: s["graded_at"] or s["submitted_at"] or "", reverse=True)[:4]
    return {"total": len(tests), "done": len(done), "waiting": len(waiting), "overdue": len(overdue), "average": avg,
            "recent": [{"title": names[s["test_id"]]["title"], "course": names[s["test_id"]]["code"],
                        "percent": round(100 * s["score"] / s["max_score"]), "at": s["graded_at"] or s["submitted_at"]} for s in recent]}


def _practice(c: Conn, student_id: str) -> dict:
    rows = c.query("SELECT title, score, max_score, submitted_at FROM practice_attempts WHERE student_id = ? "
                   "AND submitted_at IS NOT NULL ORDER BY submitted_at DESC", (student_id,))
    last = rows[0] if rows else None
    return {"count": len(rows), "last": {"title": last["title"], "at": last["submitted_at"],
                                         "percent": round(100 * last["score"] / last["max_score"]) if last["max_score"] else None} if last else None}


def home(db: Database, ctx: Ctx) -> dict:
    if ctx.role != "parent":
        raise forbidden("This page is for parents.")
    with db.reader() as c:
        kids = [_child(c, ctx, k) for k in children_of(c, ctx)]
        school = c.scalar("SELECT name FROM organizations WHERE id = ?", (ctx.org_id,))
        uni = is_university(c, ctx.org_id)
    for k in kids:
        if uni:
            from app.school.university import my_academics
            a = my_academics(db, ctx, k["id"])
            k["academics"] = {"cgpa": a["cgpa"], "standing": a["standing"], "degree_class": a["degree_class"],
                              "carryovers": len(a["carryovers"]), "level": a["student"]["level"],
                              "department": a["student"]["department"], "last_gpa": (a["terms"][-1]["gpa"] if a["terms"] else None)}
            k["report_terms"] = []
        else:
            k["report_terms"] = student_terms(db, ctx, k["id"])
            k["latest_card"] = None
            if k["report_terms"]:
                from app.school.academics import report_card
                card = report_card(db, ctx, k["id"], k["report_terms"][0]["id"])
                k["latest_card"] = {"term": k["report_terms"][0]["label"], "average": card.get("average"),
                                    "position": card.get("position_label") or "", "out_of": card.get("out_of"),
                                    "total": card.get("total")}
    return {"school": school, "children": kids, "online_payment": online_ready(db, ctx.org_id),
            "institution": "university" if uni else "secondary"}


def ask(db: Database, ctx: Ctx, question: str) -> dict:
    data = home(db, ctx)
    q = (question or "").strip()[:400]
    facts = []
    for k in data["children"]:
        inv = k["invoice"]
        facts.append(f"{k['name']} ({k['class_name'] or 'no class yet'}), {k['term']}: "
                     + (f"fees due ₦{inv['due']:,.2f}, paid ₦{inv['paid']:,.2f}, balance ₦{inv['balance']:,.2f}. "
                        if inv else "no invoice this term yet. ")
                     + (f"Attendance {k['attendance']['rate']}% over {k['attendance']['days']} school days "
                        f"({k['attendance']['absent']} absent). " if k["attendance"]["rate"] is not None else "No attendance marked yet. ")
                     + f"Basics: {k['basics']['mastered']} concepts mastered, {k['basics']['started']} started. "
                     + (_uni_fact(k["academics"]) if k.get("academics") else
                        f"Published report cards: {', '.join(t['label'] for t in k['report_terms'])}." if k["report_terms"]
                        else "No report card published yet."))
    fallback = _rule_answer(q, data)
    prompt = (f"A parent asks: \"{q}\"\nAnswer in 2 to 4 sentences using only these facts. If the facts do not answer it, "
              f"say so and suggest contacting the school office.\nFacts:\n- " + "\n- ".join(facts or ["No children are linked to this account."]))
    text, by_ai = ai.write(db, ctx, "parent_answer", prompt, fallback, 300)
    return {"answer": text, "ai": by_ai}


def _uni_fact(a: dict) -> str:
    if a["cgpa"] is None:
        return "No semester results have been released by Senate yet."
    return (f"{a['level']} level, {a['department']}. CGPA {a['cgpa']:.2f} ({a['degree_class'] or 'no class yet'}), "
            f"last semester GPA {a['last_gpa'] if a['last_gpa'] is not None else 'not out'}, {a['standing']}, "
            f"{a['carryovers']} outstanding carryover course(s).")


def _rule_answer(q: str, data: dict) -> str:
    words = q.lower()
    out = []
    for k in data["children"]:
        inv = k["invoice"]
        if any(w in words for w in ("owe", "fee", "balance", "pay", "debt")):
            out.append(f"{k['name']}'s balance is ₦{inv['balance']:,.2f} of ₦{inv['due']:,.2f}." if inv
                       else f"There is no invoice for {k['name']} this term yet.")
        elif any(w in words for w in ("attend", "absent", "late", "school days")):
            a = k["attendance"]
            out.append(f"{k['name']} was present {a['rate']}% of {a['days']} marked days ({a['absent']} absent)." if a["rate"] is not None
                       else f"No attendance has been marked for {k['name']} yet.")
        elif any(w in words for w in ("result", "report", "grade", "score", "exam")):
            if k.get("academics"):
                out.append(f"{k['name']}: " + _uni_fact(k["academics"]))
            else:
                out.append(f"{k['name']} has report cards for {', '.join(t['label'] for t in k['report_terms'])}; open Results to read them."
                           if k["report_terms"] else f"{k['name']}'s report card has not been published yet.")
        else:
            out.append(f"{k['name']}: balance ₦{(inv or {}).get('balance', 0):,.2f}, attendance "
                       f"{k['attendance']['rate'] if k['attendance']['rate'] is not None else '—'}%, "
                       f"{k['basics']['mastered']} Basics concepts mastered.")
    return " ".join(out) or "No children are linked to your account yet. Please contact the school office."
