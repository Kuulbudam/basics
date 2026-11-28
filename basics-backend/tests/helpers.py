"""Shared builders for the app tests. Everything runs offline: a temporary
SQLite file, the demo AI engine, and background jobs executed immediately."""

import os
import tempfile

from app.core.config import AppSettings, set_settings
from app.core.context import Ctx
from app.core.db import Database, set_db
from app.engine import BasicsEngine, set_engine
from app.engine.providers.mock import MockProvider
from app.engine.settings import EngineSettings
from app.services import assessments, auth, courses, jobs, notes, orgs, register_jobs
from app.services.auth import insert_user

PASSWORD = "correct-horse-1"

NOTE_TEXT = (
    "The human skull is the bony framework of the head. It has two main parts: the cranium, which "
    "encloses and protects the brain, and the facial bones, which shape the face. In an adult, the "
    "cranial bones are joined by immovable joints called sutures. The mandible is the only skull bone "
    "that moves."
)


def fresh(**overrides) -> Database:
    """A brand-new database, engine and settings."""
    folder = tempfile.mkdtemp()
    url = os.getenv("TEST_DATABASE_URL") or "sqlite:///" + os.path.join(folder, "test.db")
    if url.startswith("postgres"):
        _reset_postgres(url)
    options = dict(
        database_url=url, dev_mode=True, upload_dir=os.path.join(folder, "uploads"),
        run_worker=False, global_rate_per_minute=100000,
    )
    options.update(overrides)
    settings = AppSettings(**options)
    set_settings(settings)
    db = Database(url, pool_max=4)
    db.migrate()
    set_db(db)
    set_engine(BasicsEngine(provider=MockProvider(), settings=EngineSettings(provider="mock")))
    register_jobs()
    jobs.set_inline(True)
    return db


def image_bytes(fmt: str = "JPEG", size=(64, 48), color=(200, 30, 30)) -> bytes:
    """A real (tiny) image, as an uploaded photo would be."""
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format=fmt)
    return out.getvalue()


def _reset_postgres(url: str) -> None:
    import psycopg

    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS public CASCADE")
        conn.execute("CREATE SCHEMA public")


def ctx_of(db: Database, email: str) -> Ctx:
    r = db.one("SELECT * FROM users WHERE email = ?", (email,))
    return Ctx(user_id=r["id"], org_id=r["organization_id"], role=r["role"], name=r["name"], email=r["email"])


def sign_in(db: Database, email: str, password: str = PASSWORD, account_type: str | None = None) -> dict:
    """Full two-step sign-in using the dev code. Returns {token, user}."""
    step = auth.login(db, email, password, account_type)
    if "token" in step:
        return step
    return auth.verify_code(db, step["challenge_id"], step["dev_code"])


def make_school(db: Database, name: str, tag: str) -> dict:
    """A school with an admin, an instructor, two enrolled students, a published
    lesson note (Basics ready) and a published quiz."""
    school = orgs.create_school(
        db, name=name, admin_name=f"Admin {tag}", admin_email=f"admin@{tag}.edu", admin_password=PASSWORD
    )
    org = school["organization_id"]

    with db.tx() as c:
        teacher = insert_user(c, org_id=org, role="instructor", name=f"Teacher {tag}", email=f"teacher@{tag}.edu", password=PASSWORD)
        s1 = insert_user(c, org_id=org, role="student", name=f"Ann {tag}", email=f"ann@{tag}.edu", password=PASSWORD,
                         level="100", department="Anatomy", matric=f"{tag.upper()}/1")
        s2 = insert_user(c, org_id=org, role="student", name=f"Ben {tag}", email=f"ben@{tag}.edu", password=PASSWORD,
                         level="100", department="Anatomy", matric=f"{tag.upper()}/2")

    admin = ctx_of(db, f"admin@{tag}.edu")
    course = courses.save_course(db, admin, code="ANA 101", title="Anatomy", instructor_id=teacher,
                                 lessons_total=10, schedule=[["Mon", "09:00", "Hall"]])
    for s in (s1, s2):
        courses.enrol(db, admin, course["id"], s)

    t = ctx_of(db, f"teacher@{tag}.edu")
    note = notes.create_note(db, t, title="The Skull", body=NOTE_TEXT, course_id=course["id"],
                             subject="Anatomy", status="published", generate=True)
    quiz = assessments.save_test(
        db, t, course_id=course["id"], title="Skull quiz", kind="Quiz", status="Published",
        questions=[{"t": "Multiple choice", "q": "What does the cranium protect?",
                    "options": ["Heart", "Brain", "Lungs"], "answer": 1, "concept": "Cranium"}])

    return {"org": org, "admin": admin, "teacher": t, "course": course, "note": note, "quiz": quiz,
            "ann": ctx_of(db, f"ann@{tag}.edu"), "ben": ctx_of(db, f"ben@{tag}.edu"), "tag": tag}


def make_rogue(db: Database, email: str = "rogue@example.com", name: str = "Rory Rogue") -> Ctx:
    with db.tx() as c:
        insert_user(c, org_id=None, role="rogue", name=name, email=email, password=PASSWORD)
    return ctx_of(db, email)


def text_pdf(lines: list[str]) -> bytes:
    """A real one-page PDF with real text in it."""
    import io

    content = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(f"({l}) Tj T*" for l in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n{obj}\nendobj\n".encode())
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode())
    return out.getvalue()


def scan_pdf(pages: int = 2) -> bytes:
    """A PDF made only of page images (like a phone scan): no text inside."""
    import io

    from PIL import Image

    images = [Image.new("RGB", (800, 1100), (255, 255, 255 - i * 10)) for i in range(pages)]
    out = io.BytesIO()
    images[0].save(out, format="PDF", save_all=True, append_images=images[1:])
    return out.getvalue()
