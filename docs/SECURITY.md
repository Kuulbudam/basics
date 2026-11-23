# Security

No system "cannot be hacked". This one is built so the common attacks fail, the
damage from an uncommon one stays small, and you find out when something is
wrong. Below is what is in place, and what is still up to you.

## What is in place

**Each school's data stays in that school.** Every row a school owns carries its
`organization_id`, and every query checks it in the same SQL statement as the
lookup, so a guessed or leaked id from another school finds nothing (404).
Independent learners only ever see their own rows. `tests/test_tenancy.py` and
`loadtest/attack_check.py` try to cross these lines, and the build fails if one works.

**Accounts**
- Passwords are hashed with scrypt; the most common passwords, and passwords
  built from the person's own name or email, are refused.
- Sign-in needs the password plus a 5-digit emailed code (a device that passed the
  code is remembered for 30 days). The code allows 5 tries and lasts 10 minutes.
- Wrong passwords lock the account for 15 minutes after 5 tries; per-IP and
  per-email rate limits stop guessing across accounts.
- Wrong email and wrong password give the same message and take the same time.
- Forgot-password links are single-use, last 30 minutes, and end every session.
- People given a temporary password must change it before they can do anything.
- Sessions end after 7 days, or 3 days without use, and on password change.

**Sessions and the browser**
- The session lives in an `HttpOnly`, `Secure`, `SameSite=Lax` cookie: no script
  on the page can read it, so even an injected script cannot steal it.
- Every state-changing request needs a header other websites cannot add, and is
  refused if it comes from another site's address (CSRF).
- A strict Content Security Policy only allows scripts from this site, which
  blocks injected inline scripts even if one got onto a page. Everything shown
  from the server or the AI is HTML-escaped.
- Clickjacking, MIME sniffing and referrer leaks are blocked by headers; HTTPS is
  enforced with HSTS.

**Input and files**
- Every field has a maximum size; whole requests are capped (1 MB for JSON).
- Uploaded photos are opened as images and re-encoded: anything that only pretends
  to be an image is refused, and phone location data (EXIF/GPS) is removed.
- All SQL uses bound parameters.

**Abuse and cost**
- Rate limits on sign-in, codes, sign-up, password reset, course codes, uploads,
  comments and every AI action, shared across all server processes.
- A daily AI allowance per school and per learner so nobody can drain your quota.
- A per-IP flood limit on all requests.

**The server**
- Only ports 80, 443 and SSH are open. SSH accepts keys only; fail2ban blocks
  repeated SSH failures. Security updates install automatically.
- The database has no route to the internet. The app runs as a non-root user in
  a read-only container with no Linux capabilities.
- In production the app refuses to start with unsafe settings (developer mode on,
  no HTTPS, SQLite, no email, open CORS). API docs and developer routes are off.
- Errors show a generic message; details go only to the server log.
- Nightly encrypted database backups.

**Every change on GitHub** runs the tests on SQLite and PostgreSQL, checks the
dependencies for known vulnerabilities (pip-audit), scans the code (bandit, and
CodeQL if the repository is public), scans for committed secrets (gitleaks), and
builds and starts the container. Dependabot proposes updates weekly.

## What is up to you

1. **Keep `.env` secret.** It holds every password. Never commit it (it is in
   `.gitignore`), never paste it into chats.
2. **Protect your GitHub and Oracle accounts with two-factor authentication.**
   Whoever controls them controls the server.
3. **Copy backups off the server** weekly (docs/OPERATIONS.md) and test a restore.
4. **Merge Dependabot's update pull requests** once the checks pass.
5. **Watch the logs and uptime** (docs/OPERATIONS.md).
6. **Data protection law.** You hold students' personal data (Nigeria Data
   Protection Act 2023, and GDPR for European users). Publish a privacy notice,
   tell schools how long data is kept, and sign a data-processing agreement with
   each school. Get a lawyer to check this before charging schools.

## Known limits

- One server is one point of failure. If it goes down, Basics is down until it is
  back (data is safe in the database and backups).
- The AI can be wrong. Diagnoses and grades are suggestions; an instructor decides.
- A note or script can contain text written to manipulate the AI ("prompt
  injection"). The worst it can do is make that person's own Basics content wrong:
  the AI has no access to the database or other users, and its output is always
  escaped before display.

## Reporting a problem

If you find a security problem, email the owner directly rather than opening a
public issue.
