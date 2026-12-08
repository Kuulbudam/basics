"""Erase every account, school and file once, from an environment variable.

Hosts such as Render's free plan have no shell, so a full reset is requested by
setting

    BASICS_RESET_ALL_DATA    erase-2026-12-08     (any value you choose)

On the next start-up every table is emptied (users, schools, notes, uploaded
files, payments, everything) and the value is remembered. The same value never
erases twice, so leaving the variable set is safe; choose a new value to erase
again. Set the BASICS_FIRST_* variables at the same time and the new first school
is created straight after the reset.
"""

import logging
import os

from app.core.db import Database
from app.core.db import iso

logger = logging.getLogger("basics.reset")

KEY = "last_full_reset"


def reset_if_requested(db: Database) -> bool:
    token = os.getenv("BASICS_RESET_ALL_DATA", "").strip()
    if not token:
        return False
    with db.reader() as c:
        done = c.one("SELECT value FROM app_meta WHERE key = ?", (KEY,))
    if done and done["value"] == token:
        return False
    from app.seed import wipe

    wipe(db)
    with db.tx() as c:
        c.execute("DELETE FROM app_meta WHERE key = ?", (KEY,))
        c.execute("INSERT INTO app_meta (key, value, updated_at) VALUES (?, ?, ?)", (KEY, token, iso()))
    logger.warning("FULL RESET done: every account, school and file was erased (BASICS_RESET_ALL_DATA=%r). "
                   "This value will not erase again.", token[:40])
    return True
