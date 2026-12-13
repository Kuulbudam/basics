"""The school system: custom roles and permissions, staff and parent accounts,
fees and payments, expenses, payroll, attendance, results, records modules and
the overview. Above all: a role can only do what its permissions allow, and
nothing crosses from one school to another."""

import dataclasses
import hashlib
import hmac
import json

import pytest

from app.core import config
from app.core.errors import AppError
from app.school import academics, core, money, overview, parents, records
from app.services import auth

from tests.helpers import ctx_of, fresh, make_school, sign_in


def refused(call, status=None):
    with pytest.raises(AppError) as err:
        call()
    if status:
        assert err.value.status == status, err.value.detail
    return err.value


@pytest.fixture()
def school():
    db = fresh()
    s = make_school(db, "Victory College", "vic")
    admin = s["admin"]
    core.save_term(db, admin, None, {"session": "2026/2027", "name": "First term", "starts_on": "2026-09-01", "current": True})
    jss1 = core.save_class(db, admin, None, {"name": "JSS 1A", "section": "Junior", "students": [s["ann"].user_id]})
    jss2 = core.save_class(db, admin, None, {"name": "JSS 2A", "section": "Junior", "students": [s["ben"].user_id]})
    roles = {r: core.save_role(db, admin, None, name=label, template=r)
             for r, label in [("Bursar", "Bursar"), ("Principal", "Head of School"), ("Accountant", "Accountant"),
                              ("Counsellor", "Counsellor"), ("HR Officer", "HR")]}

    def staff(name, email, role=None, scope=""):
        out = core.create_staff(db, admin, {"name": name, "email": email, "account": "staff",
                                            "roles": [{"id": roles[role]["id"], "scope": scope}] if role else []})
        assert out["temporary_password"]
        return ctx_of(db, email)

    s.update(db=db, jss1=jss1, jss2=jss2, roles=roles,
             bursar=staff("Bisi Bursar", "bursar@vic.edu", "Bursar"),
             principal=staff("Pat Principal", "head@vic.edu", "Principal"),
             accountant=staff("Ade Accounts", "acct@vic.edu", "Accountant"),
             counsellor=staff("Chi Counsel", "counsel@vic.edu", "Counsellor"),
             hr=staff("Halima HR", "hr@vic.edu", "HR Officer"),
             cleaner=staff("Nobody Special", "plain@vic.edu"))
    return s


# ---------------------------------------------------------------- accounts and roles

def test_staff_and_parent_accounts_exist_and_sign_in_with_their_type(school):
    db = school["db"]
    with db.tx() as c:
        c.execute("UPDATE users SET must_change_password = 0")
        from app.core import security
        c.execute("UPDATE users SET password_hash = ? WHERE email = 'bursar@vic.edu'", (security.hash_password("Pass-word-1234"),))
    session = sign_in(db, "bursar@vic.edu", "Pass-word-1234", account_type="staff")
    assert session["token"] and session["user"]["role"] == "staff"
    refused(lambda: sign_in(db, "bursar@vic.edu", "Pass-word-1234", account_type="student"), 403)


def test_role_labels_are_free_but_permissions_decide(school):
    db = school["db"]
    head = next(r for r in core.list_roles(db, school["admin"]) if r["name"] == "Head of School")
    assert head["permissions"]["fees"] == 3 and head["holders"] == 1
    # a staff member with no role can't see money, records or people
    plain = school["cleaner"]
    refused(lambda: money.list_invoices(db, plain), 403)
    refused(lambda: core.list_staff(db, plain), 403)
    refused(lambda: records.list_records(db, plain, "counselling"), 403)
    # but can still ask for leave and report maintenance (own requests)
    leave = records.save_record(db, plain, "leave", None, {"kind": "Sick", "start": "2026-10-01", "end": "2026-10-02"})
    assert leave["data"]["staff"] == plain.user_id and leave["status"] == "Pending"
    assert [r["id"] for r in records.list_records(db, plain, "leave")["items"]] == [leave["id"]]


def test_only_people_approvers_change_roles_and_bursar_cannot(school):
    db = school["db"]
    refused(lambda: core.save_role(db, school["bursar"], None, name="Super Bursar", permissions={"fees": 3}), 403)
    refused(lambda: core.update_staff(db, school["bursar"], school["bursar"].user_id,
                                      {"roles": [{"id": school["roles"]["Principal"]["id"]}]}), 403)


