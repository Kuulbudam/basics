# Basics front end

Plain HTML, CSS and JavaScript (no build step). It talks to the Basics backend.

## Open it

Easiest: start the backend (`../basics-backend/run.sh`) and open http://127.0.0.1:8000 .

Or serve this folder yourself (for example VS Code "Live Server") and the app will call the backend at
http://127.0.0.1:8000 . To use a different server address, edit `js/config.js`.

## How it is organised

    index.html             loads every script, in order
    css/                   styles (layout.css, theme.css, ...)
    js/config.js           where the backend lives (set apiBase here if needed)
    js/core/api.js         talking to the server: address, sign-in token, errors
    js/core/session.js     sign in / out, loading data after sign-in, background refresh
    js/core/hydrate.js     turns the server's data into the lists the pages draw from
    js/core/router.js      menus, switching pages, roles
    js/data/               the lists the pages read (empty until sign-in fills them)
    pages/<name>/<name>.js one file per screen (plus its .css)

## Pages that run on real data

Login and sign-up, student / rogue / instructor / admin dashboards, courses, lessons (lecture),
Basics (Concept, Understanding, Implementation, Mastery), assignments, quizzes and theory tests,
the test builder and test list, submissions and marking, script upload, student progress,
announcements, notifications, users, course management, analysis, reports, class calendar,
system settings, profile.

## Things to know

* Every piece of text that comes from the server or a user passes through `escapeHtml` (`E(...)`)
  before it is put in a page. Keep doing that in new code.
* Class times are read-only for instructors; administrators set them in Course management.
* The "Exam preparation" cards say "Coming soon" because that feature is not built yet.
