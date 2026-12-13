"""Fees, invoices, payments (offline and Paystack), receipts, debtors,
reminders, bank-transfer matching, expenses and payroll.

All money is whole kobo in the database. Paystack settles into the school's
own bank account through its subaccount (school setting
`paystack_subaccount`); the platform never holds the money."""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import logging
import re
import secrets
from datetime import datetime, timezone

import httpx

from app.core.config import get_settings
from app.core.context import Ctx
from app.core.db import Conn, Database, dumps, iso, loads, new_id
from app.core.errors import AppError, bad_request, conflict, forbidden, not_found
from app.services.auth import audit
from app.services.notifications import notify, notify_many
from app.school import permissions as P
from app.school.core import check_child, class_of, current_term, kobo, naira, org_of, text

logger = logging.getLogger("basics.money")

PAYSTACK = "https://api.paystack.co"


# ---------------------------------------------------------------- fee items

def list_fee_items(db: Database, ctx: Ctx, term_id: str | None = None) -> dict:
    org_id = org_of(ctx)
    with db.reader() as c:
        P.need(c, ctx, "fees")
        term = current_term(c, org_id, term_id)
        rows = c.query("SELECT f.*, k.name AS class_name, ac.code AS course_code, ac.title AS course_title "
                       "FROM fee_items f LEFT JOIN school_classes k ON k.id = f.class_id "
                       "LEFT JOIN academic_courses ac ON ac.id = f.course_id "
                       "WHERE f.term_id = ? AND f.organization_id = ? ORDER BY f.optional, f.basis, f.name", (term["id"], org_id))
    return {"term_id": term["id"], "items": [
        {"id": r["id"], "name": r["name"], "amount": naira(r["amount_kobo"]), "class_id": r["class_id"],
         "class_name": r["class_name"] or "", "section": r["section"], "optional": bool(r["optional"]),
         "basis": r["basis"], "course_id": r["course_id"],
         "course": f"{r['course_code']} {r['course_title']}" if r["course_code"] else "",
         "department": r["department"], "level": r["level"]} for r in rows]}


