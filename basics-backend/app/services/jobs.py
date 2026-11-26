"""Durable background jobs (diagnosing submissions, generating Basics).

Jobs live in the `jobs` table, so nothing is lost when the server restarts, and
several server processes (or a separate `python -m app.worker`) can share the
work safely: on PostgreSQL each job is claimed with FOR UPDATE SKIP LOCKED, on
SQLite inside a write transaction.

A job that fails for a temporary reason (the AI service is busy, a network
hiccup) is retried with a growing delay. A job that keeps failing, or fails for
a permanent reason, calls its handler's `fail` so the screen shows a Retry
button.

Tests call set_inline(True): jobs then run immediately in the calling thread."""

import logging
import os
import socket
import threading
import time
from dataclasses import dataclass
from typing import Callable

from app.core.db import Database, in_seconds, iso, new_id

logger = logging.getLogger("basics.jobs")

LEASE_SECONDS = int(os.getenv("BASICS_JOB_LEASE_SECONDS", "1800"))
# How often an idle worker checks the queue. New work in the same process wakes it at
# once, so a long value is fine with one process; it lets a free database sleep.
POLL_SECONDS = float(os.getenv("BASICS_JOB_POLL_SECONDS", "2"))
HOUSEKEEPING_SECONDS = float(os.getenv("BASICS_HOUSEKEEPING_SECONDS", "60"))
BACKOFF = [20, 60, 180, 600, 1800, 3600]


class RetryLater(Exception):
    """Raise from a job handler for a temporary problem: the job runs again later."""

    def __init__(self, message: str, delay: float | None = None):
        super().__init__(message)
        self.delay = delay


@dataclass
class Handler:
    run: Callable[[Database, str], None]
    fail: Callable[[Database, str, str], None]


HANDLERS: dict[str, Handler] = {}

_inline = False
_wake = threading.Event()


def register(kind: str, run, fail) -> None:
    HANDLERS[kind] = Handler(run=run, fail=fail)


def set_inline(value: bool) -> None:
    """Run jobs immediately in the calling thread. Used by tests."""
    global _inline
    _inline = value


def is_inline() -> bool:
    return _inline


# ----------------------------------------------------------------------
# Enqueue
# ----------------------------------------------------------------------

def enqueue(
    db: Database,
    kind: str,
    ref_id: str,
    *,
    org_id: str | None = None,
    delay: float = 0,
    max_attempts: int = 5,
) -> str | None:
    """Add a job unless the same work is already waiting. Returns the job id."""
    if kind not in HANDLERS:
        from app.services import register_jobs

        register_jobs()
    if kind not in HANDLERS:
        raise ValueError(f"Unknown job kind {kind!r}")

    job_id = new_id()
    with db.tx() as c:
        existing = c.one(
            "SELECT id FROM jobs WHERE kind = ? AND ref_id = ? AND status IN ('queued', 'running')",
            (kind, ref_id),
        )
        if existing:
            return existing["id"]
        c.execute(
            "INSERT INTO jobs (id, kind, ref_id, organization_id, status, attempts, max_attempts, "
            "run_after, created_at, updated_at) VALUES (?, ?, ?, ?, 'queued', 0, ?, ?, ?, ?)",
            (job_id, kind, ref_id, org_id, max_attempts, in_seconds(delay), iso(), iso()),
        )

    if _inline:
        while run_one(db, "inline"):
            pass
    else:
        _wake.set()
    return job_id


# ----------------------------------------------------------------------
# Claim and run
# ----------------------------------------------------------------------

def _claim(db: Database, worker_id: str) -> dict | None:
    stamp = iso()

    with db.tx() as c:
        if db.kind == "postgres":  # pragma: no cover - exercised against PostgreSQL
            return c.one(
                "UPDATE jobs SET status = 'running', locked_by = ?, locked_until = ?, "
                "attempts = attempts + 1, updated_at = ? WHERE id = ("
                "SELECT id FROM jobs WHERE status = 'queued' AND run_after <= ? "
                "ORDER BY run_after, created_at LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING *",
                (worker_id, in_seconds(LEASE_SECONDS), stamp, stamp),
            )

        row = c.one(
            "SELECT * FROM jobs WHERE status = 'queued' AND run_after <= ? "
            "ORDER BY run_after, created_at LIMIT 1",
            (stamp,),
        )
        if row is None:
            return None
        c.execute(
            "UPDATE jobs SET status = 'running', locked_by = ?, locked_until = ?, "
            "attempts = attempts + 1, updated_at = ? WHERE id = ?",
            (worker_id, in_seconds(LEASE_SECONDS), stamp, row["id"]),
        )
        row["attempts"] += 1
        return row


def _finish(db: Database, job: dict, status: str, error: str | None = None, delay: float = 0) -> None:
    db.execute(
        "UPDATE jobs SET status = ?, last_error = ?, run_after = ?, locked_by = NULL, "
        "locked_until = NULL, updated_at = ? WHERE id = ?",
        (status, (error or None) and error[:1000], in_seconds(delay), iso(), job["id"]),
    )


