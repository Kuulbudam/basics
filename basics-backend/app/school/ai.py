"""AI writing for the school office: briefings, report card comments, fee
reminders and the parent assistant. The AI only drafts and summarises from
the school's own figures; a person reads, edits and decides. Without a real
AI provider (or when it fails) each feature falls back to a plain template,
so nothing breaks."""

from __future__ import annotations

import logging

from app.core import ratelimit
from app.core.context import Ctx
from app.core.db import Database
from app.engine import get_engine
from app.engine.providers import LLMRequest

logger = logging.getLogger("basics.school.ai")

SYSTEM = ("You write for staff and parents of a Nigerian school. Use plain, warm, professional English. "
          "Use only the facts given; never invent numbers, names or events. No markdown headings.")


def available() -> bool:
    return get_engine().settings.provider != "mock"


def write(db: Database, ctx: Ctx, task: str, prompt: str, fallback: str, max_tokens: int = 500) -> tuple[str, bool]:
    """Return (text, written_by_ai)."""
    if not available():
        return fallback, False
    try:
        ratelimit.spend_ai(db, ctx.org_id, ctx.user_id, 1)
        raw = get_engine().provider.complete(LLMRequest(task=f"school_{task}", system=SYSTEM, user=prompt,
                                                        payload={}, max_tokens=max_tokens, temperature=0.3))
        out = (raw or "").strip().strip('"').strip()
        return (out, True) if out else (fallback, False)
    except Exception as exc:  # the template is always good enough to carry on
        logger.info("school AI %s fell back: %s", task, exc)
        return fallback, False
