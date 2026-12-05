"""Create the first school on a brand-new server, without a command line.

Hosts such as Render's free plan have no shell. Set these environment variables:

    BASICS_FIRST_SCHOOL_NAME    Victory University
    BASICS_FIRST_ADMIN_NAME     Ada Nwosu
    BASICS_FIRST_ADMIN_EMAIL    ada@victory.edu
    BASICS_FIRST_SCHOOL_TYPE    university    (or secondary, the default)

On start-up, if the database has no school yet, the school and its admin are
created and the admin is emailed a link to choose their password. No password is
ever shown or logged. If the email is missed, "Forgot your password?" on the
sign-in screen sends a new link. Once any school exists this does nothing, so
the variables can stay set (or be removed)."""

import logging
import os

from app.core.config import get_settings
from app.core.db import Database
from app.core.errors import AppError

logger = logging.getLogger("basics.first_run")


def create_first_school(db: Database) -> bool:
    name = os.getenv("BASICS_FIRST_SCHOOL_NAME", "").strip()
    admin_name = os.getenv("BASICS_FIRST_ADMIN_NAME", "").strip()
    admin_email = os.getenv("BASICS_FIRST_ADMIN_EMAIL", "").strip()

    if not (name and admin_name and admin_email):
        return False
    if db.scalar("SELECT COUNT(*) FROM organizations"):
        logger.warning("first school skipped: a school already exists, so BASICS_FIRST_SCHOOL_* is ignored. "
                       "Use 'Forgot your password?' with the existing admin email.")
        return False

    from app.services import auth, orgs

    try:
        kind = os.getenv("BASICS_FIRST_SCHOOL_TYPE", "secondary").strip().lower()
        result = orgs.create_school(db, name=name, admin_name=admin_name, admin_email=admin_email,
                                    institution="university" if kind.startswith("uni") else "secondary")
    except AppError as exc:
        # Another process got there first, or the email is already used.
        logger.warning("first school not created: %s", exc.detail)
        return False

    auth.request_password_reset(db, result["admin_email"], get_settings())
    masked = auth._mask(result["admin_email"])
    logger.warning("First school %r created. A link to set the admin password was emailed to %s.", name, masked)
    return True