def save_fee_item(db: Database, ctx: Ctx, item_id: str | None, data: dict) -> dict:
    org_id = org_of(ctx)
    name = text(data.get("name"), 80)
    if not name:
        raise bad_request("Name the fee, for example Tuition.")
    amount = kobo(data.get("amount"))
    with db.tx() as c:
        P.need(c, ctx, "fees", P.EDIT)
        term = current_term(c, org_id, data.get("term_id"))
        class_id = data.get("class_id") or None
        if class_id and not c.one("SELECT id FROM school_classes WHERE id = ? AND organization_id = ?", (class_id, org_id)):
            raise bad_request("That class does not exist.")
        basis = data.get("basis") or "flat"
        if basis not in ("flat", "per_unit", "course"):
            raise bad_request("Charge it once, per credit unit, or for one course.")
        course_id = data.get("course_id") or None
        if basis == "course":
            if not course_id or not c.one("SELECT id FROM academic_courses WHERE id = ? AND organization_id = ?", (course_id, org_id)):
                raise bad_request("Choose the course this fee is for.")
        else:
            course_id = None
        values = (name, amount, class_id, text(data.get("section"), 40), 1 if data.get("optional") else 0,
                  basis, course_id, text(data.get("department"), 80), text(data.get("level"), 10))
        if item_id:
            if not c.one("SELECT id FROM fee_items WHERE id = ? AND organization_id = ?", (item_id, org_id)):
                raise not_found("That fee was not found.")
            c.execute("UPDATE fee_items SET name = ?, amount_kobo = ?, class_id = ?, section = ?, optional = ?, basis = ?, "
                      "course_id = ?, department = ?, level = ? WHERE id = ?", (*values, item_id))
        else:
            item_id = new_id()
            c.execute("INSERT INTO fee_items (id, organization_id, term_id, name, amount_kobo, class_id, section, optional, "
                      "basis, course_id, department, level, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (item_id, org_id, term["id"], *values, iso()))
        # Invoices already sent for this term follow the change at once: a new
        # compulsory fee is added to every student it applies to (parents see it
        # straight away), and a changed amount or class updates the lines.
        term_id = c.scalar("SELECT term_id FROM fee_items WHERE id = ?", (item_id,))
        touched = 0
        for inv in c.query("SELECT id FROM invoices WHERE term_id = ? AND organization_id = ? AND status <> 'void'", (term_id, org_id)):
            if _refresh_lines(c, inv["id"]):
                touched += 1
        audit(c, org_id, ctx.user_id, "fee_item_saved", f"{name} {naira(amount)}; {touched} invoices updated")
    return {"id": item_id, "invoices_updated": touched}


def delete_fee_item(db: Database, ctx: Ctx, item_id: str) -> None:
    org_id = org_of(ctx)
    with db.tx() as c:
        P.need(c, ctx, "fees", P.APPROVE)
        row = c.one("SELECT name FROM fee_items WHERE id = ? AND organization_id = ?", (item_id, org_id))
        if not row:
            raise not_found("That fee was not found.")
        invoices = [r["invoice_id"] for r in c.query("SELECT DISTINCT invoice_id FROM invoice_lines WHERE fee_item_id = ?", (item_id,))]
        c.execute("DELETE FROM invoice_lines WHERE fee_item_id = ? AND kind = 'fee'", (item_id,))
        c.execute("DELETE FROM fee_items WHERE id = ?", (item_id,))
        for inv in invoices:
            _recompute(c, inv)
        audit(c, org_id, ctx.user_id, "fee_item_deleted", row["name"])


# ---------------------------------------------------------------- invoices

def _recompute(c: Conn, invoice_id: str) -> None:
    total = c.scalar("SELECT COALESCE(SUM(amount_kobo), 0) FROM invoice_lines WHERE invoice_id = ? AND kind = 'fee' AND status = 'active'",
                     (invoice_id,)) or 0
    discount = c.scalar("SELECT COALESCE(SUM(amount_kobo), 0) FROM invoice_lines WHERE invoice_id = ? AND kind = 'discount' AND status = 'active'",
                        (invoice_id,)) or 0
    paid = c.scalar("SELECT COALESCE(SUM(amount_kobo), 0) FROM payments WHERE invoice_id = ? AND status = 'success'",
                    (invoice_id,)) or 0
    due = max(0, total - discount)
    current = c.scalar("SELECT status FROM invoices WHERE id = ?", (invoice_id,))
    status = "void" if current == "void" else ("paid" if paid >= due and due > 0 else "part" if paid > 0 else "unpaid")
    if due == 0 and total > 0 and current != "void":
        status = "paid"           # fully covered by a discount or scholarship
    c.execute("UPDATE invoices SET total_kobo = ?, discount_kobo = ?, paid_kobo = ?, status = ?, updated_at = ? WHERE id = ?",
              (total, discount, paid, status, iso(), invoice_id))


def _registered_units(c: Conn, term_id: str, student_id: str) -> int:
    return int(c.scalar("SELECT COALESCE(SUM(ac.units), 0) FROM course_registrations r JOIN academic_courses ac ON ac.id = r.course_id "
                        "WHERE r.term_id = ? AND r.student_id = ? AND r.status = 'approved'", (term_id, student_id)) or 0)


def _charges_for(c: Conn, term_id: str, klass: dict | None, student_id: str) -> list[tuple[dict, int, str]]:
    """Every compulsory fee this student owes this term, with its amount and invoice label.

    Fees can apply to everyone, a class, a section, a department or a level; and be
    charged once, per approved credit unit, or only to students registered for one course."""
    out = []
    units = None
    for item in c.query("SELECT f.*, ac.code AS course_code FROM fee_items f LEFT JOIN academic_courses ac ON ac.id = f.course_id "
                        "WHERE f.term_id = ? AND f.optional = 0", (term_id,)):
        if item["class_id"] and (not klass or item["class_id"] != klass["id"]):
            continue
        if item["section"] and (not klass or item["section"] != klass["section"]):
            continue
        if item["department"] and (not klass or (klass.get("department") or "") != item["department"]):
            continue
        if item["level"] and (not klass or str(klass.get("level") or "") != item["level"]):
            continue
        if item["basis"] == "per_unit":
            units = _registered_units(c, term_id, student_id) if units is None else units
            if units:
                out.append((item, item["amount_kobo"] * units, f"{item['name']} ({units} units)"))
        elif item["basis"] == "course":
            if c.one("SELECT 1 AS ok FROM course_registrations WHERE term_id = ? AND student_id = ? AND course_id = ? "
                     "AND status = 'approved'", (term_id, student_id, item["course_id"])):
                out.append((item, item["amount_kobo"], f"{item['name']} ({item['course_code']})"))
        else:
            out.append((item, item["amount_kobo"], item["name"]))
    return out


def _refresh_lines(c: Conn, invoice_id: str) -> bool:
    """Bring an invoice's fee lines in line with the fee items and the student's registration."""
    inv = c.one("SELECT id, term_id, student_id, status FROM invoices WHERE id = ?", (invoice_id,))
    if not inv or inv["status"] == "void":
        return False
    klass = class_of(c, inv["student_id"])
    want = {item["id"]: (amount, label) for item, amount, label in _charges_for(c, inv["term_id"], klass, inv["student_id"])}
    have = {r["fee_item_id"]: r for r in c.query("SELECT id, fee_item_id, amount_kobo, label FROM invoice_lines "
                                                   "WHERE invoice_id = ? AND kind = 'fee' AND fee_item_id IS NOT NULL", (invoice_id,))}
    changed = False
    for item_id, (amount, label) in want.items():
        line = have.get(item_id)
        if not line:
            c.execute("INSERT INTO invoice_lines (id, invoice_id, kind, label, amount_kobo, fee_item_id, created_at) "
                      "VALUES (?, ?, 'fee', ?, ?, ?, ?)", (new_id(), invoice_id, label, amount, item_id, iso()))
            changed = True
        elif line["amount_kobo"] != amount or line["label"] != label:
            c.execute("UPDATE invoice_lines SET amount_kobo = ?, label = ? WHERE id = ?", (amount, label, line["id"]))
            changed = True
    for item_id, line in have.items():
        if item_id not in want:   # e.g. dropped a course, or the fee no longer applies
            c.execute("DELETE FROM invoice_lines WHERE id = ?", (line["id"],))
            changed = True
    _recompute(c, invoice_id)
    return changed


def _invoice_number(c: Conn, org_id: str) -> str:
    n = (c.scalar("SELECT COUNT(*) FROM invoices WHERE organization_id = ?", (org_id,)) or 0) + 1
    while True:
        number = f"INV-{iso()[:4]}-{n:06d}"
        if not c.one("SELECT id FROM invoices WHERE organization_id = ? AND number = ?", (org_id, number)):
            return number
        n += 1


def generate_invoices(db: Database, ctx: Ctx, term_id: str | None = None, class_id: str | None = None) -> dict:
    """Create (or top up) every student's invoice for the term from the fee items."""
    org_id = org_of(ctx)
    created = updated = 0
    with db.tx() as c:
        P.need(c, ctx, "fees", P.EDIT)
        term = current_term(c, org_id, term_id)
        if not c.scalar("SELECT COUNT(*) FROM fee_items WHERE organization_id = ?", (org_id,)):
            raise bad_request("Add the fees first (Fee items tab), then create invoices.")
        students = c.query("SELECT u.id FROM users u JOIN class_students cs ON cs.student_id = u.id "
                           "JOIN school_classes k ON k.id = cs.class_id WHERE u.organization_id = ? AND u.role = 'student' "
                           "AND u.status = 'Active'" + (" AND k.id = ?" if class_id else ""),
                           (org_id, class_id) if class_id else (org_id,))
        for s in students:
            inv = c.one("SELECT id, status FROM invoices WHERE term_id = ? AND student_id = ?", (term["id"], s["id"]))
            if inv and inv["status"] == "void":
                continue
            if not inv:
                inv_id = new_id()
                c.execute("INSERT INTO invoices (id, organization_id, term_id, student_id, number, created_at, updated_at) "
                          "VALUES (?, ?, ?, ?, ?, ?, ?)", (inv_id, org_id, term["id"], s["id"], _invoice_number(c, org_id), iso(), iso()))
                created += 1
            else:
                inv_id = inv["id"]
            if _refresh_lines(c, inv_id) and inv:
                updated += 1
        audit(c, org_id, ctx.user_id, "invoices_generated", f"{term['session']} {term['name']}: {created} new, {updated} updated")
    return {"created": created, "updated": updated}


def _invoice_out(c: Conn, inv: dict, lines: bool = True) -> dict:
    due = max(0, inv["total_kobo"] - inv["discount_kobo"])
    out = {
        "id": inv["id"], "number": inv["number"], "student_id": inv["student_id"],
        "student": inv.get("student_name", ""), "class_name": inv.get("class_name") or "",
        "term_id": inv["term_id"], "total": naira(inv["total_kobo"]), "discount": naira(inv["discount_kobo"]),
        "due": naira(due), "paid": naira(inv["paid_kobo"]), "balance": naira(max(0, due - inv["paid_kobo"])),
        "status": inv["status"], "created_at": inv["created_at"],
    }
    if lines:
        out["lines"] = [{"id": r["id"], "kind": r["kind"], "label": r["label"], "amount": naira(r["amount_kobo"]),
                         "status": r["status"], "fee_item_id": r["fee_item_id"]}
                        for r in c.query("SELECT * FROM invoice_lines WHERE invoice_id = ? ORDER BY kind, created_at", (inv["id"],))]
        out["payments"] = [_payment_out(p) for p in c.query(
            "SELECT * FROM payments WHERE invoice_id = ? ORDER BY created_at DESC", (inv["id"],))]
    return out


def _payment_out(p: dict) -> dict:
    return {"id": p["id"], "amount": naira(p["amount_kobo"]), "method": p["method"], "reference": p["reference"],
            "status": p["status"], "receipt_no": p["receipt_no"] or "", "payer": p["payer"], "note": p["note"],
            "created_at": p["created_at"], "paid_at": p["paid_at"], "student": p.get("student_name", ""),
            "invoice_id": p["invoice_id"]}


INVOICE_SELECT = ("SELECT i.*, u.name AS student_name, k.name AS class_name FROM invoices i "
                  "JOIN users u ON u.id = i.student_id LEFT JOIN class_students cs ON cs.student_id = i.student_id "
                  "LEFT JOIN school_classes k ON k.id = cs.class_id ")


def list_invoices(db: Database, ctx: Ctx, term_id: str | None = None, class_id: str | None = None,
                  status: str | None = None) -> dict:
    org_id = org_of(ctx)
    with db.reader() as c:
        P.need(c, ctx, "fees")
        term = current_term(c, org_id, term_id)
        allowed = P.students_in_scope(c, ctx, "fees")
        sql, params = INVOICE_SELECT + "WHERE i.organization_id = ? AND i.term_id = ?", [org_id, term["id"]]
        if class_id:
            sql += " AND k.id = ?"
            params.append(class_id)
        if status:
            sql += " AND i.status = ?"
            params.append(status)
        rows = c.query(sql + " ORDER BY k.name, u.name", tuple(params))
        invoices = [_invoice_out(c, r, lines=False) for r in rows if allowed is None or r["student_id"] in allowed]
        pending = c.query("SELECT l.id, l.label, l.amount_kobo, l.invoice_id, u.name AS student, r.name AS requested_by "
                          "FROM invoice_lines l JOIN invoices i ON i.id = l.invoice_id JOIN users u ON u.id = i.student_id "
                          "LEFT JOIN users r ON r.id = l.requested_by WHERE i.organization_id = ? AND l.status = 'pending'",
                          (org_id,))
    due = sum(i["due"] for i in invoices if i["status"] != "void")
    paid = sum(i["paid"] for i in invoices if i["status"] != "void")
    return {"term_id": term["id"], "invoices": invoices,
            "summary": {"expected": round(due, 2), "collected": round(paid, 2), "outstanding": round(max(0, due - paid), 2),
                        "count": len(invoices), "paid_in_full": sum(1 for i in invoices if i["status"] == "paid")},
            "pending_discounts": [{"id": p["id"], "label": p["label"], "amount": naira(p["amount_kobo"]),
                                   "invoice_id": p["invoice_id"], "student": p["student"],
                                   "requested_by": p["requested_by"] or ""} for p in pending]}


def get_invoice(db: Database, ctx: Ctx, invoice_id: str) -> dict:
    with db.reader() as c:
        inv = c.one(INVOICE_SELECT + "WHERE i.id = ? AND i.organization_id = ?", (invoice_id, ctx.org_id))
        if not inv:
            raise not_found("That invoice was not found.")
        if ctx.role == "parent":
            check_child(c, ctx, inv["student_id"])
        else:
            P.check_student(c, ctx, "fees", inv["student_id"])
        return _invoice_out(c, inv)


def add_line(db: Database, ctx: Ctx, invoice_id: str, data: dict) -> dict:
    """Add an optional fee (bus, lunch) or request a discount. Discounts wait for approval
    unless the person adding them can approve fees."""
    org_id = org_of(ctx)
    kind = data.get("kind", "fee")
    if kind not in ("fee", "discount"):
        raise bad_request("A line is a fee or a discount.")
    with db.tx() as c:
        P.need(c, ctx, "fees", P.EDIT)
        inv = c.one("SELECT * FROM invoices WHERE id = ? AND organization_id = ?", (invoice_id, org_id))
        if not inv:
            raise not_found("That invoice was not found.")
        P.check_student(c, ctx, "fees", inv["student_id"], P.EDIT)
        if inv["status"] == "void":
            raise conflict("This invoice is void.")
        item = None
        if data.get("fee_item_id"):
            item = c.one("SELECT * FROM fee_items WHERE id = ? AND term_id = ?", (data["fee_item_id"], inv["term_id"]))
            if not item:
                raise bad_request("That fee is not part of this term.")
        label = text(data.get("label") or (item or {}).get("name"), 80)
        amount = kobo(data["amount"]) if data.get("amount") not in (None, "") else (item or {}).get("amount_kobo", 0)
        if not label or amount <= 0:
            raise bad_request("Give the line a label and an amount above zero.")
        status = "active"
        if kind == "discount" and not P.has(c, ctx, "fees", P.APPROVE):
            status = "pending"
        c.execute("INSERT INTO invoice_lines (id, invoice_id, kind, label, amount_kobo, fee_item_id, status, requested_by, "
                  "approved_by, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                  (new_id(), invoice_id, kind, label, amount, (item or {}).get("id"), status, ctx.user_id,
                   ctx.user_id if status == "active" and kind == "discount" else None, iso()))
        _recompute(c, invoice_id)
        audit(c, org_id, ctx.user_id, f"invoice_{kind}_added", f"{inv['number']}: {label} {naira(amount)} ({status})")
    return get_invoice(db, ctx, invoice_id)


