"""Abuse protection.

Two layers:
  * hit(): fixed-window counters kept in the database, so the limits hold across
    every server process. Used on the endpoints worth attacking (sign-in, codes,
    sign-up, password reset, joining courses, AI actions, uploads).
  * GlobalLimiter: a cheap in-memory token bucket per client IP, per process,
    applied to every request so one client cannot flood the server.

And a daily AI budget per school / per independent learner, because the AI
provider's free quota is the scarcest resource in the system."""

import math
import threading
import time
from collections import OrderedDict
from datetime import datetime, timedelta, timezone

from app.core.config import get_settings
from app.core.db import Database, iso
from app.core.errors import AppError


class RateLimited(AppError):
    def __init__(self, detail: str, retry_after: int):
        super().__init__(429, detail)
        self.retry_after = retry_after


def _window(seconds: int) -> tuple[datetime, datetime]:
    stamp = datetime.now(timezone.utc)
    start = datetime.fromtimestamp(math.floor(stamp.timestamp() / seconds) * seconds, tz=timezone.utc)
    return start, start + timedelta(seconds=seconds)


def hit(
    db: Database,
    bucket: str,
    limit: int,
    per_seconds: int,
    message: str = "Too many attempts. Please wait a little and try again.",
) -> None:
    """Count one hit on `bucket`; raise 429 when the window's limit is passed."""
    if not get_settings().rate_limit_enabled:
        return

    start, end = _window(per_seconds)
    with db.tx() as c:
        c.execute(
            "INSERT INTO rate_limits (bucket, window_start, hits, expires_at) VALUES (?, ?, 1, ?) "
            "ON CONFLICT (bucket, window_start) DO UPDATE SET hits = rate_limits.hits + 1",
            (bucket, iso(start), iso(end + timedelta(seconds=60))),
        )
        hits = c.scalar(
            "SELECT hits FROM rate_limits WHERE bucket = ? AND window_start = ?", (bucket, iso(start))
        )

    if hits > limit:
        retry = max(1, int((end - datetime.now(timezone.utc)).total_seconds()))
        raise RateLimited(message, retry)


def hits(db: Database, bucket: str, per_seconds: int) -> int:
    start, _ = _window(per_seconds)
    return db.scalar(
        "SELECT hits FROM rate_limits WHERE bucket = ? AND window_start = ?", (bucket, iso(start))
    ) or 0


# ----------------------------------------------------------------------
# AI budget
# ----------------------------------------------------------------------

def ai_scope(org_id: str | None, user_id: str) -> tuple[str, int]:
    settings = get_settings()
    if org_id:
        return f"org:{org_id}", settings.ai_daily_limit_school
    return f"user:{user_id}", settings.ai_daily_limit_rogue


def spend_ai(db: Database, org_id: str | None, user_id: str, calls: int = 1) -> None:
    """Reserve AI actions for today, or refuse with 429 when the budget is used up."""
    scope, limit = ai_scope(org_id, user_id)
    if limit <= 0 or not get_settings().rate_limit_enabled:
        return

    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with db.tx() as c:
        used = c.scalar("SELECT calls FROM ai_usage WHERE scope = ? AND day = ?", (scope, day)) or 0
        if used + calls > limit:
            who = "Your school" if org_id else "Your account"
            raise RateLimited(
                f"{who} has used today's AI allowance. It resets at midnight (UTC).",
                _seconds_to_midnight(),
            )
        c.execute(
            "INSERT INTO ai_usage (scope, day, calls) VALUES (?, ?, ?) "
            "ON CONFLICT (scope, day) DO UPDATE SET calls = ai_usage.calls + ?",
            (scope, day, calls, calls),
        )


def record_ai(db: Database, org_id: str | None, user_id: str, calls: int) -> None:
    """Count AI work already done by a background job (never refuses)."""
    if calls <= 0:
        return
    scope, _ = ai_scope(org_id, user_id)
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    db.execute(
        "INSERT INTO ai_usage (scope, day, calls) VALUES (?, ?, ?) "
        "ON CONFLICT (scope, day) DO UPDATE SET calls = ai_usage.calls + ?",
        (scope, day, calls, calls),
    )


def ai_used_today(db: Database, org_id: str | None, user_id: str) -> dict:
    scope, limit = ai_scope(org_id, user_id)
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    used = db.scalar("SELECT calls FROM ai_usage WHERE scope = ? AND day = ?", (scope, day)) or 0
    return {"used": used, "limit": limit}


def _seconds_to_midnight() -> int:
    stamp = datetime.now(timezone.utc)
    tomorrow = (stamp + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return int((tomorrow - stamp).total_seconds())


# ----------------------------------------------------------------------
# Per-process flood guard
# ----------------------------------------------------------------------

class GlobalLimiter:
    """Token bucket per key. Bounded memory (least recently seen keys are dropped)."""

    def __init__(self, per_minute: int, burst: int | None = None, max_keys: int = 50000):
        self.rate = per_minute / 60.0
        self.burst = burst or max(10, per_minute // 4)
        self.max_keys = max_keys
        self._buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        if self.rate <= 0:
            return True
        stamp = time.monotonic()
        with self._lock:
            tokens, last = self._buckets.get(key, (float(self.burst), stamp))
            tokens = min(float(self.burst), tokens + (stamp - last) * self.rate)
            allowed = tokens >= 1
            if allowed:
                tokens -= 1
            self._buckets[key] = (tokens, stamp)
            self._buckets.move_to_end(key)
            while len(self._buckets) > self.max_keys:
                self._buckets.popitem(last=False)
            return allowed
