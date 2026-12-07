"""The HTTP layer, through a real HTTP client: middleware, cookies, CSRF,
security headers, rate limits and the routes themselves."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app

from tests.helpers import PASSWORD, fresh, image_bytes, make_school

H = {"X-Requested-With": "basics"}


def client_for(**overrides) -> TestClient:
    fresh(**overrides)
    return TestClient(create_app(get_settings()), base_url="http://testserver")


def sign_in(client: TestClient, email: str, password: str = PASSWORD, remember: bool = True) -> dict:
    step = client.post("/api/auth/login", json={"email": email, "password": password}, headers=H)
    assert step.status_code == 200, step.text
    body = step.json()
    if body.get("signed_in"):
        return body
    done = client.post("/api/auth/verify", headers=H, json={
        "challenge_id": body["challenge_id"], "code": body["dev_code"], "remember_device": remember})
    assert done.status_code == 200, done.text
    return done.json()


def test_sessions_live_in_an_httponly_cookie_never_in_the_body():
    with client_for() as client:
        make_school(get_db(), "Alpha School", "alpha")
        result = sign_in(client, "ann@alpha.edu")

        assert "token" not in result and result["signed_in"]
        cookie = client.cookies.get("basics_session")
        assert cookie and len(cookie) > 30
        raw = [h for h in client.post("/api/auth/login", headers=H, json={
            "email": "ann@alpha.edu", "password": PASSWORD}).headers.get_list("set-cookie")]
        assert raw and all("HttpOnly" in h for h in raw)

        assert client.get("/api/me").json()["email"] == "ann@alpha.edu"

        client.post("/api/auth/logout", headers=H)
        assert client.get("/api/me").status_code == 401


def test_missing_or_bad_credentials_are_refused():
    with client_for() as client:
        make_school(get_db(), "Alpha School", "alpha")

        assert client.get("/api/bootstrap").status_code == 401
        for header in ("Token abc", "Bearer nonsense", "Bearer " + "x" * 500):
            assert client.get("/api/me", headers={"Authorization": header}).status_code == 401

        bad = client.post("/api/auth/login", headers=H, json={"email": "ann@alpha.edu", "password": "wrong-password"})
        assert bad.status_code == 401 and bad.json()["detail"] == "Incorrect email or password."
        nobody = client.post("/api/auth/login", headers=H, json={"email": "ghost@alpha.edu", "password": "x"})
        assert nobody.json()["detail"] == bad.json()["detail"]      # no hint that an account exists


def test_state_changing_requests_need_the_csrf_header_and_our_origin():
    with client_for() as client:
        make_school(get_db(), "Alpha School", "alpha")
        sign_in(client, "ann@alpha.edu")

        # A form on another website cannot add our header.
        assert client.post("/api/notifications/read-all").status_code == 403
        # Nor can it pretend to be us.
        evil = client.post("/api/notifications/read-all", headers={**H, "Origin": "https://evil.example"})
        assert evil.status_code == 403
        ok = client.post("/api/notifications/read-all", headers={**H, "Origin": "http://testserver"})
        assert ok.status_code == 200


def test_security_headers_are_on_every_response():
    with client_for() as client:
        api = client.get("/api/health")
        assert api.headers["x-content-type-options"] == "nosniff"
        assert api.headers["x-frame-options"] == "DENY"
        assert api.headers["cache-control"] == "no-store"
        assert api.headers["x-request-id"]

        page = client.get("/app/")
        assert page.status_code == 200
        csp = page.headers["content-security-policy"]
        assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp and "unsafe-eval" not in csp


def test_oversized_bodies_are_refused_before_they_are_read():
    with client_for(max_json_kb=8) as client:
        make_school(get_db(), "Alpha School", "alpha")
        sign_in(client, "ann@alpha.edu")
        big = client.post("/api/courses/join", headers=H, json={"code": "x" * 20000})
        assert big.status_code == 413


def test_validation_limits_and_readable_errors():
    with client_for() as client:
        make_school(get_db(), "Alpha School", "alpha")
        sign_in(client, "teacher@alpha.edu")
        notes = client.get("/api/notes").json()
        r = client.post(f"/api/notes/{notes[0]['id']}/comments", headers=H, json={"body": "x" * 5000})
        assert r.status_code == 422 and "body" in r.json()["detail"]


def test_sign_in_is_rate_limited_per_email():
    with client_for() as client:
        make_school(get_db(), "Alpha School", "alpha")
        codes = []
        for _ in range(12):
            codes.append(client.post("/api/auth/login", headers=H, json={
                "email": "ben@alpha.edu", "password": "not-it"}).status_code)
        assert 429 in codes
        limited = client.post("/api/auth/login", headers=H, json={"email": "ben@alpha.edu", "password": "not-it"})
        assert limited.status_code == 429 and int(limited.headers["retry-after"]) > 0


def test_a_remembered_device_skips_the_emailed_code():
    with client_for() as client:
        make_school(get_db(), "Alpha School", "alpha")
        sign_in(client, "ann@alpha.edu", remember=True)
        client.post("/api/auth/logout", headers=H)

        again = client.post("/api/auth/login", headers=H, json={"email": "ann@alpha.edu", "password": PASSWORD})
        assert again.json().get("signed_in") is True

        # A different browser (no device cookie) still needs the code.
        with TestClient(client.app) as other:
            step = other.post("/api/auth/login", headers=H, json={"email": "ann@alpha.edu", "password": PASSWORD})
            assert step.json()["needs_code"]


def test_forgot_and_reset_password():
    with client_for() as client:
        make_school(get_db(), "Alpha School", "alpha")
        sign_in(client, "ann@alpha.edu")

        same = client.post("/api/auth/forgot", headers=H, json={"email": "nobody@alpha.edu"}).json()
        sent = client.post("/api/auth/forgot", headers=H, json={"email": "ann@alpha.edu"}).json()
        assert same["message"] == sent["message"]
        token = sent["dev_link"].split("#reset=")[1]

        weak = client.post("/api/auth/reset", headers=H, json={"token": token, "new_password": "password123"})
        assert weak.status_code == 400

        ok = client.post("/api/auth/reset", headers=H, json={"token": token, "new_password": "a-new-long-pass-9"})
        assert ok.status_code == 200
        # every session ended, and the link works only once
        assert client.get("/api/me").status_code == 401
        assert client.post("/api/auth/reset", headers=H, json={
            "token": token, "new_password": "another-pass-77"}).status_code == 400
        sign_in(client, "ann@alpha.edu", "a-new-long-pass-9")


def test_people_with_a_temporary_password_must_change_it_first():
    with client_for() as client:
        make_school(get_db(), "Alpha School", "alpha")
        sign_in(client, "admin@alpha.edu")
        made = client.post("/api/people", headers=H, json={
            "name": "Dayo", "email": "dayo@alpha.edu", "level": "100", "department": "Law"}).json()

        with TestClient(client.app) as dayo:
            sign_in(dayo, "dayo@alpha.edu", made["temporary_password"])
            assert dayo.get("/api/bootstrap").status_code == 200       # the app can still load
            assert dayo.get("/api/courses").status_code == 403         # but nothing else works
            changed = dayo.post("/api/auth/change-password", headers=H, json={
                "old_password": made["temporary_password"], "new_password": "dayo-own-pass-42"})
            assert changed.status_code == 200
            assert dayo.get("/api/courses").status_code == 200         # still signed in, new session


def test_a_student_session_through_the_routes():
    with client_for() as client:
        w = make_school(get_db(), "Alpha School", "alpha")
        sign_in(client, "ann@alpha.edu")

        boot = client.get("/api/bootstrap").json()
        assert boot["me"]["role"] == "student" and boot["courses"][0]["code"] == "ANA 101"
        assert client.get("/api/status").json() == {"processing": [], "unread": boot["notifications"] and
                                                    sum(1 for n in boot["notifications"] if n["unread"])}

        note_id = boot["notes"][0]["id"]
        thread = client.post(f"/api/notes/{note_id}/thread", headers=H,
                             json={"concept": "Cranium", "trail": ["Skull"]}).json()
        unit_id = thread["unit"]["unit_id"]
        assert "answer_key" not in str(thread)

        for phase in (1, 2, 3):
            assert client.post(f"/api/basics/units/{unit_id}/phase", headers=H, json={"phase": phase}).status_code == 200

        graded = client.post(f"/api/basics/units/{unit_id}/mastery", headers=H, json={
            "answer": "Curved plates joined together spread the impact force."}).json()
        assert graded["progress"]["phases_done"] == 3 and "grade" in graded

        sub = client.post(f"/api/tests/{boot['tests'][0]['id']}/submit", headers=H,
                          json={"answers": [{"q": 0, "choice": 0}]}).json()
        assert sub["status"] == "Graded"
        again = client.post(f"/api/tests/{boot['tests'][0]['id']}/submit", headers=H,
                            json={"answers": [{"q": 0, "choice": 1}]})
        assert again.status_code == 409


def test_staff_routes_and_the_upload_route():
    with client_for() as client:
        w = make_school(get_db(), "Alpha School", "alpha")
        sign_in(client, "teacher@alpha.edu")

        test = client.post("/api/tests", headers=H, json={
            "course_id": w["course"]["id"], "title": "Written", "status": "Published",
            "questions": [{"t": "Calculation", "q": "A car travels 100 m in 20 s. Calculate its velocity.",
                           "c": [["Answer", "2"]]}]}).json()

        fake = client.post("/api/submissions/upload", headers=H,
                           data={"test_id": test["id"], "student_id": w["ann"].user_id},
                           files=[("files", ("p1.jpg", b"\xff\xd8 not really a jpeg", "image/jpeg"))])
        assert fake.status_code == 400

        sub = client.post("/api/submissions/upload", headers=H,
                          data={"test_id": test["id"], "student_id": w["ann"].user_id},
                          files=[("files", ("p1.jpg", image_bytes(), "image/jpeg"))])
        assert sub.status_code == 200, sub.text
        assert sub.json()["status"] == "Ungraded"

        graded = client.post(f"/api/submissions/{sub.json()['id']}/grade", headers=H,
                             json={"fraction": 0.5, "feedback": "ok"}).json()
        assert graded["status"] == "Graded" and graded["score"] == 1.0

        assert client.post(f"/api/submissions/{sub.json()['id']}/grade", headers=H,
                           json={"fraction": 7}).status_code == 422
        assert client.post("/api/people", headers=H, json={"name": "X", "email": "x@x.com"}).status_code == 403


def test_unexpected_errors_do_not_leak_details(monkeypatch):
    with client_for() as client:
        make_school(get_db(), "Alpha School", "alpha")
        sign_in(client, "ann@alpha.edu")

        from app.services import bootstrap as bootstrap_service

        def broken(*_a, **_k):
            raise RuntimeError("SELECT * FROM secret_table -- internal detail")

        monkeypatch.setattr(bootstrap_service, "bootstrap", broken)
        with TestClient(client.app, raise_server_exceptions=False) as quiet:
            quiet.cookies.update(client.cookies)
            r = quiet.get("/api/bootstrap")
        assert r.status_code == 500 and "secret_table" not in r.text


def test_docs_are_hidden_outside_developer_mode():
    with client_for(dev_mode=False) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404
        assert "ai" not in client.get("/api/health").json()


def test_production_refuses_unsafe_settings():
    from app.core.config import AppSettings

    unsafe = AppSettings(env="production", dev_mode=True)
    problems = unsafe.production_problems()
    assert any("DEV_MODE" in p for p in problems)
    assert any("PostgreSQL" in p for p in problems)
    assert any("HTTPS" in p for p in problems)

    safe = AppSettings(
        env="production", database_url="postgresql://u:p@db/basics", cookie_secure=True,
        public_url="https://basics.example.com", smtp_host="smtp.example.com",
    )
    assert safe.production_problems() == []


def get_db():
    from app.core.db import get_db as real

    return real()


def test_email_goes_through_brevo_api_when_its_key_is_set(monkeypatch):
    import httpx

    from app.core import mailer
    from app.core.config import AppSettings

    sent = {}

    class Reply:
        status_code = 201
        text = "{}"

    def fake_post(url, headers, json, timeout):
        sent.update(url=url, headers=headers, json=json)
        return Reply()

    monkeypatch.setattr(httpx, "post", fake_post)
    settings = AppSettings(brevo_api_key="xkeysib-test", smtp_from="Basics <codes@example.com>")
    mailer.send_email(settings, "ann@alpha.edu", "Your code", "Your code is 12345", secret="12345")

    assert sent["url"] == mailer.BREVO_URL and sent["headers"]["api-key"] == "xkeysib-test"
    assert sent["json"]["sender"] == {"name": "Basics", "email": "codes@example.com"}
    assert sent["json"]["to"] == [{"email": "ann@alpha.edu"}]

    class Refused(Reply):
        status_code = 401

    monkeypatch.setattr(httpx, "post", lambda *a, **k: Refused())
    with pytest.raises(mailer.MailError):
        mailer.send_email(settings, "ann@alpha.edu", "Your code", "x")

    ok = AppSettings(env="production", database_url="postgresql://u:p@db/b", cookie_secure=True,
                     public_url="https://basics.onrender.com", brevo_api_key="k")
    assert ok.production_problems() == []


def test_the_first_school_is_created_from_settings_and_the_admin_gets_a_link(monkeypatch):
    from app.core import mailer
    from app.services import first_run

    emails = []
    monkeypatch.setattr(mailer, "send_email", lambda *a, **k: emails.append(a))
    from app.services import auth as auth_service
    monkeypatch.setattr(auth_service, "send_email", lambda *a, **k: emails.append(a))

    db = fresh()
    assert first_run.create_first_school(db) is False                 # nothing set: nothing happens

    monkeypatch.setenv("BASICS_FIRST_SCHOOL_NAME", "Victory University")
    monkeypatch.setenv("BASICS_FIRST_ADMIN_NAME", "Ada Nwosu")
    monkeypatch.setenv("BASICS_FIRST_ADMIN_EMAIL", "Ada@Victory.edu")
    assert first_run.create_first_school(db) is True
    admin = db.one("SELECT role, must_change_password FROM users WHERE email = 'ada@victory.edu'")
    assert admin["role"] == "admin" and admin["must_change_password"]
    assert len(emails) == 1 and "#reset=" in emails[0][3]              # a set-password link, no password

    assert first_run.create_first_school(db) is False                 # runs once only
    assert db.scalar("SELECT COUNT(*) FROM organizations") == 1


def test_notes_can_be_imported_from_a_pdf():
    from tests.helpers import scan_pdf, text_pdf

    with client_for() as client:
        make_school(get_db(), "Alpha School", "alpha")
        sign_in(client, "teacher@alpha.edu")

        pdf = text_pdf(["Velocity is the rate of change of displacement with time.",
                        "It is a vector quantity measured in metres per second."])
        r = client.post("/api/notes/extract", headers=H, files={"file": ("Velocity notes.pdf", pdf, "application/pdf")})
        assert r.status_code == 200, r.text
        assert "rate of change of displacement" in r.json()["text"] and r.json()["title"] == "Velocity notes"

        scan = client.post("/api/notes/extract", headers=H, files={"file": ("scan.pdf", scan_pdf(), "application/pdf")})
        assert scan.status_code == 400 and "scan" in scan.json()["detail"]

        fake = client.post("/api/notes/extract", headers=H, files={"file": ("x.pdf", b"%PDF-1.4 rubbish", "application/pdf")})
        assert fake.status_code == 400

        word = client.post("/api/notes/extract", headers=H, files={"file": ("x.docx", b"PK..", "application/octet-stream")})
        assert word.status_code == 400 and "PDF" in word.json()["detail"]

        txt = client.post("/api/notes/extract", headers=H, files={"file": ("a.md", "# Skull\nThe cranium protects the brain.".encode(), "text/markdown")})
        assert "cranium" in txt.json()["text"]


def test_a_pdf_script_becomes_one_page_per_pdf_page():
    from tests.helpers import scan_pdf

    with client_for() as client:
        w = make_school(get_db(), "Alpha School", "alpha")
        sign_in(client, "teacher@alpha.edu")
        test = client.post("/api/tests", headers=H, json={
            "course_id": w["course"]["id"], "title": "Written", "status": "Published",
            "questions": [{"t": "Calculation", "q": "A car travels 100 m in 20 s. Calculate its velocity.",
                           "c": [["Answer", "2"]]},
                          {"t": "Calculation", "q": "A 5 kg mass accelerates at 2 m/s2. Find the force.",
                           "c": [["Answer", "2"]]}]}).json()

        sub = client.post("/api/submissions/upload", headers=H,
                          data={"test_id": test["id"], "student_id": w["ann"].user_id},
                          files=[("files", ("script.pdf", scan_pdf(2), "application/pdf"))])
        assert sub.status_code == 200, sub.text
        assert get_db().scalar("SELECT COUNT(*) FROM submission_files WHERE submission_id = ?", (sub.json()["id"],)) == 2
        assert sub.json()["status"] == "Ungraded"


def test_app_files_are_rechecked_so_a_deploy_reaches_browsers_at_once():
    client = client_for()
    for path in ("/app/", "/app/css/dropdown.css", "/app/js/core/utils.js"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert response.headers.get("cache-control") == "no-cache", path
    # Unchanged files are answered with a cheap 304, so re-checking costs little.
    first = client.get("/app/css/dropdown.css")
    tag = first.headers.get("etag")
    assert tag
    assert client.get("/app/css/dropdown.css", headers={"if-none-match": tag}).status_code == 304