def decide_line(db: Database, ctx: Ctx, line_id: str, approve: bool) -> dict:
    org_id = org_of(ctx)
    with db.tx() as c:
        P.need(c, ctx, "fees", P.APPROVE)
        line = c.one("SELECT l.*, i.number, i.id AS inv FROM invoice_lines l JOIN invoices i ON i.id = l.invoice_id "
                     "WHERE l.id = ? AND i.organization_id = ?", (line_id, org_id))
        if not line or line["status"] != "pending":
            raise not_found("That request was not found or was already decided.")
        if line["requested_by"] == ctx.user_id and ctx.role != "admin":
            raise forbidden("Someone else must approve a discount you requested.")
        c.execute("UPDATE invoice_lines SET status = ?, approved_by = ? WHERE id = ?",
                  ("active" if approve else "rejected", ctx.user_id, line_id))
        _recompute(c, line["inv"])
        audit(c, org_id, ctx.user_id, "discount_" + ("approved" if approve else "rejected"),
              f"{line['number']}: {line['label']} {naira(line['amount_kobo'])}")
    return get_invoice(db, ctx, line["inv"])


def remove_line(db: Database, ctx: Ctx, line_id: str) -> None:
    org_id = org_of(ctx)
    with db.tx() as c:
        P.need(c, ctx, "fees", P.APPROVE)
        line = c.one("SELECT l.*, i.number FROM invoice_lines l JOIN invoices i ON i.id = l.invoice_id "
                     "WHERE l.id = ? AND i.organization_id = ?", (line_id, org_id))
        if not line:
            raise not_found("That line was not found.")
        c.execute("DELETE FROM invoice_lines WHERE id = ?", (line_id,))
        _recompute(c, line["invoice_id"])
        audit(c, org_id, ctx.user_id, "invoice_line_removed", f"{line['number']}: {line['label']}")


# ---------------------------------------------------------------- payments

def _receipt_no(c: Conn, org_id: str) -> str:
    n = (c.scalar("SELECT COUNT(*) FROM payments WHERE organization_id = ? AND receipt_no IS NOT NULL", (org_id,)) or 0) + 1
    while True:
        number = f"R-{iso()[:4]}-{n:06d}"
        if not c.one("SELECT id FROM payments WHERE organization_id = ? AND receipt_no = ?", (org_id, number)):
            return number
        n += 1


def _succeed(c: Conn, payment: dict, paid_at: str | None = None) -> None:
    if payment["status"] == "success":
        return
    c.execute("UPDATE payments SET status = 'success', receipt_no = ?, paid_at = ? WHERE id = ?",
              (_receipt_no(c, payment["organization_id"]), paid_at or iso(), payment["id"]))
    _recompute(c, payment["invoice_id"])
    parents = [r["parent_id"] for r in c.query("SELECT parent_id FROM guardians WHERE student_id = ?", (payment["student_id"],))]
    if parents:
        notify_many(c, org_id=payment["organization_id"], user_ids=parents, title="Payment received",
                    body=f"We received \u20a6{naira(payment['amount_kobo']):,.2f}. Your receipt is on the Fees page.", kind="success")


def record_payment(db: Database, ctx: Ctx, invoice_id: str, data: dict) -> dict:
    org_id = org_of(ctx)
    method = data.get("method", "cash")
    if method not in ("cash", "pos", "transfer", "cheque"):
        raise bad_request("Method is cash, pos, transfer or cheque.")
    amount = kobo(data.get("amount"))
    if amount <= 0:
        raise bad_request("Enter the amount paid.")
    reference = text(data.get("reference"), 80) or f"{method.upper()}-{secrets.token_hex(4).upper()}"
    with db.tx() as c:
        P.need(c, ctx, "fees", P.EDIT)
        inv = c.one("SELECT * FROM invoices WHERE id = ? AND organization_id = ?", (invoice_id, org_id))
        if not inv or inv["status"] == "void":
            raise not_found("That invoice was not found.")
        P.check_student(c, ctx, "fees", inv["student_id"], P.EDIT)
        if c.one("SELECT id FROM payments WHERE organization_id = ? AND reference = ?", (org_id, reference)):
            raise conflict("A payment with that reference was already recorded.")
        pay_id = new_id()
        c.execute("INSERT INTO payments (id, organization_id, invoice_id, student_id, amount_kobo, method, reference, status, "
                  "payer, recorded_by, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?)",
                  (pay_id, org_id, invoice_id, inv["student_id"], amount, method, reference,
                   text(data.get("payer"), 80), ctx.user_id, text(data.get("note"), 200), iso()))
        _succeed(c, c.one("SELECT * FROM payments WHERE id = ?", (pay_id,)), data.get("paid_at") or None)
        audit(c, org_id, ctx.user_id, "payment_recorded", f"{inv['number']}: {method} {naira(amount)} ref {reference}")
    return get_invoice(db, ctx, invoice_id)


