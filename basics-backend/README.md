# Basics backend

FastAPI + SQLite/PostgreSQL + the Basics AI engine.

## Run it (macOS / Linux)

    ./run.sh                                   # creates .venv, installs, makes .env, starts the server
    python -m app.cli seed-demo --reset        # (in another tab, with the venv active) loads demo schools

Open http://127.0.0.1:8000 . The front end (`../basics-app`) is served from the same address.
API docs (developer mode only): http://127.0.0.1:8000/docs

Demo accounts all use the password `basics-demo-1` (see the printout from `seed-demo`).

## What is where

    app/main.py            the web app: routes, CORS, serving the front end
    app/api/v1/            product API (auth, people, courses, notes, tests, submissions, basics, ...)
    app/services/          the logic behind each route (this is where the rules live)
    app/core/              settings, database layer, migrations, security, tenancy (context.py)
    app/engine/            the AI engine: four-stage Basics, exploded views, mastery grading, providers
    app/seed.py            demo data (two schools, a rogue learner, lessons, quizzes, diagnosed work)
    app/cli.py             command line tools (migrate, create-school, seed-demo, check)
    app/core/middleware.py security headers, CSRF, size limits, flood guard
    app/core/ratelimit.py  rate limits and the daily AI allowance
    app/services/jobs.py   durable background jobs (python -m app.worker to run them separately)
    tests/                 pytest suite (run:  pip install -r requirements-dev.txt && pytest -q)
    loadtest/              load test, attack checks and a real-browser check against a running server

## Commands

    python -m app.cli migrate
    python -m app.cli create-school --name "Victory University" --admin-name "Ada Nwosu" --admin-email ada@victory.edu
    python -m app.cli reset-password --email someone@school.edu
    python -m app.cli seed-demo --reset
    python -m app.cli check
    pytest -q                                   # SQLite
    TEST_DATABASE_URL=postgresql://... pytest -q  # PostgreSQL (the test database is wiped)

## Rogue learner space (`/api/learner`)

Learners without a school can organise their own study. Everything here is owned by the
signed-in rogue learner and is invisible to schools (migration `0003_learner_space`).

    GET    /api/learner/courses              their courses (code, title, note and script counts)
    POST   /api/learner/courses              {code, title}
    PUT    /api/learner/courses/{id}         rename
    DELETE /api/learner/courses/{id}         notes and scripts in it become unsorted
    GET    /api/learner/scripts              uploaded test scripts and their status
    POST   /api/learner/scripts              multipart: title, course_id, own_work, files[], guide[]
    GET    /api/learner/scripts/{id}         one script with its diagnosis
    POST   /api/learner/scripts/{id}/retry   re-run a failed script
    DELETE /api/learner/scripts/{id}

Notes take an optional `learner_course_id`. A script is transcribed page by page (with the
marking guide, if given, as reference), each answer is diagnosed, and the missed concepts
become a Basics flow (`script:{id}`) in the learner's Basics list. Processing runs as the
`learner_script` background job.

## Long notes

The AI reads a note in parts of `BASICS_MAX_CONTEXT_CHARS` (default 6000) characters, up to
`BASICS_MAX_NOTE_SECTIONS` parts (default 6). The first part sets the main concept; each later
part adds its own concepts and highlights, up to `BASICS_MAX_NOTE_NODES` (default 40). Each part
is one AI call. Notes mapped before this (start only) report `map_partial: true`; rebuilding
the note (`POST /api/notes/{id}/generate`) reads it again in full.

## Note modules and suggested videos

When a note is mapped the AI also splits it into modules (`map.sections`: title and start offset),
shown in the lesson's side panel. Notes mapped before this get modules by rule: the note's own
numbered headings, else parts of about 1500 characters. `map_partial: true` means the note can be
read again (`POST /api/notes/{id}/generate`) for AI modules and highlights to the end.

`GET /api/notes/{id}/videos?module=N` suggests YouTube videos for one module (subject + module title
+ key concepts in it). Set `BASICS_YOUTUBE_API_KEY` (YouTube Data API v3) to turn it on; without it the
endpoint answers `enabled: false` and the page shows nothing. Each search costs 100 of YouTube's
10,000 free daily units, so results are cached per query for 14 days (`video_searches`), searches
are capped at 90 a day, and the page only asks when the reader scrolls near a module.

## School administration (`/api/school`)

Staff (`staff`) and parent (`parent`) accounts, custom roles, fees, payroll, attendance, results
and the school-office modules. See `docs/SCHOOL.md` for the full guide. In short:

- `app/school/permissions.py`: the modules, role templates and the permission check. Roles are
  named freely by each school; code only checks module levels (view, edit, approve) and scope.
- `app/school/core.py`: roles, staff and parent accounts, classes, terms, announcements, audit log.
- `app/school/money.py`: fees, invoices, discounts, payments, Paystack, debtors, expenses, payroll.
- `app/school/academics.py`: registers, scores, broadsheets, report cards, AI comment drafts.
- `app/school/records.py`: admissions, leave, store, library, welfare, boarding, transport, gate,
  maintenance and timetable, all defined once and stored in `school_records`.
- `app/school/overview.py`, `parents.py`, `ai.py`: the school overview and briefing, the parent
  portal and assistant, and the AI writing helper (falls back to templates without an AI key).

Online payment needs `BASICS_PAYSTACK_SECRET_KEY`, and each school's Paystack subaccount code in its
settings as `paystack_subaccount` so money settles straight into the school's bank account. Point
Paystack's webhook at `https://<your domain>/api/school/paystack/webhook`.

## The rule every school relies on

Every row a school owns carries `organization_id`, and every query filters by the signed-in
person's school in the same SQL statement as the lookup (`app/core/context.py`,
`app/services/*`). `tests/test_tenancy.py` proves another school or a rogue learner cannot read
or change anything that is not theirs. Keep that file passing when you change code.

See the setup guide (docx) for databases, email, going live and troubleshooting.
