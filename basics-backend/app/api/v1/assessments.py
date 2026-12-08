from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field

from app.core import ratelimit
from app.core.config import get_settings
from app.core.context import Ctx
from app.core.db import get_db
from app.core.errors import AppError
from app.core.deps import require_staff, require_user
from app.services import assessments

router = APIRouter(prefix="/tests", tags=["Tests"])


class TestBody(BaseModel):
    course_id: str = Field(max_length=64)
    title: str = Field(min_length=1, max_length=200)
    kind: str = Field(default="Test", max_length=20)
    questions: list[dict] = Field(max_length=100)
    due_at: str | None = Field(default=None, max_length=40)
    settings: dict = Field(default_factory=dict, max_length=30)
    status: str = Field(default="Draft", max_length=20)


class StatusBody(BaseModel):
    status: str = Field(max_length=20)


class AnswerBody(BaseModel):
    answers: list[dict] = Field(max_length=100)


@router.get("")
def list_tests(ctx: Ctx = Depends(require_user)):
    return assessments.list_tests(get_db(), ctx)


@router.post("")
def create_test(body: TestBody, ctx: Ctx = Depends(require_staff)):
    return assessments.save_test(get_db(), ctx, **body.model_dump())


@router.put("/{test_id}")
def update_test(test_id: str, body: TestBody, ctx: Ctx = Depends(require_staff)):
    return assessments.save_test(get_db(), ctx, test_id=test_id, **body.model_dump())


@router.post("/{test_id}/status")
def set_status(test_id: str, body: StatusBody, ctx: Ctx = Depends(require_staff)):
    return assessments.set_test_status(get_db(), ctx, test_id, body.status)


@router.post("/{test_id}/submit")
def submit(test_id: str, body: AnswerBody, ctx: Ctx = Depends(require_user)):
    """A student submits typed answers and chosen options."""
    db = get_db()
    ratelimit.hit(db, f"submit:user:{ctx.user_id}", 30, 3600)
    ratelimit.spend_ai(db, ctx.org_id, ctx.user_id, 1)
    return assessments.submit_answers(db, ctx, test_id, body.answers)


@router.post("/{test_id}/read-photo")
def read_photo(
    test_id: str,
    question: int = Form(..., ge=0, le=99),
    files: list[UploadFile] = File(...),
    ctx: Ctx = Depends(require_user),
):
    """A student photographs a handwritten answer; Basics returns the text to edit."""
    db = get_db()
    ratelimit.hit(db, f"photo:user:{ctx.user_id}", 40, 3600, "You have scanned many photos this hour. Try again later.")
    if len(files) > assessments.MAX_ANSWER_PHOTOS:
        raise AppError(400, f"Add at most {assessments.MAX_ANSWER_PHOTOS} photos for one answer.")
    ratelimit.spend_ai(db, ctx.org_id, ctx.user_id, len(files))
    cap = get_settings().max_upload_mb * 1024 * 1024
    photos = []
    for f in files:
        data = f.file.read(cap + 1)
        if len(data) > cap:
            raise AppError(413, f"{f.filename or 'A photo'} is larger than {get_settings().max_upload_mb} MB.")
        photos.append(((f.filename or "photo.jpg")[:120], data))
    return assessments.read_answer_photos(db, ctx, test_id, question, photos)