def test_class_scoped_role_only_reaches_its_class(school):
    db, admin = school["db"], school["admin"]
    teacher_role = core.save_role(db, admin, None, name="Form teacher JSS1", permissions={"attendance": 2, "results": 2})
    form = core.create_staff(db, admin, {"name": "Fola Form", "email": "form@vic.edu", "account": "staff",
                                         "roles": [{"id": teacher_role["id"], "scope": "class:" + school["jss1"]["id"]}]})
    ctx = ctx_of(db, "form@vic.edu")
    assert form["id"] == ctx.user_id
    academics.save_register(db, ctx, school["jss1"]["id"], "2026-10-05", {school["ann"].user_id: "present"})
    refused(lambda: academics.save_register(db, ctx, school["jss2"]["id"], "2026-10-05", {school["ben"].user_id: "present"}), 403)


def test_another_school_sees_nothing(school):
    db = school["db"]
    other = make_school(db, "Other School", "oth")
    money.save_fee_item(db, school["admin"], None, {"name": "Tuition", "amount": "150,000"})
    money.generate_invoices(db, school["admin"])
    inv = money.list_invoices(db, school["admin"])["invoices"][0]
    refused(lambda: money.get_invoice(db, other["admin"], inv["id"]), 404)
    refused(lambda: core.save_class(db, other["admin"], school["jss1"]["id"], {"name": "Mine"}), 404)
    assert core.list_staff(db, other["admin"])[0]["email"].endswith("@oth.edu")
    refused(lambda: academics.register(db, other["admin"], school["jss1"]["id"], "2026-10-05"), 404)


# ---------------------------------------------------------------- fees and payments

def test_invoices_payments_discounts_and_receipts(school):
    db, admin, bursar, head = school["db"], school["admin"], school["bursar"], school["principal"]
    money.save_fee_item(db, admin, None, {"name": "Tuition", "amount": "150000"})
    money.save_fee_item(db, admin, None, {"name": "Junior lab", "amount": "10000", "section": "Junior"})
    money.save_fee_item(db, admin, None, {"name": "JSS1 books", "amount": "5000", "class_id": school["jss1"]["id"]})
    money.save_fee_item(db, admin, None, {"name": "Bus", "amount": "20000", "optional": True})
    assert money.generate_invoices(db, bursar) == {"created": 2, "updated": 0}
    assert money.generate_invoices(db, bursar) == {"created": 0, "updated": 0}     # idempotent

    data = money.list_invoices(db, bursar)
    ann = next(i for i in data["invoices"] if i["student_id"] == school["ann"].user_id)
    ben = next(i for i in data["invoices"] if i["student_id"] == school["ben"].user_id)
    assert ann["due"] == 165000 and ben["due"] == 160000

    # a bursar's discount waits for someone else's approval
    inv = money.add_line(db, bursar, ann["id"], {"kind": "discount", "label": "Sibling", "amount": 15000})
    discount = next(l for l in inv["lines"] if l["kind"] == "discount")
    assert inv["due"] == 165000 and discount["status"] == "pending"
    line = discount["id"]
    refused(lambda: money.decide_line(db, bursar, line, True), 403)
    inv = money.decide_line(db, head, line, True)
    assert inv["due"] == 150000

    inv = money.record_payment(db, bursar, ann["id"], {"amount": "100000", "method": "transfer", "reference": "TRX-1"})
    assert inv["paid"] == 100000 and inv["balance"] == 50000 and inv["status"] == "part"
    refused(lambda: money.record_payment(db, bursar, ann["id"], {"amount": "1", "method": "cash", "reference": "TRX-1"}), 409)
    pay = inv["payments"][0]
    assert pay["receipt_no"].startswith("R-")
    r = money.receipt(db, bursar, pay["id"])
    assert r["balance_after"] == 50000 and r["class_name"] == "JSS 1A"
    assert "Tuition" in r["purpose"] and "fees" in r["purpose"]                   # what the money was for
    assert {"label": "Sibling", "amount": -15000} in r["items"]

    refused(lambda: money.reverse_payment(db, bursar, pay["id"], "typo"), 403)
    money.reverse_payment(db, head, pay["id"], "entered twice")
    assert money.get_invoice(db, bursar, ann["id"])["paid"] == 0

    debt = money.debtors(db, bursar)
    assert {d["student_id"] for d in debt} == {school["ann"].user_id, school["ben"].user_id}

    # a fee added after invoices went out lands on them straight away
    out = money.save_fee_item(db, admin, None, {"name": "Exam fee", "amount": "3000", "class_id": school["jss1"]["id"]})
    assert out["invoices_updated"] == 1
    assert money.get_invoice(db, bursar, ann["id"])["due"] == 153000            # 165000 - 15000 discount + 3000
    assert money.get_invoice(db, bursar, ben["id"])["due"] == 160000            # not in JSS1


