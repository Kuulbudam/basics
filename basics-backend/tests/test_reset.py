"""A full reset runs once per value of BASICS_RESET_ALL_DATA."""

from app.seed import seed_demo
from app.services.reset import reset_if_requested
from tests.helpers import fresh


def test_reset_erases_everything_once_per_value(monkeypatch):
    db = fresh()
    seed_demo(db, with_basics=False)
    with db.reader() as c:
        assert c.scalar("SELECT COUNT(*) FROM users") > 0

    monkeypatch.delenv("BASICS_RESET_ALL_DATA", raising=False)
    assert reset_if_requested(db) is False

    monkeypatch.setenv("BASICS_RESET_ALL_DATA", "erase-1")
    assert reset_if_requested(db) is True
    with db.reader() as c:
        for table in ("users", "organizations", "file_blobs", "notes", "payments"):
            assert c.scalar(f"SELECT COUNT(*) FROM {table}") == 0, table

    # same value again: nothing happens, even after new data exists
    seed_demo(db, with_basics=False)
    assert reset_if_requested(db) is False
    with db.reader() as c:
        assert c.scalar("SELECT COUNT(*) FROM users") > 0

    monkeypatch.setenv("BASICS_RESET_ALL_DATA", "erase-2")
    assert reset_if_requested(db) is True
