"""Sign-in, sign-up, sessions and passwords."""

import logging

from app.core import security
from app.core.config import AppSettings, get_settings
from app.core.context import Ctx
from datetime import timedelta

from app.core.db import (
    Database, clean_email, in_hours, in_minutes, iso, new_id, now,
)
from app.core.errors import AppError, bad_request, conflict, forbidden, unauthorized
from app.core.mailer import MailError, send_email

logger = logging.getLogger("basics.auth")

ACCOUNT_TYPES = ("student", "instructor", "admin", "rogue", "staff", "parent")
ROLE_LABEL = {
    "student": "Student", "instructor": "Instructor",
    "admin": "Admin", "rogue": "Rogue learner",
    "staff": "Staff", "parent": "Parent",
}


# ----------------------------------------------------------------------
# Audit
# ----------------------------------------------------------------------

def audit(conn, org_id, user_id, action: str, detail: str = "") -> None:
    conn.execute(
        "INSERT INTO audit_log (id, organization_id, user_id, action, detail, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (new_id(), org_id, user_id, action, detail[:500], iso()),
    )


# ----------------------------------------------------------------------
# Password rules
# ----------------------------------------------------------------------

def check_password_rules(password: str, settings: AppSettings, *personal: str) -> None:
    if len(password or "") < settings.password_min_length:
        raise bad_request(
            f"Use a password of at least {settings.password_min_length} characters."
        )
    if len(password) > 200:
        raise bad_request("That password is too long.")
    if security.is_common_password(password, *personal):
        raise bad_request("That password is too easy to guess. Choose a less common one.")


# ----------------------------------------------------------------------
# User creation (used by sign-up, admin, CLI and the seeder)
# ----------------------------------------------------------------------

def insert_user(
    conn,
    *,
    org_id: str | None,
    role: str,
    name: str,
    email: str,
    password: str,
    level: str | None = None,
    department: str | None = None,
    matric: str | None = None,
    must_change_password: bool = False,
    status: str = "Active",
) -> str:
    if role not in ACCOUNT_TYPES:
        raise bad_request("Unknown account type.")

    try:
        email = clean_email(email)
    except ValueError as exc:
        raise bad_request(str(exc)) from exc

    name = (name or "").strip()
    if not name:
        raise bad_request("Add a name.")

    if conn.one("SELECT id FROM users WHERE email = ?", (email,)):
        raise conflict("An account with that email already exists.")

    user_id = new_id()
    conn.execute(
        "INSERT INTO users (id, organization_id, role, name, email, password_hash, status, "
        "level, department, matric, must_change_password, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            user_id, org_id, role, name, email, security.hash_password(password),
            status, level, department, matric, 1 if must_change_password else 0, iso(),
        ),
    )
    return user_id


# ----------------------------------------------------------------------
# Sessions
# ----------------------------------------------------------------------

def _public_user(conn, user: dict) -> dict:
    org = None

    if user["organization_id"]:
        row = conn.one(
            "SELECT id, name, slug FROM organizations WHERE id = ?",
            (user["organization_id"],),
        )
        org = row and {"id": row["id"], "name": row["name"], "slug": row["slug"]}

    return {
        "id": user["id"],
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
        "role_label": ROLE_LABEL[user["role"]],
        "level": user["level"],
        "department": user["department"],
        "matric": user["matric"],
        "must_change_password": bool(user["must_change_password"]),
        "organization": org,
    }


def _open_session(conn, settings: AppSettings, user: dict, client: dict | None = None) -> dict:
    token = security.new_token()
    client = client or {}
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, created_at, expires_at, last_seen_at, user_agent, ip) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (security.token_hash(token), user["id"], iso(), in_hours(settings.session_hours), iso(),
         (client.get("user_agent") or "")[:300], (client.get("ip") or "")[:64]),
    )
    conn.execute(
        "UPDATE users SET last_login_at = ?, failed_logins = 0, locked_until = NULL WHERE id = ?",
        (iso(), user["id"]),
    )
    audit(conn, user["organization_id"], user["id"], "login")

    return {"token": token, "user": _public_user(conn, user)}