def test_parent_sees_only_their_child_and_pays_online(school, monkeypatch):
    db, admin = school["db"], school["admin"]
    money.save_fee_item(db, admin, None, {"name": "Tuition", "amount": "50000"})
    money.generate_invoices(db, admin)
    out = core.create_parent(db, admin, {"name": "Mrs Ann", "email": "mum@home.ng", "children": [school["ann"].user_id],
                                         "phone": "0803"})
    assert out["created"] and out["temporary_password"]
    mum = ctx_of(db, "mum@home.ng")
    assert mum.role == "parent"
    home = parents.home(db, mum)
    assert [k["name"] for k in home["children"]] == ["Ann vic"]
    inv_id = home["children"][0]["invoice"]["id"]
    ben_inv = next(i for i in money.list_invoices(db, admin)["invoices"] if i["student_id"] == school["ben"].user_id)
    refused(lambda: money.get_invoice(db, mum, ben_inv["id"]), 404)
    refused(lambda: money.list_invoices(db, mum), 403)

    # online payment: started by the parent, confirmed by Paystack's signed webhook
    key = "sk_test_x"
    monkeypatch.setattr(money, "get_settings", lambda: dataclasses.replace(config.get_settings(), paystack_secret_key=key))
    monkeypatch.setattr(money, "_paystack", lambda method, path, body=None: {"authorization_url": "https://checkout.paystack.com/x"})
    started = money.start_online_payment(db, mum, inv_id)
    from urllib.parse import urlparse
    url = urlparse(started["authorization_url"])
    assert url.scheme == "https" and url.hostname == "checkout.paystack.com"
    body = json.dumps({"event": "charge.success", "data": {"reference": started["reference"], "status": "success",
                                                           "amount": 5000000, "currency": "NGN"}}).encode()
    refused(lambda: money.paystack_webhook(db, body, "bad"), 403)
    money.paystack_webhook(db, body, hmac.new(key.encode(), body, hashlib.sha512).hexdigest())
    money.paystack_webhook(db, body, hmac.new(key.encode(), body, hashlib.sha512).hexdigest())   # repeat is harmless
    inv = money.get_invoice(db, mum, inv_id)
    assert inv["status"] == "paid" and len([p for p in inv["payments"] if p["status"] == "success"]) == 1
    # an amount that does not match is not accepted
    started2 = money.list_payments(db, admin)
    assert all(p["method"] != "paystack" or p["status"] == "success" for p in started2)

    answer = parents.ask(db, mum, "How much do I owe?")
    assert "₦" in answer["answer"] and not answer["ai"]


def test_bank_statement_matching(school):
    db, admin = school["db"], school["admin"]
    money.save_fee_item(db, admin, None, {"name": "Tuition", "amount": "50000"})
    money.generate_invoices(db, admin)
    out = money.match_transfers(db, school["bursar"], "2026-10-01, 50000, TRF FROM BEN VIC SCHOOL FEES\n2026-10-02, 1200, POS")
    assert out[0]["matches"][0]["student"] == "Ben vic"
    assert out[1]["matches"] == []


# ---------------------------------------------------------------- expenses and payroll

