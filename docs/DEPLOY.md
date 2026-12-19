# Putting Basics online for free

You will set up four free accounts, then run one script on a server. It takes
about an hour the first time.

| What | Free service | Why this one |
|---|---|---|
| Server (app, database, HTTPS, backups) | Oracle Cloud "Always Free" | Never sleeps. 2 CPUs, 12 GB memory, 200 GB disk. Needs a card to verify you; it is not charged on Always Free. |
| AI | Groq | Free tier, fast, and Groq does not train on your data. |
| Email (sign-in codes, password resets) | Brevo | 300 emails a day free. |
| Code, tests, deploys | GitHub | Already set up in this repository. |

> **Why not Google Gemini's free tier?** Google's terms say free-tier prompts may be
> read by people and used to improve their products, and the API may not be used in
> apps likely to be used by under-18s. Many students are under 18 and their work is
> personal data. Use Gemini only on a paid plan.

> **Why not Render's free tier?** It works (see the end of this file), but it sleeps
> after 15 minutes (the next visitor waits about a minute), has 0.1 CPU, and its free
> database is deleted after 30 days. Fine for a demo, not for a school.

---

## 1. Get the free accounts

1. **Groq**: sign up at console.groq.com, then API Keys, Create. Copy the key.
2. **Brevo**: sign up at brevo.com. Go to SMTP & API, SMTP tab. Note the SMTP login
   and create an SMTP key. Under Senders, add and verify the email address the codes
   will come from.
3. **Oracle Cloud**: sign up at cloud.oracle.com/free. Pick a home region close to
   your users (for Nigeria, for example, Johannesburg or a European region). Once in:
   Compute, Instances, Create instance:
   - Image: **Ubuntu 24.04**
   - Shape: **Ampere, VM.Standard.A1.Flex, 2 OCPU, 12 GB** (stay inside the Always Free limit)
   - Add your SSH public key (or let Oracle make one and download it)
   - If it says "out of capacity", try again later or pick another availability domain.
4. In the instance's **Virtual Cloud Network, Security List**, add Ingress rules for
   TCP ports **80** and **443** from `0.0.0.0/0`.

## 2. Let the server read this repository

The repository is private, so the server needs a read-only key:

```bash
ssh ubuntu@YOUR_SERVER_IP
ssh-keygen -t ed25519 -N "" -f ~/.ssh/github_deploy
cat ~/.ssh/github_deploy.pub
```

On GitHub: this repository, Settings, Deploy keys, Add deploy key. Paste it. Leave
"Allow write access" **off**. Then on the server:

```bash
printf 'Host github.com\n  IdentityFile ~/.ssh/github_deploy\n' >> ~/.ssh/config
git clone git@github.com:Kuulbudam/basics.git
cd basics/deploy
```

## 3. Install and start

```bash
bash setup-server.sh you@example.com
```

The first run installs Docker, turns on the firewall and automatic security
updates, switches SSH to keys only, and writes `.env` with strong generated
passwords. Your address is printed (for example `https://129-151-10-20.sslip.io`).
No domain is needed; if you buy one later, see "Your own domain" below.

Now fill in your keys:

```bash
nano .env
```

Set `BASICS_SMTP_USER`, `BASICS_SMTP_PASSWORD`, `BASICS_SMTP_FROM` (the sender you
verified in Brevo) and `BASICS_AI_API_KEY` (Groq). Save, then run the script again:

```bash
bash setup-server.sh you@example.com
```

It builds Basics and starts it. HTTPS is set up automatically within a minute.

**Copy `BACKUP_PASSPHRASE` from `.env` into a password manager now.** Without it,
the backups cannot be opened.

## 4. Create your first school

```bash
sudo docker compose exec web python -m app.cli create-school \
  --name "Victory University" --admin-name "Ada Nwosu" --admin-email ada@victory.edu --type university
```

It prints a temporary password. Sign in with it; you will be asked to choose a new
one. Then add instructors and students under User management.

Never run `seed-demo` on the live server (it refuses in production anyway).

## 5. Automatic updates from GitHub (optional)

Every push to `main` is tested. To have passing changes go live by themselves:

