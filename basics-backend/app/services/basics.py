"""A learner's Basics: units, phase progress and mastery answers."""

from app.core.context import Ctx, require_role
from app.core.db import Conn, Database, dumps, iso, loads, new_id
from app.core.errors import AppError, bad_request, conflict
from app.engine import EngineError, get_engine
from app.engine.schemas import slug
from app.services.engine_bridge import hydrate_unit, load_unit_row

PHASES = 3          # Concept, Understanding, Implementation. Then the mastery question.
LEARNERS = ("student", "rogue")


def engine_error(exc: EngineError) -> AppError:
    status = {"not_found": 404, "invalid": 422}.get(exc.kind, 502)
    return AppError(status, str(exc))


# ---------------------------------------------------------------- progress

def progress_for(c: Conn, user_id: str, unit_ids: list[str]) -> dict[str, dict]:
    out = {u: {"phases_done": 0, "mastered": False, "best_score": None, "attempts": 0} for u in unit_ids}

    if not unit_ids:
        return out

    marks = ",".join("?" for _ in unit_ids)

    for r in c.query(
        f"SELECT unit_id, phases_done FROM basics_progress WHERE user_id = ? AND unit_id IN ({marks})",
        [user_id, *unit_ids],
    ):
        out[r["unit_id"]]["phases_done"] = r["phases_done"]

    for r in c.query(
        f"SELECT unit_id, MAX(score) AS best, MAX(mastered) AS mastered, COUNT(*) AS n "
        f"FROM mastery_attempts WHERE user_id = ? AND unit_id IN ({marks}) GROUP BY unit_id",
        [user_id, *unit_ids],
    ):
        out[r["unit_id"]].update(
            best_score=r["best"], mastered=bool(r["mastered"]), attempts=r["n"]
        )

    return out


def unit_payload(c: Conn, ctx: Ctx, unit_id: str) -> dict:
    unit = hydrate_unit(c, ctx, unit_id)
    public = unit.public()
    return {
        "unit": public.model_dump(),
        "ui": public.to_ui(),
        "progress": progress_for(c, ctx.user_id, [unit_id])[unit_id],
    }


def get_unit(db: Database, ctx: Ctx, unit_id: str) -> dict:
    with db.reader() as c:
        return unit_payload(c, ctx, unit_id)


def complete_phase(db: Database, ctx: Ctx, unit_id: str, phase: int) -> dict:
    require_role(ctx, *LEARNERS)

    if not 1 <= phase <= PHASES:
        raise bad_request(f"Phase must be 1 to {PHASES}.")

    with db.tx() as c:
        load_unit_row(c, ctx, unit_id)
        current = progress_for(c, ctx.user_id, [unit_id])[unit_id]["phases_done"]

        if phase > current + 1:
            raise conflict("Finish the earlier phases first.")

        if phase > current:
            c.execute(
                "INSERT INTO basics_progress (user_id, unit_id, phases_done, updated_at) "
                "VALUES (?, ?, ?, ?) ON CONFLICT (user_id, unit_id) "
                "DO UPDATE SET phases_done = excluded.phases_done, updated_at = excluded.updated_at",
                (ctx.user_id, unit_id, phase, iso()),
            )
        return progress_for(c, ctx.user_id, [unit_id])[unit_id]


# ---------------------------------------------------------------- mastery

def grade(db: Database, ctx: Ctx, unit_id: str, answer: str) -> dict:
    """Grade a mastery answer with the engine, using the hidden answer key."""
    require_role(ctx, *LEARNERS)
    answer = (answer or "").strip()

    if not answer:
        raise bad_request("Write your answer first.")
    if len(answer) > 6000:
        raise bad_request("That answer is too long (6000 characters at most).")

    with db.reader() as c:
        hydrate_unit(c, ctx, unit_id)       # access check + load into the engine

    try:
        result = get_engine().grade_mastery(unit_id=unit_id, answer=answer)
    except EngineError as exc:
        raise engine_error(exc) from exc

    with db.tx() as c:
        c.execute(
            "INSERT INTO mastery_attempts (id, user_id, unit_id, answer, score, mastered, grade_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (new_id(), ctx.user_id, unit_id, answer, result.score, 1 if result.mastered else 0,
             dumps(result.model_dump()), iso()),
        )
        progress = progress_for(c, ctx.user_id, [unit_id])[unit_id]

    return {"grade": result.model_dump(), "progress": progress}


# ---------------------------------------------------------------- lists

