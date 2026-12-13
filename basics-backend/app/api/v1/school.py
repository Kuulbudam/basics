"""School administration API: roles, staff, parents, classes, terms, fees,
payments, expenses, payroll, attendance, results, records modules, the school
overview and the parent portal, and for universities (/school/uni/...)
departments, courses, registration, result approval and transcripts. Every call checks the caller's module
permissions (app/school/permissions.py), never their role's name."""

from fastapi import APIRouter, Body, Depends, Header, Request
from fastapi.responses import PlainTextResponse

from app.core import ratelimit
from app.core.context import Ctx
from app.core.db import get_db
from app.core.deps import require_user
from app.school import academics, core, institution, money, overview, parents, questionbank, records, university

router = APIRouter(prefix="/school", tags=["School administration"])
J = Body(default_factory=dict)


# ---------------------------------------------------------------- access, roles, staff
@router.get("/access")
def access(ctx: Ctx = Depends(require_user)):
    return core.my_access(get_db(), ctx)


@router.get("/roles/templates")
def role_templates(ctx: Ctx = Depends(require_user)):
    return core.role_templates(get_db(), ctx)


@router.get("/roles")
def list_roles(ctx: Ctx = Depends(require_user)):
    return core.list_roles(get_db(), ctx)


@router.post("/roles")
def create_role(body: dict = J, ctx: Ctx = Depends(require_user)):
    return core.save_role(get_db(), ctx, None, name=body.get("name", ""), description=body.get("description", ""),
                          template=body.get("template", ""), permissions=body.get("permissions"))