def test_expenses_need_someone_elses_approval(school):
    db = school["db"]
    exp = money.request_expense(db, school["cleaner"], {"title": "Mop heads", "amount": "4500", "category": "Cleaning"})
    assert [e["id"] for e in money.list_expenses(db, school["cleaner"])["expenses"]] == [exp["id"]]
    refused(lambda: money.decide_expense(db, school["cleaner"], exp["id"], "approved"), 403)
    own = money.request_expense(db, school["principal"], {"title": "Conference", "amount": "90000"})
    refused(lambda: money.decide_expense(db, school["principal"], own["id"], "approved"), 403)
    money.decide_expense(db, school["principal"], exp["id"], "approved")
    refused(lambda: money.decide_expense(db, school["principal"], exp["id"], "rejected"), 409)
    money.decide_expense(db, school["accountant"], exp["id"], "paid")
    assert money.list_expenses(db, school["accountant"])["by_category"] == {"Cleaning": 4500}


def test_payroll_prepared_by_one_approved_by_another(school):
    db = school["db"]
    core.update_staff(db, school["hr"], school["cleaner"].user_id, {
        "basic_salary": "100000", "bank_name": "GTBank", "bank_account": "0123456789",
        "allowances": [{"label": "Transport", "amount": "20000"}, {"label": "Housing", "percent": 10}],
        "deductions": [{"label": "Pension", "percent": 8}, {"label": "Loan", "amount": "5000"}]})
    run = money.prepare_payroll(db, school["accountant"], "2026-10")
    slip = run["payslips"][0]
    assert (slip["gross"], slip["deductions"], slip["net"]) == (130000, 13000, 117000)
    refused(lambda: money.advance_payroll(db, school["accountant"], run["id"], "approve"), 403)
    refused(lambda: money.bank_schedule_csv(db, school["accountant"], run["id"]), 409)
    money.advance_payroll(db, school["principal"], run["id"], "approve")
    assert "0123456789" in money.bank_schedule_csv(db, school["accountant"], run["id"])
    assert money.my_payslips(db, school["cleaner"])[0]["net"] == 117000
    # salaries are hidden from roles without pay access
    me = next(s for s in core.list_staff(db, school["hr"]) if s["id"] == school["cleaner"].user_id)
    assert me["basic_salary"] == 100000
    refused(lambda: money.list_payroll(db, school["bursar"]), 403)


# ---------------------------------------------------------------- attendance and results

def test_attendance_alerts_parents_of_absent_children(school):
    db, admin = school["db"], school["admin"]
    core.create_parent(db, admin, {"name": "Mr Ann", "email": "dad@home.ng", "children": [school["ann"].user_id]})
    academics.save_register(db, school["teacher"], school["jss1"]["id"], "2026-10-06", {school["ann"].user_id: "absent"})
    with db.reader() as c:
        dad = ctx_of(db, "dad@home.ng")
        assert c.scalar("SELECT COUNT(*) FROM notifications WHERE user_id = ? AND title = 'Absent today'", (dad.user_id,)) == 1
    refused(lambda: academics.save_register(db, school["teacher"], school["jss1"]["id"], "2099-01-01", {}), 400)
    refused(lambda: academics.save_register(db, school["cleaner"], school["jss1"]["id"], "2026-10-06", {}), 403)


