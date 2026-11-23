"""Glue between the AI engine (which keeps a short-lived in-memory cache) and
the database (which keeps everything for good).

  * persist_unit()  saves a generated unit, including its hidden answer key.
  * hydrate_unit()  loads a unit back into the engine after a restart so it
                    can be graded, after checking the caller may see it.
  * persist_note_map() / hydrate_note() do the same for mapped notes."""

from app.core.context import Ctx
from app.core.db import Conn, dumps, iso, loads
from app.core.errors import not_found
from app.engine import get_engine
from app.engine.schemas import BasicsUnit, TopicMap


def scope_for(org_id: str | None, user_id: str | None) -> str:
    """The tenant salt that keeps engine ids unique per school (or per rogue learner)."""
    return f"org:{org_id}" if org_id else f"user:{user_id}"


# ---------------------------------------------------------------- units

def persist_unit(
    c: Conn,
    unit: BasicsUnit,
    *,
    org_id: str | None,
    owner_id: str | None,
    note_id: str | None = None,
) -> None:
    c.execute(
        "INSERT INTO basics_units (unit_id, organization_id, owner_id, note_id, mode, concept, "
        "subject, unit_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (unit_id) DO UPDATE SET unit_json = excluded.unit_json",
        (unit.unit_id, org_id, owner_id, note_id, unit.mode, unit.concept, unit.subject,
         dumps(unit.model_dump()), iso()),
    )


def unit_visible(ctx: Ctx, row: dict) -> bool:
    if ctx.org_id is None:                      # rogue learner: only their own
        return row["organization_id"] is None and row["owner_id"] == ctx.user_id
    if row["organization_id"] != ctx.org_id:    # another school: never
        return False
    if ctx.role in ("instructor", "admin"):
        return True
    return row["owner_id"] is None or row["owner_id"] == ctx.user_id


def load_unit_row(c: Conn, ctx: Ctx, unit_id: str) -> dict:
    row = c.one("SELECT * FROM basics_units WHERE unit_id = ?", (unit_id,))
    if row is None or not unit_visible(ctx, row):
        raise not_found("That Basics was not found.")
    return row


def hydrate_unit(c: Conn, ctx: Ctx, unit_id: str) -> BasicsUnit:
    row = load_unit_row(c, ctx, unit_id)
    unit = BasicsUnit.model_validate(loads(row["unit_json"], {}))
    get_engine().register_unit(unit)
    return unit


# ---------------------------------------------------------------- notes

def persist_note_map(
    c: Conn, note_id: str, org_id: str | None, owner_id: str | None, record: dict
) -> None:
    payload = {
        "map": record["map"].model_dump(),
        "text": record["text"],
        "subject": record["subject"],
        "scope": record.get("scope", ""),
    }
    c.execute(
        "INSERT INTO engine_notes (note_id, organization_id, owner_id, record_json, created_at) "
        "VALUES (?, ?, ?, ?, ?) ON CONFLICT (note_id) DO UPDATE SET record_json = excluded.record_json",
        (note_id, org_id, owner_id, dumps(payload), iso()),
    )


def hydrate_note(c: Conn, note_id: str) -> bool:
    """Make sure the engine knows this note. Returns False if it was never mapped."""
    engine = get_engine()

    if engine.get_note(note_id) is not None:
        return True

    row = c.one("SELECT record_json FROM engine_notes WHERE note_id = ?", (note_id,))
    if row is None:
        return False

    data = loads(row["record_json"], {})
    engine.register_note(
        note_id,
        {
            "map": TopicMap.model_validate(data["map"]),
            "text": data["text"],
            "subject": data["subject"],
            "scope": data.get("scope", ""),
        },
    )
    return True


def preload_units(c: Conn, unit_ids: list[str]) -> set[str]:
    """Load already-built units into the engine's memory so it does not call the
    AI again for them (they may have been built by another server process or
    before a restart). Returns the ids that were found."""
    ids = [u for u in dict.fromkeys(unit_ids) if u]
    if not ids:
        return set()
    engine = get_engine()
    marks = ",".join("?" for _ in ids)
    found = set()
    for row in c.query(f"SELECT unit_id, unit_json FROM basics_units WHERE unit_id IN ({marks})", ids):
        try:
            engine.register_unit(BasicsUnit.model_validate(loads(row["unit_json"], {})))
            found.add(row["unit_id"])
        except Exception:  # a stored unit from an older format is simply rebuilt
            continue
    return found