def run_one(db: Database, worker_id: str) -> bool:
    """Claim and run one job. Returns False when there was nothing to do."""
    job = _claim(db, worker_id)
    if job is None:
        return False

    if job["kind"] not in HANDLERS:
        from app.services import register_jobs

        register_jobs()
    handler = HANDLERS.get(job["kind"])
    if handler is None:
        _finish(db, job, "failed", f"No handler for {job['kind']}")
        return True

    started = time.time()
    try:
        handler.run(db, job["ref_id"])
    except RetryLater as exc:
        if job["attempts"] >= job["max_attempts"] or _inline:
            message = f"{exc} (gave up after {job['attempts']} tries)"
            logger.warning("job %s %s:%s failed for good: %s", job["id"], job["kind"], job["ref_id"], message)
            _finish(db, job, "failed", message)
            _safe_fail(handler, db, job, str(exc))
        else:
            delay = exc.delay or BACKOFF[min(job["attempts"] - 1, len(BACKOFF) - 1)]
            logger.info("job %s %s:%s will retry in %ss: %s", job["id"], job["kind"], job["ref_id"], delay, exc)
            _finish(db, job, "queued", str(exc), delay=delay)
        return True
    except Exception as exc:  # a job must never take the worker down
        logger.exception("job %s %s:%s failed", job["id"], job["kind"], job["ref_id"])
        _finish(db, job, "failed", str(getattr(exc, "detail", exc)))
        _safe_fail(handler, db, job, str(getattr(exc, "detail", exc)))
        return True

    logger.info("job %s %s:%s done in %.1fs", job["id"], job["kind"], job["ref_id"], time.time() - started)
    _finish(db, job, "done")
    return True


def _safe_fail(handler: Handler, db: Database, job: dict, message: str) -> None:
    try:
        handler.fail(db, job["ref_id"], message)
    except Exception:
        logger.exception("could not record the failure of job %s", job["id"])


def requeue_expired(db: Database) -> int:
    """Jobs whose worker died mid-way go back in the queue."""
    return db.execute(
        "UPDATE jobs SET status = 'queued', locked_by = NULL, locked_until = NULL, updated_at = ? "
        "WHERE status = 'running' AND locked_until < ?",
        (iso(), iso()),
    )


def pending_for(db: Database, kind: str, ref_id: str) -> bool:
    return bool(db.one(
        "SELECT id FROM jobs WHERE kind = ? AND ref_id = ? AND status IN ('queued', 'running')",
        (kind, ref_id),
    ))


# ----------------------------------------------------------------------
# The worker
# ----------------------------------------------------------------------

class Worker:
    """Polls the jobs table with a few threads. Also runs housekeeping."""

    def __init__(self, db: Database, threads: int = 2, poll_seconds: float | None = None):
        self.db = db
        self.threads = threads
        self.poll = poll_seconds or POLL_SECONDS
        self.stop = threading.Event()
        self.ident = f"{socket.gethostname()}:{os.getpid()}"
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        for n in range(self.threads):
            t = threading.Thread(target=self._loop, args=(f"{self.ident}:{n}",), name=f"basics-worker-{n}", daemon=True)
            t.start()
            self._threads.append(t)
        t = threading.Thread(target=self._housekeeping, name="basics-housekeeping", daemon=True)
        t.start()
        self._threads.append(t)
        logger.info("job worker started with %d thread(s)", self.threads)

    def shutdown(self, timeout: float = 10) -> None:
        self.stop.set()
        _wake.set()
        for t in self._threads:
            t.join(timeout=timeout)

    def _loop(self, worker_id: str) -> None:
        idle = self.poll
        while not self.stop.is_set():
            try:
                if run_one(self.db, worker_id):
                    idle = self.poll
                    continue
            except Exception:
                logger.exception("worker loop error (database unavailable?)")
                idle = min(idle * 2, max(30, self.poll))
            if _wake.wait(timeout=self._until_next(idle)):
                _wake.clear()

    def _until_next(self, idle: float) -> float:
        """Sleep until the next delayed job is due, but never longer than `idle`."""
        try:
            due = self.db.scalar("SELECT MIN(run_after) FROM jobs WHERE status = 'queued'")
        except Exception:
            return idle
        if not due:
            return idle
        from datetime import datetime, timezone

        wait = (datetime.strptime(due, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                - datetime.now(timezone.utc)).total_seconds()
        return max(1.0, min(idle, wait + 1))

    def _housekeeping(self) -> None:
        from app.services import maintenance

        while not self.stop.wait(timeout=HOUSEKEEPING_SECONDS):
            try:
                maintenance.run(self.db)
            except Exception:
                logger.exception("housekeeping failed")
