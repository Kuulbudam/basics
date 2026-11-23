from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core import ratelimit
from app.core.config import get_settings
from app.core.context import Ctx
from app.core.db import get_db
from app.core.deps import require_admin, require_user
from app.services import auth as auth_service
from app.services import bootstrap as bootstrap_service
from app.services import orgs

router = APIRouter(tags=["System"])


@router.get("/health")
def health():
    """What the sign-in screen needs to know. Nothing internal."""
    settings = get_settings()
    out = {
        "status": "ok",
        "signup_open": settings.allow_signup,
        "email_code_required": settings.email_code_required,
    }
    if settings.dev_mode:
        from app.engine import get_engine

        engine = get_engine()
        out.update(database=get_db().kind, dev_mode=True,
                   ai={"provider": engine.provider.name, "model": getattr(engine.provider, "model", "")})
    return out


@router.get("/me")
def me(ctx: Ctx = Depends(require_user)):
    return auth_service.me(get_db(), ctx)


@router.get("/bootstrap")
def bootstrap(ctx: Ctx = Depends(require_user)):
    """Everything the screens need right after sign-in."""
    return bootstrap_service.bootstrap(get_db(), ctx)


@router.get("/status")
def status(ctx: Ctx = Depends(require_user)):
    """A cheap check the app polls while work runs in the background. When the
    set of processing items changes, the app reloads /bootstrap once."""
    return bootstrap_service.status(get_db(), ctx)


@router.get("/ai-usage")
def ai_usage(ctx: Ctx = Depends(require_user)):
    return ratelimit.ai_used_today(get_db(), ctx.org_id, ctx.user_id)


class SchoolSettings(BaseModel):
    matric_prefix: str | None = Field(default=None, max_length=12)
    isolate: bool | None = None
    default_level: str | None = Field(default=None, max_length=10)


class SchoolBody(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    settings: SchoolSettings = Field(default_factory=SchoolSettings)


@router.put("/school")
def update_school(body: SchoolBody, ctx: Ctx = Depends(require_admin)):
    allowed = {k: v for k, v in body.settings.model_dump().items() if v is not None}
    return orgs.update_settings(get_db(), ctx.org_id, name=body.name, settings=allowed)