1. On the server: `ssh-keygen -t ed25519 -N "" -f ~/.ssh/actions && cat ~/.ssh/actions.pub >> ~/.ssh/authorized_keys`
2. On GitHub: Settings, Secrets and variables, Actions, New repository secret:
   - `DEPLOY_HOST`: the server IP
   - `DEPLOY_USER`: `ubuntu`
   - `DEPLOY_PATH`: `/home/ubuntu/basics`
   - `DEPLOY_SSH_KEY`: the output of `cat ~/.ssh/actions` (the private key)
3. Settings, Environments, New environment `production`. You can add yourself as a
   required reviewer so every deploy waits for your click.

To update by hand instead: `cd ~/basics/deploy && sudo bash update.sh`

---

## Sharing a server that already runs another site (for example Atelier)

One Oracle Always Free account gets a limited amount of Ampere compute in total,
and an existing site may already use all of it. Basics can then live on the same
server, next to the other site, without touching it. The server's own Caddy serves
both addresses; Basics runs in Docker on `127.0.0.1:8090` (not reachable from outside).

1. Add a DNS **A record** for the Basics address (for example `basics` on
   `atlcandela.name.ng`) pointing at the server's IP.
2. On the server: clone this repository (section 2 above), then
   ```bash
   cd ~/basics/deploy
   bash setup-shared.sh you@example.com basics.atlcandela.name.ng
   nano .env        # your keys (copy them from Render if you are moving)
   bash setup-shared.sh you@example.com basics.atlcandela.name.ng
   ```
   The second run builds Basics, starts it, and adds the address to `/etc/caddy`
   (`/etc/caddy/basics.caddy`, imported at the end of the Caddyfile). The other
   site's settings are left as they are.
3. Moving from Render: run `bash import-from-render.sh '<Render DATABASE_URL>'`
   (next section, step 2 onwards).

If the other site's setup ever rewrites `/etc/caddy/Caddyfile`, Basics stops
answering; `sudo bash update.sh` (or running `setup-shared.sh` again) puts it back.

## Moving from Render to the Oracle server

Everything on Render (schools, accounts, fees, payments, results, Basics and the
uploaded files, which Render kept inside the database) can be copied across.

1. Do sections 1 to 3 above (Oracle server, deploy key, `setup-server.sh` twice).
   In `.env`, copy your keys from Render (Render, your service, Environment):
   `BASICS_BREVO_API_KEY`, `BASICS_SMTP_FROM`, `BASICS_AI_*` (the same AI settings
   you use on Render), `BASICS_BACKUP_AI_*`, `BASICS_PAYSTACK_SECRET_KEY` and
   `BASICS_YOUTUBE_API_KEY`. Then `sudo docker compose up -d`.
2. Copy the data. Get `DATABASE_URL` from Render's Environment page, then:
   ```bash
   cd ~/basics/deploy
   bash import-from-render.sh 'postgresql://...neon.tech/neondb?sslmode=require'
   ```
   It stops Basics, copies everything, starts it again and prints how many schools
   and accounts arrived. Render's database is only read, never changed. Skip
   section 4 (create a school): your schools came across.
3. Point the services at the new address (`BASICS_PUBLIC_URL` in `.env`):
   - **Brevo**: Security, Authorised IPs: add the Oracle server's IP (or switch the
     check off), or sign-in emails are refused.
   - **Paystack**: Settings, API Keys & Webhooks: webhook URL
     `https://<your address>/api/school/paystack/webhook`.
4. Sign in on the new address and check a few things. Then, in Render, **Suspend**
   the service so nobody keeps using the old copy (anything done there after the
   import is not copied). Keep Render's database for a week as a fallback, then
   delete it.

Run the import again later with `--replace` at the end to start over from Render's
data (it replaces everything on the Oracle server).

## AI limits (read this)

The server can handle hundreds of students at once. **The free AI quota is the real
limit.** Groq's free plan allows roughly 1,000 requests a day per model (check your
limits at console.groq.com/settings/limits). What uses it:

| Action | AI requests (with `BASICS_STRATEGY=single`) |
|---|---|
| Building Basics for a lesson note | 1, plus 1 per key concept (about 10 to 15) |
| A student opening a concept for the first time | 1 (after that it is reused for everyone in the school) |
| A mastery answer | 1 |
| A submitted test | about 2 per written question |
| A photographed page | 1 more per page |

What Basics does to stretch the quota and stay fast:
- Reasoning models are told to think briefly (`BASICS_AI_REASONING_EFFORT=low`).
- Calls take turns across every model in the list; a model that says "slow down"
  rests while the others answer (`BASICS_AI_SPREAD=1`).
- A lesson is ready once its first 3 concepts are built (`BASICS_NOTE_PREBUILD`);
  the rest are built in the background, or on the spot when a learner taps one.
- Anything already built is stored and reused, across every server process.
- When a model hits its limit, the next model in `BASICS_AI_FALLBACK_MODELS` is
  tried (each has its own quota).
- Background work that hits the limit waits and retries later instead of failing.
- `BASICS_AI_DAILY_LIMIT_SCHOOL` and `_ROGUE` stop one school or one learner from
  using everything.

**Gemini as a backup.** Set `BASICS_BACKUP_AI_API_KEY` (from aistudio.google.com/apikey)
and Gemini answers only when every Groq model is busy; it also backs up the vision
model for photographed scripts. A wrong key or retired model is skipped, never fatal.
On Google's free tier, Google may use and have people review what is sent, and its
terms bar apps likely used by under-18s. Linking a billing account makes it a paid
service where that does not apply.

When a school relies on it daily, move to Groq's paid Developer tier (pay per use,
no monthly fee) or another provider. Only `.env` changes; no code.

Photographed scripts are read by `BASICS_VISION_MODEL`. Groq lists its vision
model as a *preview*, which can be retired at short notice. If uploads start
failing, check console.groq.com/docs/vision and update that one line.

## Your own domain

Point an A record for, say, `basics.yourschool.edu` at the server IP. In `.env` set
`BASICS_DOMAIN`, `BASICS_PUBLIC_URL` (with `https://`) and `BASICS_TRUSTED_HOSTS` to
it, then `sudo docker compose up -d`. Caddy gets the new certificate itself.

## No card: Render + Neon

Render's free web service and Neon's free PostgreSQL need no card. The limits:
the app sleeps after 15 minutes without visitors (an uptime ping every 5 minutes
keeps it awake), it has a small CPU (sign-ins take about a second), and the
database holds 1 GB (uploaded photos are kept 120 days). Render's free plan
blocks email ports, so email goes through Brevo's HTTPS API instead of SMTP.

`render.yaml` in this repository sets everything up. Step by step: see the
instructions Claude gave in chat, or in short:

1. neon.tech: create project `basics`, region AWS Europe (Frankfurt). Copy the
   connection string with **connection pooling off**.
2. Brevo: SMTP & API, API Keys tab, generate an API key.
3. render.com: sign in with GitHub, New, Blueprint, choose this repository, fill in
   the five secrets it asks for.
4. Create the first school: in Render, Environment, add `BASICS_FIRST_SCHOOL_NAME`,
   `BASICS_FIRST_ADMIN_NAME` and `BASICS_FIRST_ADMIN_EMAIL` (and `BASICS_FIRST_SCHOOL_TYPE`
   set to `university` for a university; leave it out for a secondary school), then save. On restart the
   school is created and the admin is emailed a link to set their password. (Missed
   it? Use "Forgot your password?" on the sign-in screen.)
   To start again from nothing (every account, school and file erased), set
   `BASICS_RESET_ALL_DATA` to any new word, such as `wipe-2026-12-08`, and save. The data is
   erased once on the next start, then the first school above is created again. The same
   word never erases twice, so it is safe to leave it set; change it only to wipe again.
   Paystack: set `BASICS_PAYSTACK_SECRET_KEY` (an `sk_test_…` key while testing) and add
   `https://<your-service>.onrender.com/api/school/paystack/webhook` as the webhook URL in
   Paystack's settings. Students and parents can then pay fees in the app.
5. uptimerobot.com: monitor `https://<your-service>.onrender.com/health` every 5 minutes.