def _percent(concepts: list[dict]) -> int:
    if not concepts:
        return 0
    done = sum(min(x["phases_done"], PHASES) for x in concepts)
    return round(done / (PHASES * len(concepts)) * 100)


def list_flows(db: Database, ctx: Ctx) -> list[dict]:
    """Everything a learner can open as a Basics: diagnosed tests and lesson notes."""
    from app.services import notes as notes_service   # avoid an import cycle

    flows: list[dict] = []

    with db.reader() as c:
        # ---- Test Basics (built from the learner's own submissions)
        if ctx.org_id is not None:
            sets = c.query(
                "SELECT bs.*, co.code AS course_code FROM basics_sets bs "
                "LEFT JOIN courses co ON co.id = bs.course_id "
                "WHERE bs.owner_id = ? AND bs.organization_id = ? ORDER BY bs.created_at DESC",
                (ctx.user_id, ctx.org_id),
            )
            for s in sets:
                units = c.query(
                    "SELECT bsu.position, bsu.role, u.unit_id, u.concept FROM basics_set_units bsu "
                    "JOIN basics_units u ON u.unit_id = bsu.unit_id WHERE bsu.set_id = ? "
                    "ORDER BY bsu.position",
                    (s["id"],),
                )
                prog = progress_for(c, ctx.user_id, [u["unit_id"] for u in units])
                concepts = [
                    {"id": slug(u["concept"]), "name": u["concept"], "unit_id": u["unit_id"],
                     "role": u["role"], **prog[u["unit_id"]]}
                    for u in units
                ]
                flows.append({
                    "id": f"test:{s['id']}", "kind": "test", "ref_id": s["id"],
                    "title": s["title"], "course_code": s["course_code"] or "",
                    "status": "ready", "percent": _percent(concepts), "concepts": concepts,
                    "exploded": loads(s["exploded_json"], []),
                    "submission_id": s["submission_id"], "created_at": s["created_at"],
                })

        # ---- Test Basics a rogue learner built from their own uploaded scripts
        if ctx.role == "rogue":
            from app.services import learner

            flows += learner.script_flows(c, ctx, progress_for, _percent)

        # ---- Lesson Basics (built from notes)
        for n in notes_service.visible_note_rows(c, ctx):
            if n["basics_status"] == "none":
                continue

            tmap = loads(n["map_json"], None)
            units = c.query(
                "SELECT unit_id, concept FROM basics_units WHERE note_id = ?", (n["id"],)
            )
            by_slug = {slug(u["concept"]): u["unit_id"] for u in units}
            prog = progress_for(c, ctx.user_id, list(by_slug.values()))
            concepts = []

            for node in (tmap or {}).get("nodes", []):
                uid = by_slug.get(slug(node["name"]))
                state = prog.get(uid) if uid else None
                concepts.append({
                    "id": slug(node["name"]), "name": node["name"], "unit_id": uid,
                    "role": "anchor" if node["id"] == tmap["anchor"] else "part",
                    **(state or {"phases_done": 0, "mastered": False, "best_score": None, "attempts": 0}),
                })

            flows.append({
                "id": f"note:{n['id']}", "kind": "note", "ref_id": n["id"],
                "title": n["title"], "course_code": n.get("course_code") or "",
                "status": n["basics_status"], "percent": _percent(concepts),
                "concepts": concepts, "created_at": n["created_at"],
            })

    return flows


def learner_totals(c: Conn, user_id: str) -> dict:
    """Numbers for the learner's dashboard and profile."""
    mastered = c.scalar(
        "SELECT COUNT(*) FROM (SELECT unit_id FROM mastery_attempts WHERE user_id = ? "
        "GROUP BY unit_id HAVING MAX(mastered) = 1) m", (user_id,)
    ) or 0
    phases = c.scalar("SELECT COALESCE(SUM(phases_done), 0) FROM basics_progress WHERE user_id = ?", (user_id,)) or 0
    units = c.scalar("SELECT COUNT(*) FROM basics_progress WHERE user_id = ?", (user_id,)) or 0
    best = c.scalar(
        "SELECT AVG(best) FROM (SELECT MAX(score) AS best FROM mastery_attempts WHERE user_id = ? "
        "GROUP BY unit_id) b", (user_id,)
    )
    return {
        "concepts_mastered": mastered,
        "phases_completed": phases,
        "units_started": units,
        "average_mastery": round((best or 0) * 100),
    }