def reverse_payment(db: Database, ctx: Ctx, payment_id: str, reason: str) -> None:
    org_id = org_of(ctx)
    if not text(reason):
        raise bad_request("Say why the payment is being reversed.")
    with db.tx() as c:
        P.need(c, ctx, "fees", P.APPROVE)
        pay = c.one("SELECT * FROM payments WHERE id = ? AND organization_id = ?", (payment_id, org_id))
        if not pay or pay["status"] != "success":
            raise not_found("That payment was not found.")
        if pay["method"] == "paystack":
            raise bad_request("Card and transfer payments through Paystack are refunded from the Paystack dashboard.")
        c.execute("UPDATE payments SET status = 'reversed', note = ? WHERE id = ?",
                  (text(f"{pay['note']} Reversed: {reason}", 200), payment_id))
        _recompute(c, pay["invoice_id"])
        audit(c, org_id, ctx.user_id, "payment_reversed", f"{pay['reference']}: {reason}")


def list_payments(db: Database, ctx: Ctx, limit: int = 200) -> list[dict]:
    org_id = org_of(ctx)
    with db.reader() as c:
        P.need(c, ctx, "fees")
        allowed = P.students_in_scope(c, ctx, "fees")
        rows = c.query("SELECT p.*, u.name AS student_name FROM payments p JOIN users u ON u.id = p.student_id "
                       "WHERE p.organization_id = ? ORDER BY p.created_at DESC LIMIT ?", (org_id, limit))
    return [_payment_out(r) for r in rows if allowed is None or r["student_id"] in allowed]


def receipt(db: Database, ctx: Ctx, payment_id: str) -> dict:
    with db.reader() as c:
        pay = c.one("SELECT p.*, u.name AS student_name, u.matric, i.number, o.name AS school FROM payments p "
                    "JOIN users u ON u.id = p.student_id JOIN invoices i ON i.id = p.invoice_id "
                    "JOIN organizations o ON o.id = p.organization_id WHERE p.id = ? AND p.organization_id = ?",
                    (payment_id, ctx.org_id))
        if not pay or pay["status"] != "success":
            raise not_found("That receipt was not found.")
        _may_pay(c, ctx, pay["student_id"], viewing=True)
        inv = c.one("SELECT * FROM invoices WHERE id = ?", (pay["invoice_id"],))
        klass = class_of(c, pay["student_id"])
        term = c.one("SELECT session, name FROM terms WHERE id = ?", (inv["term_id"],)) or {}
        lines = c.query("SELECT kind, label, amount_kobo FROM invoice_lines WHERE invoice_id = ? AND status = 'active' "
                        "ORDER BY kind DESC, created_at", (inv["id"],))
    due = max(0, inv["total_kobo"] - inv["discount_kobo"])
    fees = [l["label"] for l in lines if l["kind"] == "fee"]
    # What the money was for: the term and the fees on the invoice it paid.
    purpose = (f"{term.get('session', '')} {term.get('name', '')} fees".strip() + (": " + ", ".join(fees) if fees else ""))[:300]
    return {**_payment_out(pay), "school": pay["school"], "matric": pay["matric"] or "", "invoice": pay["number"],
            "class_name": (klass or {}).get("name", ""), "balance_after": naira(max(0, due - inv["paid_kobo"])),
            "purpose": purpose,
            "items": [{"label": l["label"], "amount": naira(-l["amount_kobo"] if l["kind"] == "discount" else l["amount_kobo"])}
                      for l in lines]}


# ---------------------------------------------------------------- Paystack

def online_ready(db: Database, org_id: str) -> bool:
    return bool(get_settings().paystack_secret_key)


def _paystack(method: str, path: str, body: dict | None = None) -> dict:
    key = get_settings().paystack_secret_key
    if not key:
        raise AppError(503, "Online payment is not set up for this school yet. Pay at the bursary instead.")
    try:
        response = httpx.request(method, PAYSTACK + path, json=body,
                                 headers={"Authorization": f"Bearer {key}"}, timeout=15.0)
        data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("paystack %s %s failed: %s", method, path, exc)
        raise AppError(502, "The payment service did not answer. Try again in a minute.") from exc
    if response.status_code >= 400 or not data.get("status"):
        logger.warning("paystack refused %s: %s", path, data.get("message"))
        raise PaystackRefused(data.get("message") or "The payment service refused the request.")
    return data.get("data") or {}


class PaystackRefused(AppError):
    """Paystack answered and said no (as opposed to not answering at all)."""

    def __init__(self, message: str):
        super().__init__(502, message)


def _may_pay(c: Conn, ctx: Ctx, student_id: str, viewing: bool = False) -> None:
    """The student themself, their linked parent, or bursary staff."""
    if ctx.role == "student":
        if student_id != ctx.user_id:
            raise not_found("That invoice was not found.")
    elif ctx.role == "parent":
        check_child(c, ctx, student_id)
    else:
        P.check_student(c, ctx, "fees", student_id, P.VIEW if viewing else P.EDIT)


def my_fees(db: Database, ctx: Ctx) -> dict:
    """A student's own invoices (newest term first), with payments and receipts."""
    if ctx.role != "student":
        raise forbidden("This is the student's view of their fees.")
    with db.reader() as c:
        rows = c.query("SELECT i.*, '' AS student_name, '' AS class_name, t.session, t.name AS term_name, t.is_current "
                       "FROM invoices i JOIN terms t ON t.id = i.term_id WHERE i.student_id = ? AND i.organization_id = ? "
                       "AND i.status <> 'void' ORDER BY t.is_current DESC, t.starts_on DESC, i.created_at DESC",
                       (ctx.user_id, ctx.org_id))
        invoices = []
        for r in rows:
            out = _invoice_out(c, r)
            out.update(term=f"{r['session']} {r['term_name']}", current=bool(r["is_current"]))
            out["payments"] = [_payment_out(p) for p in c.query(
                "SELECT * FROM payments WHERE invoice_id = ? AND status IN ('success', 'pending', 'reversed') ORDER BY created_at DESC",
                (r["id"],))]
            invoices.append(out)
    return {"invoices": invoices, "online": online_ready(db, ctx.org_id)}


