# The school system

Basics now runs a school's office as well as its learning: staff and parent accounts, roles the
school names itself, fees and online payments, expenses, payroll, attendance, results and report
cards, and the smaller office modules. Teachers keep the instructor account; students and rogue
learners are unchanged.

## Accounts

| Account | Who | Created by |
| --- | --- | --- |
| Admin | School administrators. Every permission. | Basics (`create-school`) or another admin |
| Instructor | Teachers. Can also hold office roles (a Vice Principal who teaches). | Admin, or Staff page |
| Staff | Office staff: bursar, HR, store, nurse, security... | Staff page, by anyone who can edit "Staff and roles" |
| Parent | Parents and guardians, linked to one or more children | Students page, by anyone who can edit "Students and parents" |
| Student | Unchanged | Admin |

New staff and parents get an email with a temporary password (when email is set up). Without
email, the person who created the account sees the temporary password once and shares it.

## Roles and permissions

A role is a name the school chooses plus a level for each module:

- **view**: read only
- **edit**: create and change records
- **approve**: also sign off what others submit (discounts, expenses, payroll, leave, exeat,
  report cards)

A person can hold several roles. Each role can apply to the whole school, one section
(`section:Senior`) or one class (`class:<id>`), which limits students, attendance, results and
fees to that part of the school.

The app checks modules and levels, never role names, so "Bursar" and "Head of Accounts" behave
the same if they have the same permissions. Templates (Principal, Bursar, Accountant, HR Officer,
Exams Officer, Counsellor, Store Manager, Proprietor, Auditor and others) are only starting points.

Rules that apply to everyone:

- Nobody approves their own discount, expense, leave request or payroll (admins excepted).
- Counselling, health and special-needs records are private: only roles given those modules see
  them, and they are never shown to parents.
- Every change to money, records, roles and accounts goes to the audit log, which cannot be edited.
- Any member of staff can ask for leave, ask to spend money and report maintenance, and sees their
  own payslips under "My requests".

## Modules

| Module | What it does |
| --- | --- |
| School overview | Headline numbers, what is waiting for you, students who may need attention, AI briefing |
| Staff and roles | Staff directory, profiles, roles and scope, salary set-up, switching accounts off |
| Students and parents | Students with class and parents, classes, terms, parent accounts |
| Fees | Fee items by school, section or class; invoices; optional fees; discounts with approval; payments and receipts; debtors by age; reminders; bank-statement matching; Paystack |
| Expenses | Requests, approvals, paid, spending by category |
| Payroll | Monthly runs from each person's pay set-up, approval by a second person, bank schedule CSV, payslips |
| Attendance | Class registers, parent alerts for absence, 30-day summaries |
| Results | Score entry (CA and exam), grades, broadsheet with checks, report cards, AI comment drafts, publishing |
| School office | Admissions, leave, store, library and loans, counselling, health, special needs, behaviour, hostel allocation, exeat, bus routes and riders, visitor log, pick-up persons, maintenance, timetable (with clash checks) |
| School notices | Announcements to everyone, staff, parents or students |
| Audit log | Who did what and when |

## Parents

Parents see each child's fees (and pay online when Paystack is set up), attendance, Basics
progress and published report cards, and can ask questions such as "How much do I owe?". Answers
come only from the school's records.

## Money

- Amounts are stored in kobo; nothing is rounded twice.
- Offline payments (cash, POS, transfer, cheque) get a receipt number at once. A reversal needs a
  reason and someone who can approve fees.
- Online payments go through Paystack. Set `BASICS_PAYSTACK_SECRET_KEY` on the server, set the
  school's Paystack subaccount code as `paystack_subaccount` in its settings so money settles
  straight into the school's bank account, and point Paystack's webhook at
  `/api/school/paystack/webhook`. Payments are confirmed by the signed webhook or by the parent's
  return to the site; an amount that does not match is never accepted.
- Payroll does not calculate tax by itself yet: enter tax, pension and other deductions as amounts
  or percentages of basic salary per person.

## AI

The AI drafts and summarises; a person decides. It writes the weekly briefing, report-card comment
drafts (marked as drafts for the teacher to edit) and answers to parents, always from the school's
own figures. Without an AI key, or if the AI fails, each falls back to a plain template. Bank
matching, early warnings, result checks and reorder alerts are rules, not AI.

## School settings

Stored in the organization's `settings_json`:

| Key | Default | Meaning |
| --- | --- | --- |
| `ca_max`, `exam_max` | 40, 60 | Maximum continuous assessment and exam scores |
| `grading` | 70 A, 60 B, 50 C, 45 D, 40 E, else F | List of `[minimum, grade]` |
| `show_positions` | false | Show class positions on broadsheets and report cards |
| `absence_alerts` | true | Tell parents when a child is marked absent |
| `subjects` | [] | Subjects suggested for score entry |
| `paystack_subaccount` | | Paystack subaccount code for this school |

## Not built yet

Tax calculation in payroll, SMS and WhatsApp sending (notices and reminders are in-app for now),
automatic timetable generation, and multi-campus groups with a proprietor above several schools.
