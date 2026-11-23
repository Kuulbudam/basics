# Basics

AI learning diagnosis for schools and independent learners. Students submit work, Basics finds the first step that went wrong, and builds a "Basics" for each concept they missed: what it is, how it connects, how it is used, and a mastery question.

```
basics-app/        the web app (plain HTML, CSS, JavaScript; no build step)
basics-backend/    the API, database, background jobs and AI engine (Python, FastAPI)
deploy/            everything to run it on a server: Docker, HTTPS, backups
.github/           automatic tests, security scans and deployment
docs/              DEPLOY.md (put it online), OPERATIONS.md (run it), SECURITY.md
```

## Run it on your computer

You need Python 3.10 or newer.

```bash
cd basics-backend
./run.sh                                   # first run installs everything, then starts the server
# in a second terminal:
cd basics-backend && source .venv/bin/activate
python -m app.cli seed-demo --reset        # demo schools and people, password: basics-demo-1
```

Open http://127.0.0.1:8000. In development the sign-in code is shown on screen.

Run the tests: `pip install -r requirements-dev.txt && pytest -q`

## Put it online (free)

Read **[docs/DEPLOY.md](docs/DEPLOY.md)**. In short: one free Oracle Cloud server runs everything (app, database, HTTPS, nightly backups), Groq's free tier runs the AI, and Brevo's free tier sends the sign-in emails. GitHub tests every change and can update the server for you.

## What protects it

See **[docs/SECURITY.md](docs/SECURITY.md)**. The short version: separate data per school, enforced in every database query; sessions in cookies scripts cannot read; CSRF and rate limits on every sensitive action; uploads re-encoded; strict browser security headers; the server refuses to start with unsafe settings.

## How much it handles

Measured on 2 CPUs (the same as the free server), PostgreSQL, 3 web processes:

| Students using it at the same time | Errors | Typical screen (p95) |
|---|---|---|
| 300 | 0 | under 0.1 s |
| 1,000 | 0.6% | about 1 s (overloaded; the test traffic shared the same 2 CPUs) |

The AI provider's free quota runs out long before the server does. See "AI limits" in DEPLOY.md.
