"""Schools (tenants). Created by the CLI or by the platform owner, never by the public."""

import re

from app.core import security
from app.core.config import get_settings
from app.core.db import Database, dumps, iso, loads, new_id
from app.core.errors import bad_request, conflict
from app.services.auth import audit, check_password_rules, insert_user


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-") or "school"


def initials(name: str, size: int = 3) -> str:
    """A short upper-case code: initials of the words, or the first letters of the name."""
    words = [w for w in re.split(r"[^A-Za-z]+", name or "") if w]
    letters = "".join(w[0] for w in words).upper()

    if len(letters) >= size:
        return letters[:size]

    flat = "".join(words).upper()
    return (flat + "XXX")[:size]


def create_school(
    db: Database,
    *,
    name: str,
    admin_name: str,
    admin_email: str,
    admin_password: str | None = None,
    licence_limit: int = 2500,
    matric_prefix: str | None = None,
    enforce_password_rules: bool = True,
    institution: str = "secondary",
) -> dict:
    """Create a school and its first administrator.

    Returns {organization_id, admin_id, admin_email, admin_password} where
    admin_password is generated (and must be changed on first sign-in) unless
    one is supplied."""

    name = (name or "").strip()
    if not name or len(name) > 200:
        raise bad_request("Add a school name (up to 200 characters).")

    generated = admin_password is None
    password = admin_password or security.temp_password()

    if not generated and enforce_password_rules:
        check_password_rules(password, get_settings(), admin_email, admin_name)

    org_id = new_id()
    base = slugify(name)

    with db.tx() as c:
        slug, n = base, 1
        while c.one("SELECT id FROM organizations WHERE slug = ?", (slug,)):
            n += 1
            slug = f"{base}-{n}"

        settings = {"matric_prefix": (matric_prefix or initials(name)).upper(),
                    "institution": institution if institution in ("secondary", "university") else "secondary"}
        c.execute(
            "INSERT INTO organizations (id, name, slug, licence_limit, settings_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (org_id, name, slug, licence_limit, dumps(settings), iso()),
        )
        admin_id = insert_user(
            c, org_id=org_id, role="admin", name=admin_name, email=admin_email,
            password=password, must_change_password=generated,
        )
        audit(c, org_id, admin_id, "school_created", name)

    return {
        "organization_id": org_id,
        "slug": slug,
        "admin_id": admin_id,
        "admin_email": admin_email.strip().lower(),
        "admin_password": password,
        "password_was_generated": generated,
    }


def get_org(db: Database, org_id: str) -> dict:
    row = db.one("SELECT * FROM organizations WHERE id = ?", (org_id,))
    if row is None:
        raise bad_request("School not found.")
    row["settings"] = loads(row["settings_json"], {})
    return row


def update_settings(db: Database, org_id: str, *, name: str | None, settings: dict) -> dict:
    with db.tx() as c:
        row = c.one("SELECT * FROM organizations WHERE id = ?", (org_id,))
        merged = {**loads(row["settings_json"], {}), **settings}
        c.execute(
            "UPDATE organizations SET name = ?, settings_json = ? WHERE id = ?",
            ((name or row["name"]).strip(), dumps(merged), org_id),
        )
    return get_org(db, org_id)