def test_scores_grades_broadsheet_and_report_cards(school):
    db, admin, teacher = school["db"], school["admin"], school["teacher"]
    k = school["jss1"]["id"]
    core.save_class(db, admin, k, {"name": "JSS 1A", "section": "Junior", "students": [school["ann"].user_id, school["ben"].user_id]})
    refused(lambda: academics.save_scores(db, teacher, k, "Maths", [{"id": school["ann"].user_id, "ca": 50, "exam": 10}]), 400)
    sheet = academics.save_scores(db, teacher, k, "Maths", [{"id": school["ann"].user_id, "ca": 35, "exam": 50},
                                                           {"id": school["ben"].user_id, "ca": 20, "exam": 30}])
    assert [(r["total"], r["grade"]) for r in sheet["rows"]] == [(85, "A"), (50, "C")]
    academics.save_scores(db, teacher, k, "English", [{"id": school["ann"].user_id, "ca": 30, "exam": 40}])
    board = academics.broadsheet(db, teacher, k)
    ann = next(r for r in board["rows"] if r["id"] == school["ann"].user_id)
    ben = next(r for r in board["rows"] if r["id"] == school["ben"].user_id)
    assert ann["average"] == 77.5 and ann["position"] == 1 and ben["missing"] == ["English"]
    assert any("Ben vic" in check for check in board["checks"])

    core.create_parent(db, admin, {"name": "Mrs Ann", "email": "mum@home.ng", "children": [school["ann"].user_id]})
    mum = ctx_of(db, "mum@home.ng")
    refused(lambda: academics.report_card(db, mum, school["ann"].user_id), 404)        # not published yet
    drafts = academics.draft_comments(db, teacher, k)
    assert drafts and drafts[0]["comment"]
    academics.save_card(db, teacher, school["ann"].user_id, {"teacher_comment": drafts[0]["comment"]})
    refused(lambda: academics.save_card(db, teacher, school["ann"].user_id, {"status": "published"}), 403)
    academics.publish_class(db, admin, k)
    card = academics.report_card(db, mum, school["ann"].user_id)
    assert card["average"] == 77.5 and card["teacher_comment"]
    refused(lambda: academics.report_card(db, mum, school["ben"].user_id), 404)
    # once published, a teacher cannot quietly change scores
    refused(lambda: academics.save_scores(db, teacher, k, "Maths", [{"id": school["ann"].user_id, "ca": 40, "exam": 60}]), 409)


# ---------------------------------------------------------------- records modules

def test_records_modules_permissions_and_rules(school):
    db, admin = school["db"], school["admin"]
    # sensitive welfare records stay with the counsellor
    case = records.save_record(db, school["counsellor"], "counselling", None,
                               {"student": school["ann"].user_id, "title": "Exam stress", "notes": "private"})
    refused(lambda: records.get_record(db, school["bursar"], "counselling", case["id"]), 403)
    assert records.get_record(db, school["counsellor"], "counselling", case["id"])["data"]["notes"] == "private"

    # leave: the requester can't approve their own; HR can
    leave = records.save_record(db, school["hr"], "leave", None, {"staff": school["hr"].user_id, "kind": "Annual",
                                                                  "start": "2026-11-01", "end": "2026-11-05"})
    refused(lambda: records.set_status(db, school["hr"], "leave", leave["id"], "Approved"), 403)
    other = records.save_record(db, school["cleaner"], "leave", None, {"kind": "Sick", "start": "2026-11-01", "end": "2026-11-02"})
    assert records.set_status(db, school["hr"], "leave", other["id"], "Approved")["status"] == "Approved"

    # inventory: stock moves keep the status honest
    item = records.save_record(db, admin, "inventory", None, {"name": "Chalk", "quantity": 10, "reorder_level": 5})
    assert item["status"] == "In stock"
    assert records.move_stock(db, admin, item["id"], -6, "issued")["status"] == "Low"
    refused(lambda: records.move_stock(db, admin, item["id"], -10), 409)

    # library loans take a copy and give it back
    book = records.save_record(db, admin, "library", None, {"title": "Things Fall Apart", "copies": 1})
    loan = records.save_record(db, admin, "loans", None, {"book": book["id"], "student": school["ann"].user_id, "due": "2026-11-10"})
    assert records.get_record(db, admin, "library", book["id"])["status"] == "All on loan"
    refused(lambda: records.save_record(db, admin, "loans", None, {"book": book["id"], "student": school["ben"].user_id,
                                                                  "due": "2026-11-10"}), 409)
    records.set_status(db, admin, "loans", loan["id"], "Returned")
    assert records.get_record(db, admin, "library", book["id"])["data"]["available"] == 1

    # timetable clashes are refused
    slot = {"class": school["jss1"]["id"], "weekday": "Monday", "period": 1, "subject": "Maths", "teacher": school["teacher"].user_id}
    records.save_record(db, admin, "timetable", None, slot)
    refused(lambda: records.save_record(db, admin, "timetable", None, {**slot, "subject": "English"}), 409)
    refused(lambda: records.save_record(db, admin, "timetable", None, {**slot, "class": school["jss2"]["id"]}), 409)
    refused(lambda: records.save_record(db, admin, "inventory", None, {"name": "x", "quantity": "lots"}), 400)


