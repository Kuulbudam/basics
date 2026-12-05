"""A small database layer that runs on SQLite (local) and PostgreSQL (production).

Write SQL with `?` placeholders. Results are plain dicts. Use `with db.tx() as c:`
for anything that must succeed or fail as a unit.

PostgreSQL connections come from a pool (psycopg_pool), so opening a reader or a
transaction costs a pool checkout, not a new network connection. Every
PostgreSQL connection has a statement timeout so one bad query cannot hold the
database forever.

Rule for callers: never call the AI engine (or anything slow) while a
transaction is open. Read what you need, close the transaction, do the slow
work, then open a new transaction to save the result."""

import json
import logging
import re
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.migrations import MIGRATIONS

logger = logging.getLogger("basics.db")


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(moment: datetime | None = None) -> str:
    return (moment or now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def in_minutes(minutes: float) -> str:
    return iso(now() + timedelta(minutes=minutes))


def in_hours(hours: float) -> str:
    return iso(now() + timedelta(hours=hours))


def in_seconds(seconds: float) -> str:
    return iso(now() + timedelta(seconds=seconds))


def new_id() -> str:
    return uuid.uuid4().hex


def dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def loads(text, default=None):
    if text is None or text == "":
        return default
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return default


# ----------------------------------------------------------------------
# SQL dialect helpers
# ----------------------------------------------------------------------

_TOKEN = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|\?|%")


def to_postgres(sql: str) -> str:
    """Turn `?` placeholders into `%s` and escape literal `%`, without touching
    anything inside quoted strings or identifiers."""

    def swap(match: re.Match) -> str:
        token = match.group(0)
        if token == "?":
            return "%s"
        if token == "%":
            return "%%"
        return token

    return _TOKEN.sub(swap, sql)


_DIALECT = {
    "sqlite": {"{blob}": "BLOB", "{now_default}": "''"},
    "postgres": {"{blob}": "BYTEA", "{now_default}": "''"},
}


def dialect_sql(sql: str, kind: str) -> str:
    for marker, value in _DIALECT[kind].items():
        sql = sql.replace(marker, value)
    return sql


class Conn:
    """One open connection. Obtained from Database.tx() or Database.reader()."""

    def __init__(self, raw, kind: str):
        self.raw = raw
        self.kind = kind

    def _sql(self, sql: str) -> str:
        return to_postgres(sql) if self.kind == "postgres" else sql

    def execute(self, sql: str, params=()) -> int:
        cursor = self.raw.execute(self._sql(sql), tuple(params))
        return cursor.rowcount

    def query(self, sql: str, params=()) -> list[dict]:
        cursor = self.raw.execute(self._sql(sql), tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    def one(self, sql: str, params=()) -> dict | None:
        cursor = self.raw.execute(self._sql(sql), tuple(params))
        row = cursor.fetchone()
        return dict(row) if row is not None else None

    def scalar(self, sql: str, params=()):
        row = self.one(sql, params)
        return next(iter(row.values())) if row else None


class Database:
    def __init__(
        self,
        url: str,
        *,
        pool_min: int = 1,
        pool_max: int = 10,
        statement_timeout_ms: int = 15000,
        pool_timeout: float = 10.0,
    ):
        self.url = url
        self._pool = None
        self._pool_lock = threading.Lock()
        self.pool_min = pool_min
        self.pool_max = pool_max
        self.statement_timeout_ms = statement_timeout_ms
        self.pool_timeout = pool_timeout

        if url.startswith(("postgres://", "postgresql://")):
            self.kind = "postgres"
            if url.startswith("postgres://"):
                self.url = "postgresql://" + url[len("postgres://"):]
        elif url.startswith("sqlite:///"):
            self.kind = "sqlite"
            self.path = url[len("sqlite:///"):]
            if not self.path or self.path == ":memory:":
                raise ValueError(
                    "Use a file path for SQLite, for example sqlite:///./basics.db"
                )
            Path(self.path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        else:
            raise ValueError(
                "DATABASE_URL must start with sqlite:/// or postgresql://"
            )

    # ------------------------------------------------------------------
    # Connections
    # ------------------------------------------------------------------

    def _open_sqlite(self):
        raw = sqlite3.connect(
            self.path, timeout=15, check_same_thread=False, isolation_level=None
        )
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA foreign_keys = ON")
        raw.execute("PRAGMA busy_timeout = 15000")
        raw.execute("PRAGMA journal_mode = WAL")
        raw.execute("PRAGMA synchronous = NORMAL")
        return raw

    def _get_pool(self):  # pragma: no cover - exercised against PostgreSQL
        if self._pool is not None:
            return self._pool

        with self._pool_lock:
            if self._pool is not None:
                return self._pool

            try:
                from psycopg.rows import dict_row
                from psycopg_pool import ConnectionPool
            except ImportError as exc:
                raise RuntimeError(
                    'PostgreSQL needs the drivers: pip install "psycopg[binary]" psycopg-pool'
                ) from exc

            timeout = int(self.statement_timeout_ms)

            def configure(conn):
                conn.row_factory = dict_row
                conn.execute(f"SET statement_timeout = {timeout}")
                conn.execute("SET idle_in_transaction_session_timeout = 60000")
                conn.execute("SET TIME ZONE 'UTC'")
                conn.commit()

            self._pool = ConnectionPool(
                self.url,
                min_size=self.pool_min,
                max_size=self.pool_max,
                timeout=self.pool_timeout,
                configure=configure,
                check=ConnectionPool.check_connection,
                max_idle=300,
                reconnect_timeout=30,
                open=True,
                name="basics",
                kwargs={"prepare_threshold": None},
            )
            return self._pool

    def close(self) -> None:
        if self._pool is not None:  # pragma: no cover
            self._pool.close()
            self._pool = None

    @contextmanager
    def tx(self):
        """A transaction: commits on success, rolls back on any error."""
        if self.kind == "sqlite":
            raw = self._open_sqlite()
            conn = Conn(raw, self.kind)
            try:
                raw.execute("BEGIN IMMEDIATE")
                yield conn
                raw.execute("COMMIT")
            except BaseException:
                try:
                    raw.execute("ROLLBACK")
                except Exception:
                    pass
                raise
            finally:
                raw.close()
            return

        with self._get_pool().connection() as raw:  # pragma: no cover
            with raw.transaction():
                yield Conn(raw, self.kind)

    @contextmanager
    def reader(self):
        """A connection for reads. On PostgreSQL this is a read-only transaction."""
        if self.kind == "sqlite":
            raw = self._open_sqlite()
            try:
                yield Conn(raw, self.kind)
            finally:
                raw.close()
            return

        with self._get_pool().connection() as raw:  # pragma: no cover
            with raw.transaction():
                raw.execute("SET TRANSACTION READ ONLY")
                yield Conn(raw, self.kind)

    # Convenience one-shot helpers --------------------------------------
    def query(self, sql: str, params=()) -> list[dict]:
        with self.reader() as c:
            return c.query(sql, params)

    def one(self, sql: str, params=()) -> dict | None:
        with self.reader() as c:
            return c.one(sql, params)

    def scalar(self, sql: str, params=()):
        with self.reader() as c:
            return c.scalar(sql, params)

    def execute(self, sql: str, params=()) -> int:
        with self.tx() as c:
            return c.execute(sql, params)

    def ping(self) -> bool:
        try:
            return self.scalar("SELECT 1 AS ok") == 1
        except Exception:
            logger.exception("Database ping failed")
            return False

    # ------------------------------------------------------------------
    def migrate(self) -> list[str]:
        """Apply any migrations that have not run yet. Safe to call on every start,
        from several processes at once (PostgreSQL uses an advisory lock)."""
        applied: list[str] = []

        with self.tx() as c:
            if self.kind == "postgres":  # pragma: no cover
                # One process migrates at a time; the others wait, then see it is done.
                c.execute("SELECT pg_advisory_xact_lock(724041)")
            c.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations "
                "(version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
            )
            done = {r["version"] for r in c.query("SELECT version FROM schema_migrations")}

            for version, statements in MIGRATIONS:
                if version in done:
                    continue
                for statement in statements:
                    if callable(statement):
                        statement(c, self.kind)      # a step that differs by database
                    else:
                        c.execute(dialect_sql(statement, self.kind))
                c.execute(
                    "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                    (version, iso()),
                )
                applied.append(version)

        return applied


_db: Database | None = None
_db_lock = threading.Lock()


def get_db() -> Database:
    global _db

    if _db is None:
        with _db_lock:
            if _db is None:
                from app.core.config import get_settings

                s = get_settings()
                database = Database(
                    s.database_url,
                    pool_min=s.db_pool_min,
                    pool_max=s.db_pool_max,
                    statement_timeout_ms=s.db_statement_timeout_ms,
                )
                database.migrate()
                import atexit

                atexit.register(database.close)
                _db = database

    return _db


def set_db(database: Database | None) -> None:
    """Replace (or clear) the shared database. Used by tests and the CLI."""
    global _db
    _db = database


EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$")


def clean_email(value: str) -> str:
    email = (value or "").strip().lower()
    if len(email) > 254 or not EMAIL_RE.match(email):
        raise ValueError("Enter a valid email address.")
    return email