def start_online_payment(db: Database, ctx: Ctx, invoice_id: str, amount=None) -> dict:
    with db.tx() as c:
        inv = c.one("SELECT i.*, o.settings_json FROM invoices i JOIN organizations o ON o.id = i.organization_id "
                    "WHERE i.id = ? AND i.organization_id = ?", (invoice_id, ctx.org_id))
        if not inv or inv["status"] == "void":
            raise not_found("That invoice was not found.")
        _may_pay(c, ctx, inv["student_id"])
        balance = max(0, inv["total_kobo"] - inv["discount_kobo"] - inv["paid_kobo"])
        value = kobo(amount) if amount not in (None, "") else balance
        if value <= 0 or value > balance:
            raise bad_request("Choose an amount up to the balance.")
        reference = f"BSC-{secrets.token_hex(8).upper()}"
        pay_id = new_id()
        c.execute("INSERT INTO payments (id, organization_id, invoice_id, student_id, amount_kobo, method, reference, status, "
                  "payer, recorded_by, created_at) VALUES (?, ?, ?, ?, ?, 'paystack', ?, 'pending', ?, ?, ?)",
                  (pay_id, ctx.org_id, invoice_id, inv["student_id"], value, reference, ctx.email, ctx.user_id, iso()))
        settings = loads(inv["settings_json"], {})
    body = {"email": ctx.email, "amount": value, "reference": reference, "currency": "NGN",
            "callback_url": get_settings().public_url.rstrip("/") + f"/app/?paid={reference}",
            "metadata": {"invoice_id": invoice_id, "school": ctx.org_id}}
    if settings.get("paystack_subaccount"):
        body["subaccount"] = settings["paystack_subaccount"]
    data = _paystack("POST", "/transaction/initialize", body)
    with db.tx() as c:
        audit(c, ctx.org_id, ctx.user_id, "online_payment_started", f"{reference} {naira(value)}")
    return {"reference": reference, "authorization_url": data.get("authorization_url", "")}


def _settle(db: Database, reference: str, data: dict) -> dict | None:
    with db.tx() as c:
        pay = c.one("SELECT * FROM payments WHERE reference = ? AND method = 'paystack'", (reference,))
        if not pay:
            return None
        ok = data.get("status") == "success" and int(data.get("amount") or 0) == pay["amount_kobo"] \
            and (data.get("currency") or "NGN") == "NGN"
        if ok:
            _succeed(c, pay, data.get("paid_at") or iso())
            audit(c, pay["organization_id"], None, "online_payment_confirmed", reference)
        elif data.get("status") in ("failed", "abandoned", "reversed") and pay["status"] == "pending":
            c.execute("UPDATE payments SET status = 'failed' WHERE id = ?", (pay["id"],))
        return c.one("SELECT * FROM payments WHERE id = ?", (pay["id"],))


def verify_online_payment(db: Database, ctx: Ctx, reference: str) -> dict:
    with db.reader() as c:
        pay = c.one("SELECT * FROM payments WHERE reference = ? AND organization_id = ?", (text(reference, 40), ctx.org_id))
        if not pay:
            raise not_found("That payment was not found.")
        _may_pay(c, ctx, pay["student_id"], viewing=True)
    if pay["status"] == "pending":
        pay = _settle(db, pay["reference"], _paystack("GET", f"/transaction/verify/{pay['reference']}")) or pay
    return _payment_out(pay)


def paystack_webhook(db: Database, raw: bytes, signature: str) -> None:
    key = get_settings().paystack_secret_key
    if not key:
        raise forbidden("Online payment is not set up.")
    expected = hmac.new(key.encode(), raw, hashlib.sha512).hexdigest()
    if not hmac.compare_digest(expected, signature or ""):
        raise forbidden("Bad signature.")
    try:
        event = json.loads(raw)
    except ValueError as exc:
        raise bad_request("Bad body.") from exc
    if event.get("event") == "charge.success":
        data = event.get("data") or {}
        _settle(db, str(data.get("reference", ""))[:40], data)
    elif event.get("event") in ("transfer.success", "transfer.failed", "transfer.reversed"):
        data = event.get("data") or {}
        _transfer_result(db, str(data.get("reference", ""))[:60], event["event"].split(".")[1],
                         str(data.get("reason") or data.get("message") or "")[:200])


# ---------------------------------------------------------------- debtors, reminders, bank matching

def debtors(db: Database, ctx: Ctx, term_id: str | None = None) -> list[dict]:
    data = list_invoices(db, ctx, term_id)
    now = datetime.now(timezone.utc)
    out = []
    with db.reader() as c:
        for inv in data["invoices"]:
            if inv["balance"] <= 0 or inv["status"] == "void":
                continue
            created = datetime.fromisoformat(inv["created_at"].replace("Z", "+00:00"))
            days = (now - created).days
            parents = c.query("SELECT u.name, u.email, g.phone FROM guardians g JOIN users u ON u.id = g.parent_id "
                              "WHERE g.student_id = ?", (inv["student_id"],))
            out.append({**inv, "days": days, "age": "90+" if days >= 90 else "60-89" if days >= 60 else "30-59" if days >= 30 else "0-29",
                        "parents": [{"name": p["name"], "email": p["email"], "phone": p["phone"]} for p in parents]})
    return sorted(out, key=lambda d: (-d["balance"], d["student"]))


def reminder_text(school: str, student: str, balance: float, days: int, term: str) -> str:
    if days >= 60:
        tone = "This balance is now well overdue. Please pay or contact the bursary this week to agree a plan."
    elif days >= 30:
        tone = "Please pay at your earliest convenience, or speak to the bursary if you need a payment plan."
    else:
        tone = "You can pay online from your Basics parent account or at the bursary."
    return (f"Dear parent, {student}'s {term} fees at {school} have an outstanding balance of "
            f"₦{balance:,.2f}. {tone} Thank you.")


def send_reminders(db: Database, ctx: Ctx, invoice_ids: list[str], message: str = "") -> dict:
    org_id = org_of(ctx)
    sent = skipped = 0
    with db.tx() as c:
        P.need(c, ctx, "fees", P.EDIT)
        term = current_term(c, org_id)
        school = c.scalar("SELECT name FROM organizations WHERE id = ?", (org_id,))
        for inv_id in invoice_ids[:500]:
            inv = c.one("SELECT i.*, u.name FROM invoices i JOIN users u ON u.id = i.student_id WHERE i.id = ? AND i.organization_id = ?",
                        (inv_id, org_id))
            if not inv:
                continue
            balance = max(0, inv["total_kobo"] - inv["discount_kobo"] - inv["paid_kobo"])
            parents = [r["parent_id"] for r in c.query("SELECT parent_id FROM guardians WHERE student_id = ?", (inv["student_id"],))]
            if balance <= 0 or not parents:
                skipped += 1
                continue
            days = (datetime.now(timezone.utc) - datetime.fromisoformat(inv["created_at"].replace("Z", "+00:00"))).days
            body = text(message, 600) or reminder_text(school, inv["name"], naira(balance), days, f"{term['session']} {term['name']}")
            notify_many(c, org_id=org_id, user_ids=parents, title="Fees reminder", body=body, kind="warning")
            sent += 1
        audit(c, org_id, ctx.user_id, "fee_reminders_sent", f"{sent} sent, {skipped} skipped")
    return {"sent": sent, "skipped": skipped}


def match_transfers(db: Database, ctx: Ctx, statement: str) -> list[dict]:
    """Suggest which student each bank transfer belongs to, from the narration
    (names, admission numbers) and the amount. The bursar confirms each one."""
    org_id = org_of(ctx)
    lines = []
    for row in csv.reader(io.StringIO(statement or "")):
        cells = [x.strip() for x in row if x.strip()]
        if len(cells) < 2:
            continue
        amount = None
        for cell in cells:
            try:
                amount = kobo(cell)
                break
            except AppError:
                continue
        if not amount:
            continue
        narration = " ".join(x for x in cells if x != cell)
        lines.append((amount, narration))
    if not lines:
        raise bad_request("Paste the statement as lines of: date, amount, narration.")
    with db.reader() as c:
        P.need(c, ctx, "fees", P.EDIT)
        term = current_term(c, org_id)
        rows = c.query("SELECT i.id, i.number, i.total_kobo, i.discount_kobo, i.paid_kobo, u.name, u.matric, u.id AS sid "
                       "FROM invoices i JOIN users u ON u.id = i.student_id WHERE i.organization_id = ? AND i.term_id = ? "
                       "AND i.status IN ('unpaid', 'part')", (org_id, term["id"]))
        guardians: dict[str, list[str]] = {}
        for g in c.query("SELECT g.student_id, u.name FROM guardians g JOIN users u ON u.id = g.parent_id WHERE g.organization_id = ?", (org_id,)):
            guardians.setdefault(g["student_id"], []).append(g["name"])
    words = lambda s: {w for w in re.findall(r"[a-z0-9/]+", (s or "").lower()) if len(w) > 2}
    out = []
    for amount, narration in lines[:300]:
        said = words(narration)
        best = []
        for r in rows:
            balance = max(0, r["total_kobo"] - r["discount_kobo"] - r["paid_kobo"])
            score = 0
            if r["matric"] and r["matric"].lower() in narration.lower():
                score += 6
            score += 2 * len(said & words(r["name"]))
            score += len(said & words(" ".join(guardians.get(r["sid"], []))))
            if amount == balance:
                score += 2
            if score >= 2:
                best.append((score, r, balance))
        best.sort(key=lambda x: -x[0])
        out.append({"amount": naira(amount), "narration": narration[:160], "matches": [
            {"invoice_id": r["id"], "number": r["number"], "student": r["name"], "balance": naira(bal),
             "confidence": "high" if s >= 6 else "medium" if s >= 4 else "low"} for s, r, bal in best[:3]]})
    return out