def authenticate(db: Database, token: str) -> Ctx | None:
    if not token or len(token) > 200:
        return None

    settings = get_settings()
    digest = security.token_hash(token)
    row = db.one(
        "SELECT u.id, u.organization_id, u.role, u.name, u.email, u.status, u.must_change_password, "
        "s.expires_at, s.last_seen_at, o.status AS org_status "
        "FROM sessions s JOIN users u ON u.id = s.user_id "
        "LEFT JOIN organizations o ON o.id = u.organization_id WHERE s.token_hash = ?",
        (digest,),
    )

    stamp = iso()
    if row is None or row["status"] != "Active" or row["expires_at"] < stamp:
        return None
    if row["organization_id"] and row["org_status"] != "active":
        return None

    idle_limit = iso(now() - timedelta(hours=settings.session_idle_hours))
    if settings.session_idle_hours > 0 and row["last_seen_at"] < idle_limit:
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (digest,))
        return None

    # Record activity at most every five minutes (keeps writes off the hot path).
    if row["last_seen_at"] < iso(now() - timedelta(minutes=5)):
        db.execute("UPDATE sessions SET last_seen_at = ? WHERE token_hash = ?", (stamp, digest))

    return Ctx(
        user_id=row["id"], org_id=row["organization_id"], role=row["role"],
        name=row["name"], email=row["email"],
        must_change_password=bool(row["must_change_password"]),
    )


def logout(db: Database, token: str) -> None:
    db.execute("DELETE FROM sessions WHERE token_hash = ?", (security.token_hash(token),))


def me(db: Database, ctx: Ctx) -> dict:
    with db.reader() as c:
        user = c.one("SELECT * FROM users WHERE id = ?", (ctx.user_id,))
        return _public_user(c, user)


# ----------------------------------------------------------------------
# Login
# ----------------------------------------------------------------------

def _locked(user: dict) -> bool:
    return bool(user["locked_until"]) and user["locked_until"] > iso()


def _trusted_device(conn, user_id: str, device_token: str | None) -> bool:
    if not device_token or len(device_token) > 200:
        return False
    row = conn.one(
        "SELECT expires_at FROM trusted_devices WHERE token_hash = ? AND user_id = ?",
        (security.token_hash(device_token), user_id),
    )
    if row is None or row["expires_at"] < iso():
        return False
    conn.execute(
        "UPDATE trusted_devices SET last_used_at = ? WHERE token_hash = ?",
        (iso(), security.token_hash(device_token)),
    )
    return True


def login(
    db: Database,
    email: str,
    password: str,
    account_type: str | None = None,
    settings: AppSettings | None = None,
    *,
    device_token: str | None = None,
    client: dict | None = None,
) -> dict:
    """Step 1. Returns either a session ({token, user}) or, when email codes
    are on, a challenge ({needs_code, challenge_id, ...}). A device that passed
    the emailed code recently (device_token) skips the code."""

    settings = settings or get_settings()

    try:
        email = clean_email(email)
    except ValueError as exc:
        security.dummy_verify(password)
        raise unauthorized("Incorrect email or password.") from exc

    generic = unauthorized("Incorrect email or password.")
    error: AppError | None = None
    challenge_id = code = None

    with db.tx() as c:
        user = c.one("SELECT * FROM users WHERE email = ?", (email,))

        if user is None:
            # Spend the same time as a real check so timing does not reveal accounts.
            security.dummy_verify(password)
            error = generic

        elif _locked(user):
            error = AppError(429, "Too many attempts. Try again in a few minutes.")

        elif not security.verify_password(password or "", user["password_hash"]):
            failures = user["failed_logins"] + 1
            locked_until = (
                in_minutes(settings.lockout_minutes)
                if failures >= settings.max_failed_logins else None
            )
            c.execute(
                "UPDATE users SET failed_logins = ?, locked_until = ? WHERE id = ?",
                (0 if locked_until else failures, locked_until, user["id"]),
            )
            audit(c, user["organization_id"], user["id"], "login_failed", (client or {}).get("ip", ""))
            error = generic   # raised after the transaction so the count is kept

        elif user["status"] != "Active":
            error = forbidden("This account is disabled. Contact your administrator.")

        elif user["organization_id"] and (c.scalar(
                "SELECT status FROM organizations WHERE id = ?", (user["organization_id"],)) != "active"):
            error = forbidden("Your school's account is not active. Contact your administrator.")

        elif account_type and account_type != user["role"]:
            error = forbidden(
                f"This is a {ROLE_LABEL[user['role']]} account. "
                f"Choose '{ROLE_LABEL[user['role']]}' to sign in."
            )

        elif not settings.email_code_required or _trusted_device(c, user["id"], device_token):
            return _open_session(c, settings, user, client)

        else:
            recent = c.scalar(
                "SELECT COUNT(*) FROM login_challenges WHERE user_id = ? AND created_at > ?",
                (user["id"], iso(now() - timedelta(minutes=15))),
            ) or 0
            if recent >= 5:
                error = AppError(429, "Too many codes sent. Wait 15 minutes, then try again.")
            else:
                challenge_id = new_id()
                code = security.new_code()
                # Only the newest code works.
                c.execute(
                    "UPDATE login_challenges SET consumed = 1 WHERE user_id = ? AND consumed = 0",
                    (user["id"],),
                )
                c.execute(
                    "INSERT INTO login_challenges (id, user_id, code_hash, expires_at, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (challenge_id, user["id"], security.code_hash(challenge_id, code),
                     in_minutes(settings.code_ttl_minutes), iso()),
                )

    if error is not None:
        raise error

    try:
        send_email(
            settings, user["email"], "Your Basics sign-in code",
            f"Your Basics sign-in code is {code}.\n\n"
            f"It expires in {settings.code_ttl_minutes} minutes. "
            "If you did not try to sign in, change your password: someone knows it.",
            secret=code,
        )
    except MailError as exc:
        raise AppError(502, "We could not email your code. Try again shortly.") from exc

    result = {
        "needs_code": True,
        "challenge_id": challenge_id,
        "email_hint": _mask(user["email"]),
    }

    if settings.dev_mode:
        result["dev_code"] = code   # shown by the login screen in dev mode only
        logger.warning("DEV sign-in code for %s: %s", user["email"], code)

    return result


