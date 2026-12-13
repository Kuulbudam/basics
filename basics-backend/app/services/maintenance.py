"""Housekeeping that keeps the database small and the queue healthy.

Runs every minute in each worker, but the work itself happens at most once per
window across all processes (a row in rate_limits acts as the lock)."""

import logging
from datetime import timedelta

from app.core.config import get_settings
from app.core.db import Database, iso, now
from app.services import jobs, storage

logger = logging.getLogger("basics.maintenance")

WINDOW_MINUTES = 5


def _take_turn(db: Database) -> bool:
    stamp = now()
    window = stamp.replace(minute=stamp.minute - stamp.minute % WINDOW_MINUTES, second=0, microsecond=0)
    with db.tx() as c:
        taken = c.execute(
            "INSERT INTO rate_limits (bucket, window_start, hits, expires_at) VALUES (?, ?, 1, ?) "
            "ON CONFLICT (bucket, window_start) DO NOTHING",
            ("maintenance", iso(window), iso(window + timedelta(days=1))),
        )
    return taken == 1


def run(db: Database, force: bool = False) -> dict:
    if not force and not _take_turn(db):
        return {}

    settings = get_settings()
    stamp = iso()
    out: dict[str, int] = {}

    out["requeued_jobs"] = jobs.requeue_expired(db)

    with db.tx() as c:
        out["sessions"] = c.execute("DELETE FROM sessions WHERE expires_at < ?", (stamp,))
        out["challenges"] = c.execute(
            "DELETE FROM login_challenges WHERE expires_at < ?", (iso(now() - timedelta(days=1)),))
        out["rate_limits"] = c.execute("DELETE FROM rate_limits WHERE expires_at < ?", (stamp,))
        out["resets"] = c.execute(
            "DELETE FROM password_resets WHERE expires_at < ?", (iso(now() - timedelta(days=1)),))
        out["devices"] = c.execute("DELETE FROM trusted_devices WHERE expires_at < ?", (stamp,))
        out["old_jobs"] = c.execute(
            "DELETE FROM jobs WHERE status IN ('done', 'failed') AND updated_at < ?",
            (iso(now() - timedelta(days=14)),))
        out["ai_usage"] = c.execute(
            "DELETE FROM ai_usage WHERE day < ?", ((now() - timedelta(days=60)).strftime("%Y-%m-%d"),))
        out["audit"] = c.execute(
            "DELETE FROM audit_log WHERE created_at < ?", (iso(now() - timedelta(days=400)),))

    # Work marked "processing" whose job vanished (for example a crash between
    # saving the status and queueing the job) is queued again.
    out["orphans"] = _requeue_orphans(db)

    if settings.upload_retention_days > 0:
        out["files"] = storage.delete_older_than(db, settings.upload_retention_days)

    changed = {k: v for k, v in out.items() if v}
    if changed:
        logger.info("housekeeping: %s", changed)
    return out


def _requeue_orphans(db: Database) -> int:
    cutoff = iso(now() - timedelta(minutes=10))
    count = 0
    subs = db.query(
        "SELECT s.id, s.organization_id FROM submissions s WHERE s.status = 'processing' AND s.submitted_at < ? "
        "AND NOT EXISTS (SELECT 1 FROM jobs j WHERE j.kind = 'submission' AND j.ref_id = s.id "
        "AND j.status IN ('queued', 'running'))",
        (cutoff,),
    )
    for s in subs:
        jobs.enqueue(db, "submission", s["id"], org_id=s["organization_id"], max_attempts=12)
        count += 1

    notes = db.query(
        "SELECT n.id, n.organization_id FROM notes n WHERE n.basics_status = 'processing' AND n.updated_at < ? "
        "AND NOT EXISTS (SELECT 1 FROM jobs j WHERE j.kind = 'note_basics' AND j.ref_id = n.id "
        "AND j.status IN ('queued', 'running'))",
        (cutoff,),
    )
    for n in notes:
        jobs.enqueue(db, "note_basics", n["id"], org_id=n["organization_id"], max_attempts=12)
        count += 1
    return count