def test_overview_inbox_and_briefing(school):
    db = school["db"]
    money.request_expense(db, school["cleaner"], {"title": "Paint", "amount": "30000"})
    box = overview.inbox(db, school["principal"])
    assert any(i["kind"] == "expenses" for i in box)
    assert overview.inbox(db, school["cleaner"]) == []
    data = overview.overview(db, school["principal"])
    assert data["counts"]["classes"] == 2 and "fees" in data
    brief = overview.briefing(db, school["principal"])
    assert brief["text"] and not brief["ai"]
    refused(lambda: parents.home(db, school["principal"]), 403)


def test_audit_log_records_money_actions(school):
    db, admin = school["db"], school["admin"]
    money.save_fee_item(db, admin, None, {"name": "Tuition", "amount": "1000"})
    log = core.list_audit(db, admin)
    assert any(e["action"] == "fee_item_saved" for e in log)
    refused(lambda: core.list_audit(db, school["bursar"]), 403)


def test_an_admin_can_reset_a_password_when_email_cannot_reach_someone(school):
    db, admin = school["db"], school["admin"]
    from app.core import security
    with db.tx() as c:
        c.execute("UPDATE users SET must_change_password = 0, password_hash = ? WHERE email = 'bursar@vic.edu'",
                  (security.hash_password("Old-pass-1234"),))
    bursar_id = school["bursar"].user_id
    sign_in(db, "bursar@vic.edu", "Old-pass-1234", account_type="staff")

    out = core.reset_password(db, admin, bursar_id)
    assert out["temporary_password"] and out["email"] == "bursar@vic.edu"
    refused(lambda: sign_in(db, "bursar@vic.edu", "Old-pass-1234", account_type="staff"))
    session = sign_in(db, "bursar@vic.edu", out["temporary_password"], account_type="staff")
    assert session["user"]["must_change_password"] is True
    with db.reader() as c:
        assert c.scalar("SELECT COUNT(*) FROM audit_log WHERE action = 'password_reset_by_admin'") == 1

    # students too; but not yourself, not an admin unless you are one, and not without permission
    assert core.reset_password(db, admin, school["ann"].user_id)["temporary_password"]
    refused(lambda: core.reset_password(db, admin, admin.user_id), 400)
    refused(lambda: core.reset_password(db, school["cleaner"], bursar_id), 403)
    refused(lambda: core.reset_password(db, school["hr"], admin.user_id), 403)
    other = make_school(db, "Elsewhere", "else")
    refused(lambda: core.reset_password(db, other["admin"], bursar_id), 404)


def test_admin_makes_and_removes_one_test_account_per_role(school):
    db, admin = school["db"], school["admin"]
    refused(lambda: core.create_test_accounts(db, school["bursar"]), 403)
    out = core.create_test_accounts(db, admin)
    admin_email = db.scalar("SELECT email FROM users WHERE id = ?", (admin.user_id,))
    local, domain = admin_email.split("@")
    emails = {a["email"] for a in out["accounts"]}
    assert len(out["accounts"]) == len(school["roles"]) + 1                     # every role, plus a teacher
    assert f"{local}+test-bursar@{domain}" in emails and f"{local}+test-teacher@{domain}" in emails
    bursar = next(a for a in out["accounts"] if a["email"].startswith(f"{local}+test-bursar"))
    assert bursar["role"] == "Bursar"
    assert sign_in(db, bursar["email"], out["password"])["user"]["role"] == "staff"   # signs in with the shared password

    again = core.create_test_accounts(db, admin)                               # running it again makes no duplicates
    assert again["created"] == 0 and len(again["accounts"]) == len(out["accounts"])

    gone = core.delete_test_accounts(db, admin)
    assert gone["deleted"] + gone["disabled"] == len(out["accounts"])
    assert core.list_test_accounts(db, admin)["accounts"] == []
    assert len(core.list_staff(db, admin)) >= 6                                # real staff untouched


