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

## The rule every school relies on

Every row a school owns carries `organization_id`, and every query filters by the signed-in
person's school in the same SQL statement as the lookup (`app/core/context.py`,
`app/services/*`). `tests/test_tenancy.py` proves another school or a rogue learner cannot read
or change anything that is not theirs. Keep that file passing when you change code.

See the setup guide (docx) for databases, email, going live and troubleshooting.