def _mask(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:2]}{'*' * max(len(name) - 2, 1)}@{domain}"


def verify_code(
    db: Database,
    challenge_id: str,
    code: str,
    settings: AppSettings | None = None,
    *,
    remember_device: bool = False,
    client: dict | None = None,
) -> dict:
    settings = settings or get_settings()
    bad = unauthorized("That code is not right or has expired.")
    error: AppError | None = None

    if not challenge_id or len(challenge_id) > 64:
        raise bad

    with db.tx() as c:
        challenge = c.one("SELECT * FROM login_challenges WHERE id = ?", (challenge_id,))

        if (
            challenge is None or challenge["consumed"]
            or challenge["expires_at"] < iso() or challenge["attempts"] >= 5
        ):
            error = bad

        elif not security.codes_match(challenge["code_hash"], challenge_id, code or ""):
            c.execute(
                "UPDATE login_challenges SET attempts = attempts + 1 WHERE id = ?",
                (challenge_id,),
            )
            error = bad   # raised after the transaction so the attempt is counted

        else:
            c.execute("UPDATE login_challenges SET consumed = 1 WHERE id = ?", (challenge_id,))
            user = c.one("SELECT * FROM users WHERE id = ?", (challenge["user_id"],))

            if user is None or user["status"] != "Active":
                error = forbidden("This account is disabled. Contact your administrator.")
            else:
                result = _open_session(c, settings, user, client)
                if remember_device and settings.trusted_device_days > 0:
                    device = security.new_token()
                    c.execute(
                        "INSERT INTO trusted_devices (token_hash, user_id, created_at, expires_at, last_used_at) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (security.token_hash(device), user["id"], iso(),
                         in_hours(24 * settings.trusted_device_days), iso()),
                    )
                    result["device_token"] = device
                return result

    raise error


# ----------------------------------------------------------------------
# Sign-up (rogue learners only) and passwords
# ----------------------------------------------------------------------

def signup_rogue(
    db: Database,
    name: str,
    email: str,
    password: str,
    settings: AppSettings | None = None,
    *,
    client: dict | None = None,
) -> dict:
    settings = settings or get_settings()

    if not settings.allow_signup:
        raise forbidden("Sign-up is closed. Ask your school administrator for an account.")

    name = (name or "").strip()
    if not name or len(name) > 120:
        raise bad_request("Add your name (up to 120 characters).")

    check_password_rules(password, settings, email, name)

    with db.tx() as c:
        user_id = insert_user(
            c, org_id=None, role="rogue", name=name, email=email, password=password,
        )
        audit(c, None, user_id, "signup", (client or {}).get("ip", ""))

    return login(db, email, password, "rogue", settings, client=client)


