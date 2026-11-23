from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core import ratelimit

from app.core.context import Ctx
from app.core.db import get_db
from app.core.deps import require_user
from app.services import basics as basics_service

router = APIRouter(prefix="/basics", tags=["Basics"])


class PhaseBody(BaseModel):
    phase: int = Field(ge=1, le=10)


class MasteryBody(BaseModel):
    answer: str = Field(min_length=1, max_length=6000)


@router.get("")
def list_flows(ctx: Ctx = Depends(require_user)):
    return basics_service.list_flows(get_db(), ctx)


@router.get("/units/{unit_id}")
def get_unit(unit_id: str, ctx: Ctx = Depends(require_user)):
    return basics_service.get_unit(get_db(), ctx, unit_id)


@router.post("/units/{unit_id}/phase")
def complete_phase(unit_id: str, body: PhaseBody, ctx: Ctx = Depends(require_user)):
    return basics_service.complete_phase(get_db(), ctx, unit_id, body.phase)


@router.post("/units/{unit_id}/mastery")
def mastery(unit_id: str, body: MasteryBody, ctx: Ctx = Depends(require_user)):
    """Grade the learner's mastery answer against the hidden answer key."""
    db = get_db()
    ratelimit.hit(db, f"mastery:user:{ctx.user_id}", 40, 3600, "You have checked many answers this hour. Take a short break and try again.")
    ratelimit.spend_ai(db, ctx.org_id, ctx.user_id, 1)
    return basics_service.grade(db, ctx, unit_id, body.answer)