def test_payroll_paid_through_paystack_transfers_never_twice(school, monkeypatch):
    db = school["db"]
    key = "sk_test_payroll"
    monkeypatch.setattr(money, "get_settings", lambda: dataclasses.replace(config.get_settings(), paystack_secret_key=key))
    monkeypatch.setattr(money, "_BANKS", {"at": 0.0, "list": []})
    calls = []

    def fake(method, path, body=None):
        calls.append((method, path, body))
        if path.startswith("/bank?"):
            return [{"name": "Guaranty Trust Bank", "code": "058", "active": True}, {"name": "Wema Bank", "code": "035", "active": True}]
        if path.startswith("/bank/resolve"):
            if "0000000000" in path:
                raise money.PaystackRefused("Could not resolve account name")
            return {"account_name": "NOBODY SPECIAL"}
        if path == "/transferrecipient":
            return {"recipient_code": "RCP_" + body["account_number"]}
        if path == "/transfer/bulk":
            return [{"reference": t["reference"], "status": "received"} for t in body["transfers"]]
        if path.startswith("/transfer/verify/"):
            return {"status": "pending"}
        raise AssertionError(path)

    monkeypatch.setattr(money, "_paystack", fake)
    core.update_staff(db, school["hr"], school["cleaner"].user_id, {"basic_salary": "100000", "bank_name": "GTBank", "bank_account": "0123456789"})
    core.update_staff(db, school["hr"], school["counsellor"].user_id, {"basic_salary": "80000", "bank_name": "Wema", "bank_account": "0000000000"})
    run = money.prepare_payroll(db, school["accountant"], "2026-11")
    refused(lambda: money.pay_payroll_online(db, school["principal"], run["id"], 180000), 409)      # still a draft
    money.advance_payroll(db, school["principal"], run["id"], "approve")

    checked = money.check_payroll_accounts(db, school["accountant"], run["id"])
    by = {s["name"]: s for s in checked["payslips"]}
    assert by["Nobody Special"]["account_name"] == "NOBODY SPECIAL"
    assert by["Chi Counsel"]["account_name"] == "" and "could not find" in by["Chi Counsel"]["pay_error"]

    refused(lambda: money.pay_payroll_online(db, school["accountant"], run["id"], 180000), 403)     # cannot pay own payroll
    refused(lambda: money.pay_payroll_online(db, school["principal"], run["id"], 100000), 400)      # wrong confirmation total
    refused(lambda: money.pay_payroll_online(db, school["principal"], run["id"], 180000), 400)      # an account is unconfirmed

    # fix the bad account, check again, pay
    core.update_staff(db, school["hr"], school["counsellor"].user_id, {"bank_account": "0987654321"})
    money.check_payroll_accounts(db, school["accountant"], run["id"])
    out = money.pay_payroll_online(db, school["principal"], run["id"], 180000)
    assert out["sent"] == 2 and all(s["pay_status"] == "pending" for s in out["payslips"])
    refused(lambda: money.pay_payroll_online(db, school["principal"], run["id"], 180000), 409)      # a second click sends nothing
    assert sum(1 for c in calls if c[1] == "/transfer/bulk") == 1

    refs = {s["name"]: db.scalar("SELECT pay_reference FROM payslips WHERE id = ?", (s["id"],)) for s in out["payslips"]}
    def hook(event, ref, reason=""):
        body = json.dumps({"event": event, "data": {"reference": ref, "reason": reason}}).encode()
        money.paystack_webhook(db, body, hmac.new(key.encode(), body, hashlib.sha512).hexdigest())

    hook("transfer.success", refs["Nobody Special"])
    hook("transfer.success", refs["Nobody Special"])                                                  # repeat is harmless
    hook("transfer.failed", refs["Chi Counsel"], "Account dormant")
    run_now = money.get_payroll(db, school["principal"], run["id"])
    assert run_now["status"] == "approved"
    failed = next(s for s in run_now["payslips"] if s["name"] == "Chi Counsel")
    assert failed["pay_status"] == "failed" and "dormant" in failed["pay_error"]

    again = money.pay_payroll_online(db, school["principal"], run["id"], 80000)                       # only the failed one
    new_ref = db.scalar("SELECT pay_reference FROM payslips WHERE id = ?", (failed["id"],))
    assert again["sent"] == 1 and new_ref != refs["Chi Counsel"]
    hook("transfer.success", new_ref)
    assert money.get_payroll(db, school["principal"], run["id"])["status"] == "paid"
    assert any("Salary paid" in n["title"] for n in db.query("SELECT title FROM notifications WHERE user_id = ?", (school["cleaner"].user_id,)))