def change_password(
    db: Database, ctx: Ctx, old_password: str, new_password: str,
    settings: AppSettings | None = None,
) -> None:
    settings = settings or get_settings()
    check_password_rules(new_password, settings, ctx.email, ctx.name)

    if old_password == new_password:
        raise bad_request("Choose a new password that is different from the old one.")

    with db.tx() as c:
        user = c.one("SELECT * FROM users WHERE id = ?", (ctx.user_id,))

    if not security.verify_password(old_password or "", user["password_hash"]):
        raise unauthorized("Your current password is not right.")

    new_hash = security.hash_password(new_password)

    with db.tx() as c:
        c.execute(
            "UPDATE users SET password_hash = ?, must_change_password = 0 WHERE id = ?",
            (new_hash, ctx.user_id),
        )
        # Sign out every device, forget remembered devices; the caller opens a new session.
        c.execute("DELETE FROM sessions WHERE user_id = ?", (ctx.user_id,))
        c.execute("DELETE FROM trusted_devices WHERE user_id = ?", (ctx.user_id,))
        audit(c, ctx.org_id, ctx.user_id, "password_changed")


def reopen_session(db: Database, user_id: str, client: dict | None = None) -> dict:
    """A fresh session for someone who just proved who they are (after a password change)."""
    settings = get_settings()
    with db.tx() as c:
        user = c.one("SELECT * FROM users WHERE id = ?", (user_id,))
        return _open_session(c, settings, user, client)


# ----------------------------------------------------------------------
# Forgotten passwords
# ----------------------------------------------------------------------

RESET_MESSAGE = "If an account uses that email, we have sent it a link to choose a new password."


def request_password_reset(db: Database, email: str, settings: AppSettings | None = None) -> dict:
    """Always answers the same way, so it cannot be used to find accounts."""
    settings = settings or get_settings()

    try:
        email = clean_email(email)
    except ValueError:
        return {"message": RESET_MESSAGE}

    token = security.new_token()
    with db.tx() as c:
        user = c.one("SELECT id, email, status, organization_id FROM users WHERE email = ?", (email,))
        if user is None or user["status"] != "Active":
            return {"message": RESET_MESSAGE}
        recent = c.scalar(
            "SELECT COUNT(*) FROM password_resets WHERE user_id = ? AND created_at > ?",
            (user["id"], iso(now() - timedelta(hours=1))),
        ) or 0
        if recent >= 3:
            return {"message": RESET_MESSAGE}
        c.execute("UPDATE password_resets SET used = 1 WHERE user_id = ? AND used = 0", (user["id"],))
        c.execute(
            "INSERT INTO password_resets (id, user_id, token_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?)",
            (new_id(), user["id"], security.token_hash(token), in_minutes(settings.reset_ttl_minutes), iso()),
        )
        audit(c, user["organization_id"], user["id"], "password_reset_requested")

    link = f"{settings.public_url}/app/#reset={token}"
    try:
        send_email(
            settings, user["email"], "Choose a new Basics password",
            "Someone asked to reset the password of your Basics account.\n\n"
            f"To choose a new password, open this link within {settings.reset_ttl_minutes} minutes:\n{link}\n\n"
            "If this was not you, ignore this email. Your password has not changed.",
            secret=token,
        )
    except MailError:
        logger.exception("could not send a password reset email")

    out = {"message": RESET_MESSAGE}
    if settings.dev_mode:
        out["dev_link"] = link
    return out


def reset_password(db: Database, token: str, new_password: str, settings: AppSettings | None = None) -> None:
    settings = settings or get_settings()
    bad = bad_request("That link has expired or was already used. Ask for a new one.")

    if not token or len(token) > 200:
        raise bad

    with db.tx() as c:
        row = c.one(
            "SELECT r.id, r.user_id, r.expires_at, r.used, u.email, u.name, u.organization_id "
            "FROM password_resets r JOIN users u ON u.id = r.user_id WHERE r.token_hash = ?",
            (security.token_hash(token),),
        )
    if row is None or row["used"] or row["expires_at"] < iso():
        raise bad

    check_password_rules(new_password, settings, row["email"], row["name"])
    new_hash = security.hash_password(new_password)

    with db.tx() as c:
        claimed = c.execute(
            "UPDATE password_resets SET used = 1 WHERE id = ? AND used = 0", (row["id"],)
        )
        if claimed != 1:
            raise bad
        c.execute(
            "UPDATE users SET password_hash = ?, must_change_password = 0, failed_logins = 0, "
            "locked_until = NULL WHERE id = ?",
            (new_hash, row["user_id"]),
        )
        c.execute("DELETE FROM sessions WHERE user_id = ?", (row["user_id"],))
        c.execute("DELETE FROM trusted_devices WHERE user_id = ?", (row["user_id"],))
        audit(c, row["organization_id"], row["user_id"], "password_reset")