# ---------------------------------------------------------------- expenses

def list_expenses(db: Database, ctx: Ctx) -> dict:
    org_id = org_of(ctx)
    with db.reader() as c:
        all_rows = P.has(c, ctx, "finance")
        sql = ("SELECT e.*, r.name AS requester, d.name AS decider FROM expenses e JOIN users r ON r.id = e.requested_by "
               "LEFT JOIN users d ON d.id = e.decided_by WHERE e.organization_id = ?")
        params = [org_id]
        if not all_rows:
            sql += " AND e.requested_by = ?"
            params.append(ctx.user_id)
        rows = c.query(sql + " ORDER BY e.created_at DESC LIMIT 500", tuple(params))
        can_approve = P.has(c, ctx, "finance", P.APPROVE)
    items = [{"id": r["id"], "title": r["title"], "category": r["category"], "department": r["department"],
              "amount": naira(r["amount_kobo"]), "status": r["status"], "note": r["note"], "requester": r["requester"],
              "requested_by": r["requested_by"], "decider": r["decider"] or "", "created_at": r["created_at"],
              "decided_at": r["decided_at"]} for r in rows]
    by_cat: dict[str, float] = {}
    for e in items:
        if e["status"] in ("approved", "paid"):
            by_cat[e["category"]] = round(by_cat.get(e["category"], 0) + e["amount"], 2)
    return {"expenses": items, "can_approve": can_approve, "all": all_rows, "by_category": by_cat}


def request_expense(db: Database, ctx: Ctx, data: dict) -> dict:
    org_id = org_of(ctx)
    title = text(data.get("title"), 120)
    amount = kobo(data.get("amount"))
    if not title or amount <= 0:
        raise bad_request("Say what it is for and how much.")
    with db.tx() as c:
        exp_id = new_id()
        c.execute("INSERT INTO expenses (id, organization_id, title, category, department, amount_kobo, note, requested_by, created_at) "
                  "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                  (exp_id, org_id, title, text(data.get("category") or "General", 40), text(data.get("department"), 60),
                   amount, text(data.get("note"), 400), ctx.user_id, iso()))
        audit(c, org_id, ctx.user_id, "expense_requested", f"{title} {naira(amount)}")
    return {"id": exp_id}


def decide_expense(db: Database, ctx: Ctx, expense_id: str, action: str, note: str = "") -> dict:
    org_id = org_of(ctx)
    with db.tx() as c:
        row = c.one("SELECT * FROM expenses WHERE id = ? AND organization_id = ?", (expense_id, org_id))
        if not row:
            raise not_found("That expense was not found.")
        if action in ("approved", "rejected"):
            P.need(c, ctx, "finance", P.APPROVE)
            if row["status"] != "pending":
                raise conflict("This request was already decided.")
            if row["requested_by"] == ctx.user_id and ctx.role != "admin":
                raise forbidden("Someone else must approve a request you made.")
        elif action == "paid":
            P.need(c, ctx, "finance", P.EDIT)
            if row["status"] != "approved":
                raise conflict("Only approved expenses can be marked paid.")
        else:
            raise bad_request("Action is approved, rejected or paid.")
        c.execute("UPDATE expenses SET status = ?, decided_by = ?, decided_at = ?, note = ? WHERE id = ?",
                  (action, ctx.user_id, iso(), text(f"{row['note']} {note}".strip(), 400), expense_id))
        notify(c, org_id=org_id, user_id=row["requested_by"], title=f"Expense {action}",
               body=f"{row['title']} \u20a6{naira(row['amount_kobo']):,.2f}", kind="warning" if action == "rejected" else "success")
        audit(c, org_id, ctx.user_id, f"expense_{action}", f"{row['title']} {naira(row['amount_kobo'])}")
    return {"id": expense_id, "status": action}


# ---------------------------------------------------------------- payroll

def payslip_for(profile: dict) -> dict:
    basic = profile["basic_salary_kobo"]
    lines, gross, deductions = [{"label": "Basic salary", "amount": naira(basic), "kind": "earning"}], basic, 0
    for a in loads(profile["allowances_json"], []):
        value = int(round(basic * a["percent"] / 100)) if "percent" in a else kobo(a.get("amount", 0))
        gross += value
        lines.append({"label": a["label"], "amount": naira(value), "kind": "earning"})
    for d in loads(profile["deductions_json"], []):
        value = int(round(basic * d["percent"] / 100)) if "percent" in d else kobo(d.get("amount", 0))
        deductions += value
        lines.append({"label": d["label"], "amount": naira(value), "kind": "deduction"})
    return {"gross": gross, "deductions": deductions, "net": max(0, gross - deductions), "lines": lines}


def _run_out(c: Conn, run: dict, slips: bool = True) -> dict:
    out = {"id": run["id"], "month": run["month"], "status": run["status"], "total_net": naira(run["total_net_kobo"]),
           "created_at": run["created_at"],
           "created_by": c.scalar("SELECT name FROM users WHERE id = ?", (run["created_by"],)) or "",
           "approved_by": c.scalar("SELECT name FROM users WHERE id = ?", (run["approved_by"],)) or "" if run["approved_by"] else "",
           "created_by_id": run["created_by"]}
    if slips:
        out["payslips"] = [{"id": s["id"], "user_id": s["user_id"], "name": s["name"], "bank_name": s["bank_name"] or "",
                            "bank_account": s["bank_account"] or "", "gross": naira(s["gross_kobo"]),
                            "deductions": naira(s["deductions_kobo"]), "net": naira(s["net_kobo"]),
                            "lines": loads(s["lines_json"], []),
                            "account_name": s["account_name"] or "", "pay_status": s["pay_status"] or "",
                            "pay_error": s["pay_error"] or "", "paid_at": s["paid_at"]}
                           for s in c.query("SELECT p.*, u.name, sp.bank_name, sp.bank_account FROM payslips p JOIN users u ON u.id = p.user_id "
                                            "LEFT JOIN staff_profiles sp ON sp.user_id = p.user_id WHERE p.run_id = ? ORDER BY u.name",
                                            (run["id"],))]
    return out


def list_payroll(db: Database, ctx: Ctx) -> list[dict]:
    org_id = org_of(ctx)
    with db.reader() as c:
        P.need(c, ctx, "payroll")
        return [_run_out(c, r, slips=False) for r in c.query(
            "SELECT * FROM payroll_runs WHERE organization_id = ? ORDER BY month DESC", (org_id,))]


