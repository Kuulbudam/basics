from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field

from app.core import ratelimit
from app.core.config import get_settings
from app.core.errors import AppError

from app.core.context import Ctx
from app.core.db import get_db
from app.core.deps import require_staff, require_user
from app.services import assessments

router = APIRouter(prefix="/submissions", tags=["Submissions"])


class GradeBody(BaseModel):
    fraction: float = Field(ge=0, le=1)
    feedback: str = Field(default="", max_length=2000)


@router.get("")
def list_submissions(ctx: Ctx = Depends(require_user)):
    return assessments.list_submissions(get_db(), ctx)


@router.get("/{submission_id}")
def get_submission(submission_id: str, ctx: Ctx = Depends(require_user)):
    return assessments.get_submission(get_db(), ctx, submission_id)


@router.post("/upload")
def upload(
    test_id: str = Form(..., max_length=64),
    student_id: str = Form(..., max_length=64),
    files: list[UploadFile] = File(...),
    ctx: Ctx = Depends(require_staff),
):
    """Photos of one student's paper script, one page per question, in order."""
    db = get_db()
    ratelimit.hit(db, f"upload:user:{ctx.user_id}", 120, 3600, "Too many uploads this hour. Try again later.")
    ratelimit.spend_ai(db, ctx.org_id, ctx.user_id, 1)
    if len(files) > 30:
        raise AppError(400, "That is too many pages (30 at most).")
    cap = get_settings().max_upload_mb * 1024 * 1024
    pages = []
    for f in files:
        data = f.file.read(cap + 1)
        if len(data) > cap:
            raise AppError(413, f"{f.filename or 'A page'} is larger than {get_settings().max_upload_mb} MB.")
        pages.append(((f.filename or "page")[:120], data))
    return assessments.upload_scripts(db, ctx, test_id, student_id, pages)


@router.post("/{submission_id}/grade")
def grade(submission_id: str, body: GradeBody, ctx: Ctx = Depends(require_staff)):
    return assessments.grade_submission(get_db(), ctx, submission_id, body.fraction, body.feedback)


@router.post("/{submission_id}/retry")
def retry(submission_id: str, ctx: Ctx = Depends(require_staff)):
    return assessments.retry_submission(get_db(), ctx, submission_id)
