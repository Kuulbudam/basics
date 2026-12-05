"""The school at a glance: headline numbers, the approvals waiting for this
person, early warnings about students, and a plain-language briefing."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.core.context import Ctx
from app.core.db import Database, iso, loads
from app.school import ai
from app.school import institution as I
from app.school import permissions as P
from app.school.academics import attendance_rate
from app.school.core import naira, org_of
from app.school.records import reorder_list


def _days_ago(n: int) -> str:
    return (datetime.now(timezone.utc).date() - timedelta(days=n)).isoformat()


def inbox(db: Database, ctx: Ctx) -> list[dict]:
    """Things waiting for this person to approve or act on."""
    org_id = org_of(ctx)
    out: list[dict] = []
    with db.reader() as c:
        lv = P.levels(c, ctx)
        if lv.get("fees", 0) >= P.APPROVE:
            n = c.scalar("SELECT COUNT(*) FROM invoice_lines l JOIN invoices i ON i.id = l.invoice_id "
                         "WHERE i.organization_id = ? AND l.status = 'pending' AND l.requested_by <> ?", (org_id, ctx.user_id))
            if n:
                out.append({"kind": "discounts", "count": n, "label": f"{n} fee discount{'s' if n > 1 else ''} to approve", "page": "fees"})
        if lv.get("finance", 0) >= P.APPROVE:
            n = c.scalar("SELECT COUNT(*) FROM expenses WHERE organization_id = ? AND status = 'pending' AND requested_by <> ?",
                         (org_id, ctx.user_id))
            if n:
                out.append({"kind": "expenses", "count": n, "label": f"{n} expense request{'s' if n > 1 else ''} to decide", "page": "finance"})
        if lv.get("payroll", 0) >= P.APPROVE:
            n = c.scalar("SELECT COUNT(*) FROM payroll_runs WHERE organization_id = ? AND status = 'draft' AND created_by <> ?",
                         (org_id, ctx.user_id))
            if n:
                out.append({"kind": "payroll", "count": n, "label": "Payroll waiting for approval", "page": "payroll"})
        for module, perm, label in (("leave", "hr", "leave request"), ("exeat", "boarding", "exeat request")):
            if lv.get(perm, 0) >= P.APPROVE:
                n = c.scalar("SELECT COUNT(*) FROM school_records WHERE organization_id = ? AND module = ? AND status = 'Pending'",
                             (org_id, module))
                if n:
                    out.append({"kind": module, "count": n, "label": f"{n} {label}{'s' if n > 1 else ''} to decide", "page": "rec:" + module})
        if lv.get("facilities", 0) >= P.EDIT:
            n = c.scalar("SELECT COUNT(*) FROM school_records WHERE organization_id = ? AND module = 'maintenance' AND status = 'Open'", (org_id,))
            if n:
                out.append({"kind": "maintenance", "count": n, "label": f"{n} open maintenance request{'s' if n > 1 else ''}", "page": "rec:maintenance"})
        if I.is_university(c, org_id):
            from app.school.university import inbox_items
            out.extend(inbox_items(c, ctx, org_id))
        if lv.get("inventory", 0) >= P.EDIT:
            low = reorder_list(c, org_id)
            if low:
                out.append({"kind": "stock", "count": len(low), "label": f"{len(low)} store item{'s' if len(low) > 1 else ''} to reorder", "page": "rec:inventory"})
    return out


def early_warnings(db: Database, ctx: Ctx) -> list[dict]:
    """Students who may need attention: low attendance, falling results,
    repeated behaviour incidents. A list for a person to review; nothing is
    sent to anyone."""
    org_id = org_of(ctx)
    with db.reader() as c:
        if not (P.has(c, ctx, "counselling") or P.has(c, ctx, "reports", P.APPROVE) or P.has(c, ctx, "discipline", P.APPROVE)):
            return []
        allowed = P.students_in_scope(c, ctx, "students") if P.has(c, ctx, "students") else None
        students = c.query("SELECT u.id, u.name, k.name AS class_name FROM users u LEFT JOIN class_students cs ON cs.student_id = u.id "
                           "LEFT JOIN school_classes k ON k.id = cs.class_id WHERE u.organization_id = ? AND u.role = 'student' "
                           "AND u.status = 'Active'", (org_id,))
        terms = c.query("SELECT id FROM terms WHERE organization_id = ? ORDER BY is_current DESC, starts_on DESC LIMIT 2", (org_id,))
        incidents = {r["student_id"]: r["n"] for r in c.query(
            "SELECT student_id, COUNT(*) AS n FROM school_records WHERE organization_id = ? AND module = 'behaviour' "
            "AND day >= ? AND data_json NOT LIKE ? GROUP BY student_id", (org_id, _days_ago(30), '%"Commendation"%'))}
        avg = {}
        for i, t in enumerate(terms):
            for r in c.query("SELECT student_id, AVG(total) AS a FROM results WHERE term_id = ? GROUP BY student_id", (t["id"],)):
                avg.setdefault(r["student_id"], [None, None])[i] = r["a"]
        uni = I.is_university(c, org_id)
        cfg = I.config(c, org_id)
        out = []
        for s in students:
            if allowed is not None and s["id"] not in allowed:
                continue
            reasons = []
            if uni:
                from app.school.university import student_record
                rec = student_record(c, org_id, s["id"])
                if rec["cgpa"] is not None and rec["cgpa"] < cfg["probation_below"]:
                    reasons.append(f"CGPA {rec['cgpa']:.2f}, below the probation line")
                if len(rec["carryovers"]) >= 3:
                    reasons.append(f"{len(rec['carryovers'])} outstanding carryovers")
            rate = attendance_rate(c, s["id"], _days_ago(30))
            if rate["rate"] is not None and rate["days"] >= 5 and rate["rate"] < 80:
                reasons.append(f"attendance {rate['rate']}% in the last 30 days")
            now_avg, before = (avg.get(s["id"]) or [None, None])
            if now_avg is not None and before is not None and before - now_avg >= 10:
                reasons.append(f"average fell from {before:.0f} to {now_avg:.0f}")
            if incidents.get(s["id"], 0) >= 2:
                reasons.append(f"{incidents[s['id']]} behaviour incidents this month")
            if reasons:
                out.append({"id": s["id"], "name": s["name"], "class_name": s["class_name"] or "", "reasons": reasons})
    return sorted(out, key=lambda x: -len(x["reasons"]))


def overview(db: Database, ctx: Ctx) -> dict:
    org_id = org_of(ctx)
    data: dict = {}
    with db.reader() as c:
        lv = P.levels(c, ctx)
        data["counts"] = {
            "students": c.scalar("SELECT COUNT(*) FROM users WHERE organization_id = ? AND role = 'student' AND status = 'Active'", (org_id,)),
            "staff": c.scalar("SELECT COUNT(*) FROM users WHERE organization_id = ? AND role IN ('staff', 'instructor', 'admin') AND status = 'Active'", (org_id,)),
            "parents": c.scalar("SELECT COUNT(*) FROM users WHERE organization_id = ? AND role = 'parent'", (org_id,)),
            "classes": c.scalar("SELECT COUNT(*) FROM school_classes WHERE organization_id = ?", (org_id,)),
        }
        term = c.one("SELECT * FROM terms WHERE organization_id = ? AND is_current = 1", (org_id,))
        data["term"] = f"{term['session']} {term['name']}" if term else ""
        uni = I.is_university(c, org_id)
        data["institution"] = I.kind_of(c, org_id)
        if uni:
            data["counts"]["departments"] = c.scalar("SELECT COUNT(*) FROM departments WHERE organization_id = ?", (org_id,))
            data["counts"]["courses"] = c.scalar("SELECT COUNT(*) FROM academic_courses WHERE organization_id = ?", (org_id,))
        today = iso()[:10]
        marks = {r["status"]: r["n"] for r in c.query("SELECT status, COUNT(*) AS n FROM attendance WHERE organization_id = ? AND day = ? GROUP BY status",
                                                      (org_id, today))}
        marked = sum(marks.values())
        data["attendance_today"] = {"marked": marked, "rate": round(100 * (marks.get("present", 0) + marks.get("late", 0)) / marked) if marked else None,
                                    "absent": marks.get("absent", 0)}
        if lv.get("fees") and term:
            row = c.one("SELECT COALESCE(SUM(total_kobo - discount_kobo), 0) AS due, COALESCE(SUM(paid_kobo), 0) AS paid, COUNT(*) AS n, "
                        "SUM(CASE WHEN status = 'paid' THEN 1 ELSE 0 END) AS full FROM invoices WHERE term_id = ? AND status <> 'void'", (term["id"],))
            week = c.scalar("SELECT COALESCE(SUM(amount_kobo), 0) FROM payments WHERE organization_id = ? AND status = 'success' AND paid_at >= ?",
                            (org_id, _days_ago(7)))
            data["fees"] = {"expected": naira(row["due"]), "collected": naira(row["paid"]), "outstanding": naira(max(0, row["due"] - row["paid"])),
                            "invoices": row["n"], "paid_in_full": row["full"] or 0, "this_week": naira(week)}
        if lv.get("finance"):
            data["spending"] = {
                "approved_this_month": naira(c.scalar("SELECT COALESCE(SUM(amount_kobo), 0) FROM expenses WHERE organization_id = ? "
                                                      "AND status IN ('approved', 'paid') AND created_at >= ?", (org_id, iso()[:7]))),
                "pending": c.scalar("SELECT COUNT(*) FROM expenses WHERE organization_id = ? AND status = 'pending'", (org_id,))}
        if lv.get("hr"):
            data["on_leave"] = [r["title"] for r in c.query(
                "SELECT u.name AS title, r.data_json FROM school_records r JOIN users u ON u.id = r.user_id WHERE r.organization_id = ? "
                "AND r.module = 'leave' AND r.status = 'Approved' AND r.day <= ?", (org_id, today))
                if loads(r["data_json"], {}).get("end", "") >= today]
        if lv.get("results") and term and uni:
            stages = {r["stage"]: r["n"] for r in c.query("SELECT stage, COUNT(*) AS n FROM result_sheets WHERE term_id = ? GROUP BY stage",
                                                          (term["id"],))}
            data["results"] = {"released": stages.get("senate", 0),
                               "in_approval": sum(stages.get(k, 0) for k in ("submitted", "department", "faculty")),
                               "registered": c.scalar("SELECT COUNT(DISTINCT student_id) FROM course_registrations WHERE term_id = ? "
                                                      "AND status = 'approved'", (term["id"],))}
        elif lv.get("results") and term:
            data["results"] = {
                "published": c.scalar("SELECT COUNT(*) FROM report_cards WHERE term_id = ? AND status = 'published'", (term["id"],)),
                "average": round(c.scalar("SELECT AVG(total) FROM results WHERE term_id = ?", (term["id"],)) or 0, 1) or None}
    data["inbox"] = inbox(db, ctx)
    data["warnings"] = early_warnings(db, ctx)[:12]
    return data


def briefing(db: Database, ctx: Ctx) -> dict:
    data = overview(db, ctx)
    uni = data.get("institution") == "university"
    facts = [f"{'Semester' if uni else 'School term'}: {data['term'] or 'not set'}.",
             f"{data['counts']['students']} active students, {data['counts']['staff']} staff, "
             + (f"{data['counts'].get('departments', 0)} departments, {data['counts'].get('courses', 0)} courses."
                if uni else f"{data['counts']['classes']} classes.")]
    if data["attendance_today"]["marked"]:
        facts.append(f"Today's attendance: {data['attendance_today']['rate']}% present, {data['attendance_today']['absent']} absent.")
    else:
        facts.append("No registers have been marked today yet.")
    if "fees" in data:
        f = data["fees"]
        pct = round(100 * f["collected"] / f["expected"]) if f["expected"] else 0
        facts.append(f"Fees: ₦{f['collected']:,.0f} collected of ₦{f['expected']:,.0f} expected ({pct}%), "
                     f"₦{f['this_week']:,.0f} in the last 7 days; {f['paid_in_full']} of {f['invoices']} families paid in full.")
    if "spending" in data:
        facts.append(f"Spending approved this month: ₦{data['spending']['approved_this_month']:,.0f}; "
                     f"{data['spending']['pending']} expense requests pending.")
    if data.get("on_leave"):
        facts.append(f"On leave today: {', '.join(data['on_leave'][:6])}.")
    if data.get("results") and uni:
        r = data["results"]
        facts.append(f"Results: {r['released']} course result sheets released by Senate, {r['in_approval']} in approval; "
                     f"{r['registered']} students have approved course registrations.")
    elif data.get("results"):
        facts.append(f"Report cards published this term: {data['results']['published']}.")
    for item in data["inbox"]:
        facts.append(f"Waiting for you: {item['label']}.")
    if data["warnings"]:
        facts.append(f"{len(data['warnings'])} students flagged for attention, for example "
                     + "; ".join(f"{w['name']} ({', '.join(w['reasons'])})" for w in data["warnings"][:3]) + ".")
    fallback = " ".join(facts)
    prompt = (f"Write a short weekly briefing (4 to 6 sentences) for the {'university' if uni else 'school'}'s leadership from these facts. "
              "Lead with what needs a decision, then money, then attendance and results. Facts:\n- " + "\n- ".join(facts))
    text, by_ai = ai.write(db, ctx, "briefing", prompt, fallback, 400)
    return {"text": text, "ai": by_ai, "facts": facts}