def get_payroll(db: Database, ctx: Ctx, run_id: str) -> dict:
    with db.reader() as c:
        P.need(c, ctx, "payroll")
        run = c.one("SELECT * FROM payroll_runs WHERE id = ? AND organization_id = ?", (run_id, ctx.org_id))
        if not run:
            raise not_found("That payroll run was not found.")
        out = _run_out(c, run)
    out["online"] = online_ready(db, ctx.org_id)
    return out


def prepare_payroll(db: Database, ctx: Ctx, month: str) -> dict:
    org_id = org_of(ctx)
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month or ""):
        raise bad_request("Month is YYYY-MM.")
    with db.tx() as c:
        P.need(c, ctx, "payroll", P.EDIT)
        run = c.one("SELECT * FROM payroll_runs WHERE organization_id = ? AND month = ?", (org_id, month))
        if run and run["status"] != "draft":
            raise conflict("That month's payroll is already approved.")
        if not run:
            run_id = new_id()
            c.execute("INSERT INTO payroll_runs (id, organization_id, month, created_by, created_at) VALUES (?, ?, ?, ?, ?)",
                      (run_id, org_id, month, ctx.user_id, iso()))
        else:
            run_id = run["id"]
            c.execute("DELETE FROM payslips WHERE run_id = ?", (run_id,))
        total = 0
        for profile in c.query("SELECT sp.* FROM staff_profiles sp JOIN users u ON u.id = sp.user_id "
                               "WHERE sp.organization_id = ? AND u.status = 'Active' AND sp.basic_salary_kobo > 0", (org_id,)):
            slip = payslip_for(profile)
            total += slip["net"]
            c.execute("INSERT INTO payslips (id, run_id, user_id, gross_kobo, deductions_kobo, net_kobo, lines_json) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?)",
                      (new_id(), run_id, profile["user_id"], slip["gross"], slip["deductions"], slip["net"], dumps(slip["lines"])))
        c.execute("UPDATE payroll_runs SET total_net_kobo = ?, created_by = ? WHERE id = ?", (total, ctx.user_id, run_id))
        audit(c, org_id, ctx.user_id, "payroll_prepared", f"{month}: {naira(total)}")
    return get_payroll(db, ctx, run_id)


def advance_payroll(db: Database, ctx: Ctx, run_id: str, action: str) -> dict:
    org_id = org_of(ctx)
    with db.tx() as c:
        run = c.one("SELECT * FROM payroll_runs WHERE id = ? AND organization_id = ?", (run_id, org_id))
        if not run:
            raise not_found("That payroll run was not found.")
        if action == "approve":
            P.need(c, ctx, "payroll", P.APPROVE)
            if run["status"] != "draft":
                raise conflict("Only a draft can be approved.")
            if run["created_by"] == ctx.user_id and ctx.role != "admin":
                raise forbidden("Someone other than the preparer must approve payroll.")
            c.execute("UPDATE payroll_runs SET status = 'approved', approved_by = ? WHERE id = ?", (ctx.user_id, run_id))
            users = [r["user_id"] for r in c.query("SELECT user_id FROM payslips WHERE run_id = ?", (run_id,))]
            notify_many(c, org_id=org_id, user_ids=users, title=f"Payslip for {run['month']}",
                        body="Your payslip is ready on your profile page.", kind="info")
        elif action == "paid":
            P.need(c, ctx, "payroll", P.EDIT)
            if run["status"] != "approved":
                raise conflict("Approve the payroll before marking it paid.")
            c.execute("UPDATE payroll_runs SET status = 'paid' WHERE id = ?", (run_id,))
        else:
            raise bad_request("Action is approve or paid.")
        audit(c, org_id, ctx.user_id, f"payroll_{action}", run["month"])
    return get_payroll(db, ctx, run_id)


def bank_schedule_csv(db: Database, ctx: Ctx, run_id: str) -> str:
    run = get_payroll(db, ctx, run_id)
    if run["status"] == "draft":
        raise conflict("Approve the payroll before exporting the bank schedule.")
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Name", "Bank", "Account number", "Net pay (NGN)", "Narration"])
    for s in run["payslips"]:
        w.writerow([s["name"], s["bank_name"], s["bank_account"], f"{s['net']:.2f}", f"Salary {run['month']}"])
    return out.getvalue()


def my_payslips(db: Database, ctx: Ctx) -> list[dict]:
    with db.reader() as c:
        rows = c.query("SELECT p.*, r.month FROM payslips p JOIN payroll_runs r ON r.id = p.run_id "
                       "WHERE p.user_id = ? AND r.status IN ('approved', 'paid') ORDER BY r.month DESC", (ctx.user_id,))
    return [{"month": r["month"], "gross": naira(r["gross_kobo"]), "deductions": naira(r["deductions_kobo"]),
             "net": naira(r["net_kobo"]), "lines": loads(r["lines_json"], [])} for r in rows]


# ---------------------------------------------------------------- payroll through Paystack Transfers
# After payroll is approved, someone who can approve payroll (and did not prepare
# it) pays every payslip from the school's Paystack balance in one batch:
#   1. "Check accounts" asks the bank for the name on each account, so a wrong
#      number is caught before money moves.
#   2. "Pay" sends one transfer per payslip. Each payslip is marked pending
#      BEFORE the request, with a reference Paystack refuses to pay twice, so a
#      double click or a retry after a timeout can never pay someone twice.
#   3. Paystack's webhook (or "Refresh") marks each payslip paid or failed; a
#      failed one can be paid again with a new reference. When every payslip
#      is paid, the payroll is marked paid.

_BANKS: dict = {"at": 0.0, "list": []}
BANK_ALIASES = {"gtb": "guaranty trust bank", "gtbank": "guaranty trust bank", "uba": "united bank for africa",
                "first bank": "first bank of nigeria", "firstbank": "first bank of nigeria", "fcmb": "first city monument bank",
                "stanbic": "stanbic ibtc bank", "opay": "opay digital services limited (opay)", "palmpay": "palmpay",
                "moniepoint": "moniepoint mfb", "kuda": "kuda bank"}


def banks(db: Database, ctx: Ctx) -> list[dict]:
    """Nigerian banks Paystack can pay into (name and code), cached for a day."""
    import time
    if not online_ready(db, ctx.org_id):
        return []
    if time.time() - _BANKS["at"] > 86400 or not _BANKS["list"]:
        data = _paystack("GET", "/bank?country=nigeria&currency=NGN&perPage=200")
        rows = data if isinstance(data, list) else []
        _BANKS["list"] = sorted(({"name": b["name"], "code": b["code"]} for b in rows if b.get("active", True) and b.get("code")),
                                key=lambda b: b["name"].lower())
        _BANKS["at"] = time.time()
    return _BANKS["list"]


def bank_code_for(name: str, bank_list: list[dict]) -> str:
    want = (name or "").strip().lower()
    if not want:
        return ""
    want = BANK_ALIASES.get(want, want)
    for b in bank_list:
        if b["name"].lower() == want:
            return b["code"]
    hits = [b for b in bank_list if want in b["name"].lower() or b["name"].lower() == want + " bank"]
    return hits[0]["code"] if len(hits) == 1 else ""


def _payable(c: Conn, run_id: str) -> list[dict]:
    return c.query("SELECT p.*, u.name, sp.bank_name, sp.bank_account FROM payslips p JOIN users u ON u.id = p.user_id "
                   "LEFT JOIN staff_profiles sp ON sp.user_id = p.user_id WHERE p.run_id = ? AND p.net_kobo > 0 ORDER BY u.name",
                   (run_id,))


def _run_for_payout(c: Conn, ctx: Ctx, run_id: str) -> dict:
    run = c.one("SELECT * FROM payroll_runs WHERE id = ? AND organization_id = ?", (run_id, ctx.org_id))
    if not run:
        raise not_found("That payroll run was not found.")
    return run


