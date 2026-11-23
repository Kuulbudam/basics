from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core import ratelimit
from app.core.context import Ctx
from app.core.db import get_db
from app.core.deps import require_staff, require_user
from app.services import notifications as service

router = APIRouter(tags=["Notifications"])


class AnnouncementBody(BaseModel):
    course_ids: list[str] = Field(default_factory=list, max_length=100)
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=5000)


@router.get("/notifications")
def list_notifications(ctx: Ctx = Depends(require_user)):
    return service.list_notifications(get_db(), ctx)


@router.post("/notifications/read-all")
def read_all(ctx: Ctx = Depends(require_user)):
    return {"updated": service.mark_all_read(get_db(), ctx)}


@router.get("/announcements")
def list_announcements(ctx: Ctx = Depends(require_user)):
    return service.list_announcements(get_db(), ctx)


@router.post("/announcements")
def create_announcement(body: AnnouncementBody, ctx: Ctx = Depends(require_staff)):
    db = get_db()
    ratelimit.hit(db, f"announce:user:{ctx.user_id}", 30, 3600)
    return service.create_announcement(db, ctx, course_ids=body.course_ids, title=body.title, body=body.body)