@router.put("/roles/{role_id}")
def update_role(role_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return core.save_role(get_db(), ctx, role_id, name=body.get("name", ""), description=body.get("description", ""),
                          template=body.get("template", ""), permissions=body.get("permissions"))


@router.delete("/roles/{role_id}")
def delete_role(role_id: str, ctx: Ctx = Depends(require_user)):
    core.delete_role(get_db(), ctx, role_id)
    return {"ok": True}


@router.get("/staff")
def list_staff(ctx: Ctx = Depends(require_user)):
    return core.list_staff(get_db(), ctx)


@router.post("/staff")
def create_staff(body: dict = J, ctx: Ctx = Depends(require_user)):
    return core.create_staff(get_db(), ctx, body)


@router.put("/staff/{user_id}")
def update_staff(user_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return core.update_staff(get_db(), ctx, user_id, body)


@router.post("/people/{user_id}/reset-password")
def reset_password(user_id: str, ctx: Ctx = Depends(require_user)):
    return core.reset_password(get_db(), ctx, user_id)


@router.post("/announce")
def announce(body: dict = J, ctx: Ctx = Depends(require_user)):
    return core.announce(get_db(), ctx, body)


@router.get("/directory")
def directory(ctx: Ctx = Depends(require_user)):
    return core.directory(get_db(), ctx)


@router.get("/audit")
def audit_log(q: str = "", ctx: Ctx = Depends(require_user)):
    return core.list_audit(get_db(), ctx, q=q)


# ---------------------------------------------------------------- students, parents, classes, terms
@router.get("/students")
def list_students(ctx: Ctx = Depends(require_user)):
    return core.list_students(get_db(), ctx)


@router.post("/students")
def create_student(body: dict = J, ctx: Ctx = Depends(require_user)):
    return core.create_student(get_db(), ctx, body)


@router.post("/students/import")
def import_students(body: dict = J, ctx: Ctx = Depends(require_user)):
    import csv
    import io

    from app.core.errors import bad_request

    reader = csv.DictReader(io.StringIO(str(body.get("csv") or "")[:2_000_000]))
    headers = {(h or "").strip().lower() for h in (reader.fieldnames or [])}
    if not {"name", "email"} <= headers:
        raise bad_request("The first row must name the columns: name, email, then department and level (or class).")
    rows = [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()} for r in reader]
    return core.import_school_students(get_db(), ctx, rows)


@router.post("/accounts/{user_id}/status")
def account_status(user_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return core.set_account_status(get_db(), ctx, user_id, str(body.get("status") or ""))


@router.put("/students/{student_id}/profile")
def save_student_profile(student_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return core.save_student_profile(get_db(), ctx, student_id, body)


@router.post("/students/promote")
def promote_students(body: dict = J, ctx: Ctx = Depends(require_user)):
    return core.promote_students(get_db(), ctx, dry_run=not body.get("confirm"))


@router.get("/settings")
def school_settings(ctx: Ctx = Depends(require_user)):
    return institution.get_settings(get_db(), ctx)


@router.put("/settings")
def save_school_settings(body: dict = J, ctx: Ctx = Depends(require_user)):
    return institution.save_settings(get_db(), ctx, body)


@router.post("/parents")
def create_parent(body: dict = J, ctx: Ctx = Depends(require_user)):
    return core.create_parent(get_db(), ctx, body)


@router.delete("/parents/{parent_id}/children/{student_id}")
def unlink_parent(parent_id: str, student_id: str, ctx: Ctx = Depends(require_user)):
    core.unlink_parent(get_db(), ctx, parent_id, student_id)
    return {"ok": True}


@router.get("/classes")
def list_classes(ctx: Ctx = Depends(require_user)):
    return core.list_classes(get_db(), ctx)


@router.post("/classes")
def create_class(body: dict = J, ctx: Ctx = Depends(require_user)):
    return core.save_class(get_db(), ctx, None, body)


@router.put("/classes/{class_id}")
def update_class(class_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return core.save_class(get_db(), ctx, class_id, body)


@router.delete("/classes/{class_id}")
def delete_class(class_id: str, ctx: Ctx = Depends(require_user)):
    core.delete_class(get_db(), ctx, class_id)
    return {"ok": True}


@router.get("/terms")
def list_terms(ctx: Ctx = Depends(require_user)):
    return core.list_terms(get_db(), ctx)


@router.post("/terms")
def create_term(body: dict = J, ctx: Ctx = Depends(require_user)):
    return core.save_term(get_db(), ctx, None, body)


@router.put("/terms/{term_id}")
def update_term(term_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return core.save_term(get_db(), ctx, term_id, body)


# ---------------------------------------------------------------- fees and payments
@router.get("/fees/items")
def fee_items(term_id: str | None = None, ctx: Ctx = Depends(require_user)):
    return money.list_fee_items(get_db(), ctx, term_id)


@router.post("/fees/items")
def create_fee_item(body: dict = J, ctx: Ctx = Depends(require_user)):
    return money.save_fee_item(get_db(), ctx, None, body)


@router.put("/fees/items/{item_id}")
def update_fee_item(item_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return money.save_fee_item(get_db(), ctx, item_id, body)


@router.delete("/fees/items/{item_id}")
def delete_fee_item(item_id: str, ctx: Ctx = Depends(require_user)):
    money.delete_fee_item(get_db(), ctx, item_id)
    return {"ok": True}


@router.post("/fees/generate")
def generate_invoices(body: dict = J, ctx: Ctx = Depends(require_user)):
    return money.generate_invoices(get_db(), ctx, body.get("term_id"), body.get("class_id"))


@router.get("/fees/invoices")
def invoices(term_id: str | None = None, class_id: str | None = None, status: str | None = None,
             ctx: Ctx = Depends(require_user)):
    return money.list_invoices(get_db(), ctx, term_id, class_id, status)


@router.get("/fees/invoices/{invoice_id}")
def invoice(invoice_id: str, ctx: Ctx = Depends(require_user)):
    return money.get_invoice(get_db(), ctx, invoice_id)


@router.post("/fees/invoices/{invoice_id}/lines")
def add_line(invoice_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return money.add_line(get_db(), ctx, invoice_id, body)


@router.post("/fees/lines/{line_id}/decide")
def decide_line(line_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return money.decide_line(get_db(), ctx, line_id, bool(body.get("approve")))


@router.delete("/fees/lines/{line_id}")
def remove_line(line_id: str, ctx: Ctx = Depends(require_user)):
    money.remove_line(get_db(), ctx, line_id)
    return {"ok": True}


@router.post("/fees/invoices/{invoice_id}/payments")
def record_payment(invoice_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return money.record_payment(get_db(), ctx, invoice_id, body)


@router.post("/fees/payments/{payment_id}/reverse")
def reverse_payment(payment_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    money.reverse_payment(get_db(), ctx, payment_id, body.get("reason", ""))
    return {"ok": True}


@router.get("/fees/payments")
def payments(ctx: Ctx = Depends(require_user)):
    return money.list_payments(get_db(), ctx)


@router.get("/fees/receipts/{payment_id}")
def receipt(payment_id: str, ctx: Ctx = Depends(require_user)):
    return money.receipt(get_db(), ctx, payment_id)


@router.get("/fees/debtors")
def debtors(term_id: str | None = None, ctx: Ctx = Depends(require_user)):
    return money.debtors(get_db(), ctx, term_id)


@router.post("/fees/reminders")
def reminders(body: dict = J, ctx: Ctx = Depends(require_user)):
    return money.send_reminders(get_db(), ctx, body.get("invoice_ids") or [], body.get("message", ""))


@router.post("/fees/match")
def match(body: dict = J, ctx: Ctx = Depends(require_user)):
    return money.match_transfers(get_db(), ctx, body.get("statement", ""))


@router.get("/my-fees")
def my_fees(ctx: Ctx = Depends(require_user)):
    return money.my_fees(get_db(), ctx)


@router.post("/pay/start")
def pay_start(body: dict = J, ctx: Ctx = Depends(require_user)):
    db = get_db()
    ratelimit.hit(db, f"pay:user:{ctx.user_id}", 20, 3600, "You have started many payments this hour. Try again later.")
    return money.start_online_payment(db, ctx, body.get("invoice_id", ""), body.get("amount"))


@router.get("/pay/verify/{reference}")
def pay_verify(reference: str, ctx: Ctx = Depends(require_user)):
    return money.verify_online_payment(get_db(), ctx, reference)


@router.post("/paystack/webhook")
async def paystack_webhook(request: Request, x_paystack_signature: str = Header(default="")):
    money.paystack_webhook(get_db(), await request.body(), x_paystack_signature)
    return {"ok": True}


# ---------------------------------------------------------------- expenses and payroll
@router.get("/expenses")
def expenses(ctx: Ctx = Depends(require_user)):
    return money.list_expenses(get_db(), ctx)


@router.post("/expenses")
def request_expense(body: dict = J, ctx: Ctx = Depends(require_user)):
    return money.request_expense(get_db(), ctx, body)


@router.post("/expenses/{expense_id}/decide")
def decide_expense(expense_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return money.decide_expense(get_db(), ctx, expense_id, body.get("action", ""), body.get("note", ""))


@router.get("/payroll")
def payroll(ctx: Ctx = Depends(require_user)):
    return money.list_payroll(get_db(), ctx)


@router.post("/payroll")
def prepare_payroll(body: dict = J, ctx: Ctx = Depends(require_user)):
    return money.prepare_payroll(get_db(), ctx, body.get("month", ""))


@router.get("/payroll/{run_id}")
def get_payroll(run_id: str, ctx: Ctx = Depends(require_user)):
    return money.get_payroll(get_db(), ctx, run_id)


@router.get("/banks")
def banks(ctx: Ctx = Depends(require_user)):
    return money.banks(get_db(), ctx)


@router.post("/payroll/{run_id}/check-accounts")
def check_payroll_accounts(run_id: str, ctx: Ctx = Depends(require_user)):
    return money.check_payroll_accounts(get_db(), ctx, run_id)


@router.post("/payroll/{run_id}/pay-online")
def pay_payroll_online(run_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return money.pay_payroll_online(get_db(), ctx, run_id, body.get("confirm_total"))


@router.post("/payroll/{run_id}/refresh")
def refresh_payouts(run_id: str, ctx: Ctx = Depends(require_user)):
    return money.refresh_payouts(get_db(), ctx, run_id)


@router.post("/payroll/{run_id}/{action}")
def advance_payroll(run_id: str, action: str, ctx: Ctx = Depends(require_user)):
    return money.advance_payroll(get_db(), ctx, run_id, action)


@router.get("/payroll/{run_id}/bank.csv")
def bank_csv(run_id: str, ctx: Ctx = Depends(require_user)):
    return PlainTextResponse(money.bank_schedule_csv(get_db(), ctx, run_id), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="payroll-{run_id[:8]}.csv"'})


@router.get("/me/payslips")
def my_payslips(ctx: Ctx = Depends(require_user)):
    return money.my_payslips(get_db(), ctx)


# ---------------------------------------------------------------- attendance and results
@router.get("/attendance/{class_id}/{day}")
def register(class_id: str, day: str, ctx: Ctx = Depends(require_user)):
    return academics.register(get_db(), ctx, class_id, day)


@router.post("/attendance/{class_id}/{day}")
def save_register(class_id: str, day: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return academics.save_register(get_db(), ctx, class_id, day, body.get("marks") or {})


@router.get("/attendance/{class_id}")
def class_attendance(class_id: str, since: str = "", ctx: Ctx = Depends(require_user)):
    return academics.class_attendance(get_db(), ctx, class_id, since)


@router.get("/results/{class_id}/subjects")
def subjects(class_id: str, term_id: str | None = None, ctx: Ctx = Depends(require_user)):
    return academics.subjects_for(get_db(), ctx, class_id, term_id)


@router.get("/results/{class_id}/sheet")
def score_sheet(class_id: str, subject: str, term_id: str | None = None, ctx: Ctx = Depends(require_user)):
    return academics.score_sheet(get_db(), ctx, class_id, subject, term_id)


@router.post("/results/{class_id}/sheet")
def save_scores(class_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return academics.save_scores(get_db(), ctx, class_id, body.get("subject", ""), body.get("rows") or [], body.get("term_id"))


@router.post("/results/{class_id}/ca-from-tests")
def secondary_ca_from_tests(class_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return academics.fill_ca_from_tests(get_db(), ctx, class_id, body.get("subject", ""), body.get("course_id", ""),
                                        body.get("test_ids") or [], body.get("term_id"))


@router.get("/results/{class_id}/broadsheet")
def broadsheet(class_id: str, term_id: str | None = None, ctx: Ctx = Depends(require_user)):
    return academics.broadsheet(get_db(), ctx, class_id, term_id)


@router.post("/results/{class_id}/comments/draft")
def draft_comments(class_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return academics.draft_comments(get_db(), ctx, class_id, body.get("term_id"))


@router.post("/results/{class_id}/publish")
def publish_class(class_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return academics.publish_class(get_db(), ctx, class_id, body.get("term_id"))


@router.get("/report-cards/{student_id}")
def report_card(student_id: str, term_id: str | None = None, ctx: Ctx = Depends(require_user)):
    return academics.report_card(get_db(), ctx, student_id, term_id)


@router.put("/report-cards/{student_id}")
def save_card(student_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return academics.save_card(get_db(), ctx, student_id, body, body.get("term_id"))


@router.get("/report-cards/{student_id}/terms")
def card_terms(student_id: str, ctx: Ctx = Depends(require_user)):
    return academics.student_terms(get_db(), ctx, student_id)


# ---------------------------------------------------------------- records modules
@router.get("/records")
def records_meta(ctx: Ctx = Depends(require_user)):
    return records.meta(get_db(), ctx)


@router.get("/records/{module}")
def list_records(module: str, status: str = "", student_id: str = "", q: str = "", ctx: Ctx = Depends(require_user)):
    return records.list_records(get_db(), ctx, module, status=status, student_id=student_id, q=q)


@router.post("/records/{module}")
def create_record(module: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return records.save_record(get_db(), ctx, module, None, body)


@router.put("/records/{module}/{record_id}")
def update_record(module: str, record_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return records.save_record(get_db(), ctx, module, record_id, body)


@router.post("/records/{module}/{record_id}/status")
def record_status(module: str, record_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return records.set_status(get_db(), ctx, module, record_id, body.get("status", ""))


@router.delete("/records/{module}/{record_id}")
def delete_record(module: str, record_id: str, ctx: Ctx = Depends(require_user)):
    records.delete_record(get_db(), ctx, module, record_id)
    return {"ok": True}


@router.post("/records/inventory/{record_id}/stock")
def move_stock(record_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return records.move_stock(get_db(), ctx, record_id, body.get("change"), body.get("note", ""))


# ---------------------------------------------------------------- overview and parents
@router.get("/overview")
def school_overview(ctx: Ctx = Depends(require_user)):
    return overview.overview(get_db(), ctx)


@router.post("/briefing")
def briefing(ctx: Ctx = Depends(require_user)):
    db = get_db()
    ratelimit.hit(db, f"briefing:user:{ctx.user_id}", 20, 3600, "You have asked for many briefings this hour.")
    return overview.briefing(db, ctx)


@router.get("/parent")
def parent_home(ctx: Ctx = Depends(require_user)):
    return parents.home(get_db(), ctx)


@router.post("/parent/ask")
def parent_ask(body: dict = J, ctx: Ctx = Depends(require_user)):
    db = get_db()
    ratelimit.hit(db, f"ask:user:{ctx.user_id}", 30, 3600, "You have asked many questions this hour. Try again later.")
    return parents.ask(db, ctx, body.get("question", ""))


# ---------------------------------------------------------------- universities
@router.get("/uni/departments")
def departments(ctx: Ctx = Depends(require_user)):
    return university.list_departments(get_db(), ctx)


@router.post("/uni/departments")
def create_department(body: dict = J, ctx: Ctx = Depends(require_user)):
    return university.save_department(get_db(), ctx, None, body)


@router.put("/uni/departments/{dept_id}")
def update_department(dept_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return university.save_department(get_db(), ctx, dept_id, body)


@router.delete("/uni/departments/{dept_id}")
def delete_department(dept_id: str, ctx: Ctx = Depends(require_user)):
    university.delete_department(get_db(), ctx, dept_id)
    return {"ok": True}


@router.get("/uni/courses")
def courses(department: str = "", level: str = "", semester: str = "", term_id: str | None = None,
            ctx: Ctx = Depends(require_user)):
    return university.list_courses(get_db(), ctx, department=department, level=level, semester=semester, term_id=term_id)


@router.post("/uni/courses")
def create_course(body: dict = J, ctx: Ctx = Depends(require_user)):
    return university.save_course(get_db(), ctx, None, body)


@router.put("/uni/courses/{course_id}")
def update_course(course_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return university.save_course(get_db(), ctx, course_id, body)


@router.delete("/uni/courses/{course_id}")
def delete_course(course_id: str, ctx: Ctx = Depends(require_user)):
    university.delete_course(get_db(), ctx, course_id)
    return {"ok": True}


@router.get("/uni/registration")
def registration(student_id: str | None = None, term_id: str | None = None, ctx: Ctx = Depends(require_user)):
    return university.registration(get_db(), ctx, student_id, term_id)


@router.post("/uni/registration")
def save_registration(body: dict = J, ctx: Ctx = Depends(require_user)):
    return university.save_registration(get_db(), ctx, body.get("student_id"), body.get("course_ids") or [], body.get("term_id"))


@router.get("/uni/registration/queue")
def registration_queue(term_id: str | None = None, ctx: Ctx = Depends(require_user)):
    return university.registration_queue(get_db(), ctx, term_id)


@router.post("/uni/registration/{student_id}/decide")
def decide_registration(student_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return university.decide_registration(get_db(), ctx, student_id, body.get("decision", ""), body.get("note", ""),
                                          body.get("term_id"))


@router.get("/uni/results")
def results_board(term_id: str | None = None, ctx: Ctx = Depends(require_user)):
    return university.results_board(get_db(), ctx, term_id)


@router.get("/uni/results/{course_id}")
def course_sheet(course_id: str, term_id: str | None = None, ctx: Ctx = Depends(require_user)):
    return university.course_sheet(get_db(), ctx, course_id, term_id)


@router.post("/uni/results/{course_id}")
def save_course_scores(course_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return university.save_course_scores(get_db(), ctx, course_id, body.get("rows") or [], body.get("term_id"))


@router.post("/uni/courses/{course_id}/ca-from-tests")
def ca_from_tests(course_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return university.fill_ca_from_tests(get_db(), ctx, course_id, body.get("test_ids") or [], body.get("term_id"))


@router.post("/uni/results/{course_id}/{action}")
def act_on_sheet(course_id: str, action: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return university.act_on_sheet(get_db(), ctx, course_id, action, body.get("note", ""), body.get("term_id"))


@router.get("/uni/summary/{class_id}")
def result_summary(class_id: str, term_id: str | None = None, ctx: Ctx = Depends(require_user)):
    return university.result_summary(get_db(), ctx, class_id, term_id)


@router.get("/uni/transcript/{student_id}")
def transcript(student_id: str, provisional: bool = False, ctx: Ctx = Depends(require_user)):
    return university.transcript(get_db(), ctx, student_id, provisional=provisional)


@router.get("/uni/me")
def my_academics(student_id: str | None = None, ctx: Ctx = Depends(require_user)):
    return university.my_academics(get_db(), ctx, student_id)


@router.get("/uni/lectures")
def my_lectures(ctx: Ctx = Depends(require_user)):
    return university.my_courses(get_db(), ctx)


@router.get("/uni/lectures/{course_id}/{day}")
def lecture_register(course_id: str, day: str, ctx: Ctx = Depends(require_user)):
    return university.course_register(get_db(), ctx, course_id, day)


@router.post("/uni/lectures/{course_id}/{day}")
def save_lecture_register(course_id: str, day: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return university.save_course_register(get_db(), ctx, course_id, day, body.get("marks") or {})


# ---------------------------------------------------------------- question bank and exam prep
@router.get("/bank")
def bank_list(request: Request, ctx: Ctx = Depends(require_user)):
    return questionbank.list_questions(get_db(), ctx, dict(request.query_params))


@router.post("/bank")
def bank_add(body: dict = J, ctx: Ctx = Depends(require_user)):
    return questionbank.save_question(get_db(), ctx, None, body)


@router.put("/bank/{question_id}")
def bank_edit(question_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return questionbank.save_question(get_db(), ctx, question_id, body)


@router.delete("/bank/{question_id}")
def bank_delete(question_id: str, ctx: Ctx = Depends(require_user)):
    questionbank.delete_question(get_db(), ctx, question_id)
    return {"ok": True}


@router.post("/bank/import")
def bank_import(body: dict = J, ctx: Ctx = Depends(require_user)):
    return questionbank.import_csv(get_db(), ctx, body.get("csv", ""), body.get("defaults") or {})


@router.get("/practice")
def practice_list(ctx: Ctx = Depends(require_user)):
    return questionbank.my_practice(get_db(), ctx)


@router.post("/practice")
def practice_start(body: dict = J, ctx: Ctx = Depends(require_user)):
    db = get_db()
    ratelimit.hit(db, f"practice:{ctx.user_id}", 60, 3600, "You have started a lot of practice this hour. Take a short break.")
    return questionbank.start_practice(db, ctx, body)


@router.get("/practice/{attempt_id}")
def practice_get(attempt_id: str, ctx: Ctx = Depends(require_user)):
    return questionbank.get_practice(get_db(), ctx, attempt_id)


@router.post("/practice/{attempt_id}/submit")
def practice_submit(attempt_id: str, body: dict = J, ctx: Ctx = Depends(require_user)):
    return questionbank.submit_practice(get_db(), ctx, attempt_id, body.get("answers") or {})


@router.get("/test-accounts")
def test_accounts(ctx: Ctx = Depends(require_user)):
    return core.list_test_accounts(get_db(), ctx)


@router.post("/test-accounts")
def create_test_accounts(ctx: Ctx = Depends(require_user)):
    return core.create_test_accounts(get_db(), ctx)


@router.delete("/test-accounts")
def delete_test_accounts(ctx: Ctx = Depends(require_user)):
    return core.delete_test_accounts(get_db(), ctx)