def check_payroll_accounts(db: Database, ctx: Ctx, run_id: str) -> dict:
    """Ask the bank for the name on every account in this payroll."""
    with db.reader() as c:
        P.need(c, ctx, "payroll", P.EDIT)
        run = _run_for_payout(c, ctx, run_id)
        slips = _payable(c, run["id"])
    bank_list = banks(db, ctx)
    if not bank_list:
        raise AppError(503, "Paystack is not set up, so accounts cannot be checked.")
    results = {}
    for s in slips:
        if s["pay_status"] in ("pending", "success"):
            continue
        code = bank_code_for(s["bank_name"], bank_list)
        account = re.sub(r"\D", "", s["bank_account"] or "")
        if not code:
            results[s["id"]] = ("", f"Bank \"{s['bank_name'] or 'none'}\" not recognised. Pick it from the list on the Staff page.")
        elif len(account) != 10:
            results[s["id"]] = ("", "The account number must be 10 digits.")
        else:
            try:
                data = _paystack("GET", f"/bank/resolve?account_number={account}&bank_code={code}")
                results[s["id"]] = (str(data.get("account_name") or "")[:120], "")
            except PaystackRefused as exc:
                results[s["id"]] = ("", f"The bank could not find this account ({exc.detail}).")
    with db.tx() as c:
        for slip_id, (name, error) in results.items():
            c.execute("UPDATE payslips SET account_name = ?, pay_error = ? WHERE id = ?", (name, error, slip_id))
    return get_payroll(db, ctx, run_id)


def pay_payroll_online(db: Database, ctx: Ctx, run_id: str, confirm_total) -> dict:
    """Send every unpaid payslip in an approved payroll through Paystack Transfers."""
    with db.tx() as c:
        P.need(c, ctx, "payroll", P.APPROVE)
        run = _run_for_payout(c, ctx, run_id)
        if run["status"] != "approved":
            raise conflict("Approve the payroll before paying it." if run["status"] == "draft" else "This payroll is already paid.")
        if run["created_by"] == ctx.user_id and ctx.role != "admin":
            raise forbidden("Someone other than the person who prepared this payroll must send the money.")
        due = [s for s in _payable(c, run["id"]) if s["pay_status"] not in ("pending", "success")]
        if not due:
            raise conflict("Every payslip in this payroll has already been sent.")
        total = sum(s["net_kobo"] for s in due)
        if kobo(confirm_total) != total:
            raise bad_request(f"The amount to send is \u20a6{naira(total):,.2f}. Confirm that exact amount.")
        unready = [s["name"] for s in due if not s["account_name"]]
        if unready:
            raise bad_request("Check the bank accounts first. Not confirmed yet: " + ", ".join(unready[:5]) + ".")
        batch = []
        for s in due:
            attempt_no = s["pay_attempts"] + 1
            reference = f"basics-sal-{s['id'][:20]}-{attempt_no}".lower()
            c.execute("UPDATE payslips SET pay_status = 'pending', pay_reference = ?, pay_attempts = ?, pay_error = '' WHERE id = ?",
                      (reference, attempt_no, s["id"]))
            batch.append({**s, "reference": reference})
        audit(c, ctx.org_id, ctx.user_id, "payroll_payout_started", f"{run['month']}: {len(batch)} transfers, {naira(total)}")
    bank_list = banks(db, ctx)
    sent, refused = 0, []
    transfers = []
    for s in batch:
        try:
            if not s["recipient_code"]:
                data = _paystack("POST", "/transferrecipient", {
                    "type": "nuban", "name": s["account_name"] or s["name"], "currency": "NGN",
                    "account_number": re.sub(r"\D", "", s["bank_account"] or ""),
                    "bank_code": bank_code_for(s["bank_name"], bank_list)})
                s["recipient_code"] = data.get("recipient_code", "")
                with db.tx() as c:
                    c.execute("UPDATE payslips SET recipient_code = ? WHERE id = ?", (s["recipient_code"], s["id"]))
            transfers.append({"amount": s["net_kobo"], "recipient": s["recipient_code"], "reference": s["reference"],
                              "reason": f"Salary {run['month']}"})
        except PaystackRefused as exc:
            refused.append((s, exc.detail))
    if transfers:
        try:
            data = _paystack("POST", "/transfer/bulk", {"currency": "NGN", "source": "balance", "transfers": transfers})
            for item in data if isinstance(data, list) else []:
                if item.get("status") == "otp":
                    raise PaystackRefused("Paystack is asking for an OTP. Turn off OTP for transfers in your Paystack settings, then pay again.")
            sent = len(transfers)
        except PaystackRefused as exc:
            # Paystack said no to the whole batch: nothing was sent.
            refused += [(s, exc.detail) for s in batch if s["reference"] in {t["reference"] for t in transfers}]
        # No answer at all: the payslips stay pending. Paystack will not pay a reference
        # twice, and "Refresh" asks it what happened to each one.
    if refused:
        with db.tx() as c:
            for s, reason in refused:
                c.execute("UPDATE payslips SET pay_status = 'failed', pay_error = ? WHERE id = ?", (str(reason)[:200], s["id"]))
    out = get_payroll(db, ctx, run_id)
    out["sent"] = sent
    out["refused"] = len(refused)
    return out


def _transfer_result(db: Database, reference: str, outcome: str, reason: str = "") -> None:
    if not reference.startswith("basics-sal-"):
        return
    with db.tx() as c:
        slip = c.one("SELECT p.*, r.organization_id, r.month, r.status AS run_status FROM payslips p "
                     "JOIN payroll_runs r ON r.id = p.run_id WHERE p.pay_reference = ?", (reference,))
        if not slip or slip["pay_status"] == outcome:
            return
        if outcome == "success":
            c.execute("UPDATE payslips SET pay_status = 'success', paid_at = ?, pay_error = '' WHERE id = ?", (iso(), slip["id"]))
            notify(c, org_id=slip["organization_id"], user_id=slip["user_id"], title=f"Salary paid for {slip['month']}",
                   body=f"\u20a6{naira(slip['net_kobo']):,.2f} has been sent to your bank account.", kind="success")
        else:
            c.execute("UPDATE payslips SET pay_status = 'failed', pay_error = ? WHERE id = ?",
                      ((reason or f"Transfer {outcome}.")[:200], slip["id"]))
        left = c.scalar("SELECT COUNT(*) FROM payslips WHERE run_id = ? AND net_kobo > 0 AND pay_status <> 'success'", (slip["run_id"],))
        if outcome == "success" and not left and slip["run_status"] == "approved":
            c.execute("UPDATE payroll_runs SET status = 'paid' WHERE id = ?", (slip["run_id"],))
            audit(c, slip["organization_id"], None, "payroll_paid", f"{slip['month']}: every transfer succeeded")


def refresh_payouts(db: Database, ctx: Ctx, run_id: str) -> dict:
    """Ask Paystack what happened to every transfer still pending (for when a webhook was missed)."""
    with db.reader() as c:
        P.need(c, ctx, "payroll", P.VIEW)
        run = _run_for_payout(c, ctx, run_id)
        pending = [s for s in _payable(c, run["id"]) if s["pay_status"] == "pending" and s["pay_reference"]]
    for s in pending:
        try:
            data = _paystack("GET", f"/transfer/verify/{s['pay_reference']}")
        except PaystackRefused:
            # Paystack has no such transfer: it was never sent, so it can be paid again.
            _transfer_result(db, s["pay_reference"], "failed", "The transfer did not reach Paystack. Pay again.")
            continue
        status = str(data.get("status", ""))
        if status in ("success", "failed", "reversed"):
            _transfer_result(db, s["pay_reference"], status, str(data.get("reason") or "")[:200])
    return get_payroll(db, ctx, run_id)
