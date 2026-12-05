from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field

from app.core import ratelimit
from app.core.config import get_settings
from app.core.context import Ctx
from app.core.db import get_db
from app.core.deps import require_user
from app.core.errors import AppError
from app.services import learner

router = APIRouter(prefix="/learner", tags=["Rogue learner: own courses and scripts"])


class CourseBody(BaseModel):
    code: str = Field(default="", max_length=learner.MAX_CODE)
    title: str = Field(min_length=1, max_length=learner.MAX_TITLE)


class CourseUpdate(BaseModel):
    code: str | None = Field(default=None, max_length=learner.MAX_CODE)
    title: str | None = Field(default=None, max_length=learner.MAX_TITLE)


@router.get("/courses")
def list_courses(ctx: Ctx = Depends(require_user)):
    return learner.list_courses(get_db(), ctx)


@router.post("/courses")
def create_course(body: CourseBody, ctx: Ctx = Depends(require_user)):
    db = get_db()
    ratelimit.hit(db, f"lcourse:user:{ctx.user_id}", 60, 3600, "You have added many courses this hour. Try again later.")
    return learner.create_course(db, ctx, code=body.code, title=body.title)


@router.put("/courses/{course_id}")
def update_course(course_id: str, body: CourseUpdate, ctx: Ctx = Depends(require_user)):
    return learner.update_course(get_db(), ctx, course_id, code=body.code, title=body.title)


@router.delete("/courses/{course_id}")
def delete_course(course_id: str, ctx: Ctx = Depends(require_user)):
    learner.delete_course(get_db(), ctx, course_id)
    return {"ok": True}


@router.get("/scripts")
def list_scripts(course_id: str | None = None, ctx: Ctx = Depends(require_user)):
    return learner.list_scripts(get_db(), ctx, course_id)


def _read_all(files: list[UploadFile], label: str) -> list[tuple[str, bytes]]:
    cap = get_settings().max_upload_mb * 1024 * 1024
    out = []
    for f in files:
        data = f.file.read(cap + 1)
        if len(data) > cap:
            raise AppError(413, f"{f.filename or label} is larger than {get_settings().max_upload_mb} MB.")
        out.append(((f.filename or label)[:120], data))
    return out


@router.post("/scripts")
def upload_script(
    title: str = Form(..., max_length=learner.MAX_SCRIPT_TITLE),
    course_id: str = Form(default="", max_length=64),
    own_work: bool = Form(default=False),
    files: list[UploadFile] = File(...),
    guide: list[UploadFile] | None = File(default=None),
    ctx: Ctx = Depends(require_user),
):
    """Photos or a PDF of a test the learner wrote, with an optional question paper or marking guide."""
    db = get_db()
    ratelimit.hit(db, f"lscript:user:{ctx.user_id}", 30, 3600, "Too many uploads this hour. Try again later.")
    if len(files) > learner.MAX_PAGES:
        raise AppError(400, f"That is too many pages ({learner.MAX_PAGES} at most).")
    if guide and len(guide) > learner.MAX_GUIDE_PAGES:
        raise AppError(400, f"That is too many guide pages ({learner.MAX_GUIDE_PAGES} at most).")
    ratelimit.spend_ai(db, ctx.org_id, ctx.user_id, 1)
    return learner.upload_script(
        db, ctx, title=title, course_id=course_id or None, own_work=own_work,
        pages=_read_all(files, "page"), guide=_read_all(guide or [], "guide"))


@router.get("/scripts/{script_id}")
def get_script(script_id: str, ctx: Ctx = Depends(require_user)):
    return learner.get_script(get_db(), ctx, script_id)


@router.post("/scripts/{script_id}/retry")
def retry_script(script_id: str, ctx: Ctx = Depends(require_user)):
    return learner.retry_script(get_db(), ctx, script_id)


@router.delete("/scripts/{script_id}")
def delete_script(script_id: str, ctx: Ctx = Depends(require_user)):
    learner.delete_script(get_db(), ctx, script_id)
    return {"ok": True}
