import pytest

from app.core import security
from app.core.config import AppSettings, set_settings
from app.core.db import iso
from app.core.errors import AppError
from app.services import auth

from tests.helpers import PASSWORD, ctx_of, fresh, make_rogue, make_school, sign_in


def _code_error(call, status):
    with pytest.raises(AppError) as info:
        call()
    assert info.value.status == status, info.value.detail
    return info.value


def test_passwords_are_hashed_and_verified():
    stored = security.hash_password("s3cret-pass")
    assert stored.startswith("scrypt$") and "s3cret" not in stored
    assert security.verify_password("s3cret-pass", stored)
    assert not security.verify_password("S3cret-pass", stored)
    assert not security.verify_password("x", "garbage")


def test_two_step_sign_in_returns_a_working_session():
    db = fresh()
    make_school(db, "Alpha School", "alpha")

    step = auth.login(db, "ann@alpha.edu", PASSWORD, "student")

    assert step["needs_code"] and len(step["dev_code"]) == 5 and "token" not in step
    assert step["email_hint"].startswith("an") and "@alpha.edu" in step["email_hint"]

    session = auth.verify_code(db, step["challenge_id"], step["dev_code"])
    ctx = auth.authenticate(db, session["token"])

    assert ctx.role == "student" and ctx.org_id and session["user"]["organization"]["name"] == "Alpha School"
    assert session["user"]["role_label"] == "Student"

    # the code is single use
    _code_error(lambda: auth.verify_code(db, step["challenge_id"], step["dev_code"]), 401)

    auth.logout(db, session["token"])
    assert auth.authenticate(db, session["token"]) is None


def test_dev_code_is_only_returned_in_dev_mode():
    db = fresh()
    make_school(db, "Alpha School", "alpha")
    set_settings(AppSettings(database_url=db.url, dev_mode=False))

    step = auth.login(db, "ann@alpha.edu", PASSWORD, "student")

    assert "dev_code" not in step and step["needs_code"]


def test_codes_can_be_switched_off():
    db = fresh(email_code_required=False)
    make_school(db, "Alpha School", "alpha")

    assert "token" in auth.login(db, "ann@alpha.edu", PASSWORD)


def test_wrong_password_unknown_email_and_wrong_account_type():
    db = fresh()
    make_school(db, "Alpha School", "alpha")

    a = _code_error(lambda: auth.login(db, "ann@alpha.edu", "nope-nope-1"), 401)
    b = _code_error(lambda: auth.login(db, "ghost@alpha.edu", PASSWORD), 401)
    assert a.detail == b.detail                      # no hint about which accounts exist

    e = _code_error(lambda: auth.login(db, "ann@alpha.edu", PASSWORD, "admin"), 403)
    assert "Student account" in e.detail


def test_lockout_after_repeated_failures_and_reset_on_success():
    db = fresh(max_failed_logins=3)
    make_school(db, "Alpha School", "alpha")

    for _ in range(3):
        _code_error(lambda: auth.login(db, "ann@alpha.edu", "wrong-wrong-1"), 401)

    _code_error(lambda: auth.login(db, "ann@alpha.edu", PASSWORD), 429)   # locked, even with the right password

    db.execute("UPDATE users SET locked_until = ? WHERE email = ?", (iso(), "ann@alpha.edu"))
    assert auth.login(db, "ann@alpha.edu", PASSWORD)["needs_code"]


def test_wrong_codes_are_limited_and_expired_codes_fail():
    db = fresh()
    make_school(db, "Alpha School", "alpha")
    step = auth.login(db, "ann@alpha.edu", PASSWORD)

    for _ in range(5):
        _code_error(lambda: auth.verify_code(db, step["challenge_id"], "00000" if step["dev_code"] != "00000" else "11111"), 401)
    _code_error(lambda: auth.verify_code(db, step["challenge_id"], step["dev_code"]), 401)   # burnt out

    step = auth.login(db, "ann@alpha.edu", PASSWORD)
    db.execute("UPDATE login_challenges SET expires_at = '2000-01-01T00:00:00Z' WHERE id = ?", (step["challenge_id"],))
    _code_error(lambda: auth.verify_code(db, step["challenge_id"], step["dev_code"]), 401)


def test_disabled_users_cannot_sign_in_and_lose_their_sessions():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")
    session = sign_in(db, "ann@alpha.edu")

    from app.services import people

    people.set_status(db, w["admin"], w["ann"].user_id, "Disabled")

    assert auth.authenticate(db, session["token"]) is None
    _code_error(lambda: auth.login(db, "ann@alpha.edu", PASSWORD), 403)


def test_sessions_expire():
    db = fresh()
    make_school(db, "Alpha School", "alpha")
    session = sign_in(db, "ann@alpha.edu")

    db.execute("UPDATE sessions SET expires_at = '2000-01-01T00:00:00Z'")

    assert auth.authenticate(db, session["token"]) is None


def test_rogue_learners_can_sign_up_and_school_accounts_cannot():
    db = fresh()

    step = auth.signup_rogue(db, "Ola Learner", "ola@example.com", "a-fine-password")
    session = auth.verify_code(db, step["challenge_id"], step["dev_code"])

    assert session["user"]["role"] == "rogue" and session["user"]["organization"] is None
    _code_error(lambda: auth.signup_rogue(db, "Ola Two", "ola@example.com", "a-fine-password"), 409)
    _code_error(lambda: auth.signup_rogue(db, "Weak", "weak@example.com", "short"), 400)
    _code_error(lambda: auth.signup_rogue(db, "Bad", "not-an-email", "a-fine-password"), 400)

    set_settings(AppSettings(database_url=db.url, allow_signup=False))
    _code_error(lambda: auth.signup_rogue(db, "Late", "late@example.com", "a-fine-password"), 403)


def test_the_database_itself_refuses_a_rogue_with_a_school_and_a_student_without_one():
    db = fresh()
    w = make_school(db, "Alpha School", "alpha")

    for role, org in (("rogue", w["org"]), ("student", None)):
        with pytest.raises(Exception):
            db.execute(
                "INSERT INTO users (id, organization_id, role, name, email, password_hash, created_at) "
                "VALUES ('x', ?, ?, 'X', 'x@x.com', 'h', ?)", (org, role, iso()))


def test_changing_password_signs_out_other_devices():
    db = fresh()
    make_school(db, "Alpha School", "alpha")
    one, two = sign_in(db, "ann@alpha.edu"), sign_in(db, "ann@alpha.edu")
    ctx = auth.authenticate(db, one["token"])

    _code_error(lambda: auth.change_password(db, ctx, "wrong-old-pass", "brand-new-pass-1"), 401)
    _code_error(lambda: auth.change_password(db, ctx, PASSWORD, "short"), 400)
    auth.change_password(db, ctx, PASSWORD, "brand-new-pass-1")

    assert auth.authenticate(db, two["token"]) is None
    assert sign_in(db, "ann@alpha.edu", "brand-new-pass-1")["token"]
