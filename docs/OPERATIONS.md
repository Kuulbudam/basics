# Running Basics day to day

All commands run on the server in `~/basics/deploy`.

## Is it healthy?

```bash
sudo docker compose ps                     # every service should be "running" / "healthy"
curl -s https://YOUR_ADDRESS/ready         # {"status":"ok"} means the app and the database answer
sudo docker compose logs --tail=100 web    # recent requests and errors (one JSON line each)
sudo docker compose logs --tail=100 worker # background jobs (Basics building, scripts being read)
```

Free uptime alerts: add `https://YOUR_ADDRESS/ready` to UptimeRobot (uptimerobot.com,
free, checks every 5 minutes and emails you if it goes down).

## Backups

A backup of the whole database is written every night to `deploy/backups/`,
encrypted with `BACKUP_PASSPHRASE`, and kept for 14 days.

**They are on the same server.** If the server is lost, so are they. Once a week,
copy the newest one to your own computer:

```bash
scp ubuntu@YOUR_SERVER_IP:basics/deploy/backups/$(ssh ubuntu@YOUR_SERVER_IP 'ls -t basics/deploy/backups | head -1') .
```

Restore (this replaces everything in the database):

```bash
openssl enc -d -aes-256-cbc -pbkdf2 -in backups/basics-YYYY-MM-DD.sql.gz.enc -pass env:BACKUP_PASSPHRASE \
  | gunzip | sudo docker compose exec -T db psql -U basics -d basics
```

Test a restore once, on a copy, before you need it.

Uploaded script photos live in the `uploads` Docker volume. They are deleted
automatically after `BASICS_UPLOAD_RETENTION_DAYS` (the diagnosis stays).

## Common tasks

```bash
# someone forgot their password and email does not reach them
sudo docker compose exec web python -m app.cli reset-password --email them@school.edu

# a new school
sudo docker compose exec web python -m app.cli create-school --name "..." --admin-name "..." --admin-email ...

# settings changed in .env
sudo docker compose up -d

# check the settings in use (also lists anything unsafe)
sudo docker compose exec web python -m app.cli check
```

## When something is wrong

| What you see | What to do |
|---|---|
| "Too many attempts" | Rate limits working. Wait (the message says how long). |
| "today's AI allowance" | The daily AI limit for that school or learner. It resets at midnight UTC. Raise `BASICS_AI_DAILY_LIMIT_*` if the provider quota allows. |
| Basics stay on "Building..." | `docker compose logs worker`. Usually the AI quota: jobs retry by themselves for up to about an hour. |
| Sign-in codes not arriving | Check the Brevo dashboard (daily limit 300, sender verified?), then `docker compose logs web \| grep email`. |
| The site will not start | `docker compose logs web`. In production it refuses to start with unsafe settings and says which. |
| Disk filling up | `df -h`, then `sudo docker system prune -f`. |
