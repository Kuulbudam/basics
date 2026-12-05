from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.errors import AppError

from app.core import ratelimit

from app.core.context import Ctx
from app.core.db import get_db
from app.core.deps import require_user
from app.services import notes as notes_service
from app.services import videos as videos_service

router = APIRouter(prefix="/notes", tags=["Notes and the Basics Thread"])


class NoteBody(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=60000)
    course_id: str | None = Field(default=None, max_length=64)
    learner_course_id: str | None = Field(default=None, max_length=64)
    subject: str = Field(default="", max_length=120)
    module: str = Field(default="", max_length=120)
    status: str = Field(default="draft", max_length=20)
    meta: dict = Field(default_factory=dict, max_length=20)
    generate: bool = False


class NoteUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    learner_course_id: str | None = Field(default=None, max_length=64)
    body: str | None = Field(default=None, max_length=60000)
    subject: str | None = Field(default=None, max_length=120)
    module: str | None = Field(default=None, max_length=120)
    status: str | None = Field(default=None, max_length=20)
    meta: dict | None = Field(default=None, max_length=20)


class ThreadBody(BaseModel):
    concept: str = Field(min_length=1, max_length=120)
    trail: list[str] = Field(default_factory=list, max_length=20)


class DoneBody(BaseModel):
    done: bool = True


class CommentBody(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


@router.post("/extract")
def extract_text(file: UploadFile = File(...), ctx: Ctx = Depends(require_user)):
    """Text from a PDF, Markdown or plain-text file, to fill the note editor."""
    from app.services import documents

    db = get_db()
    ratelimit.hit(db, f"extract:user:{ctx.user_id}", 40, 3600, "You have imported many files this hour. Try again later.")
    cap = get_settings().max_upload_mb * 1024 * 1024
    data = file.file.read(cap + 1)
    name = (file.filename or "file")[:120]
    if len(data) > cap:
        raise AppError(413, f"{name} is larger than {get_settings().max_upload_mb} MB.")

    if documents.is_pdf(name, data):
        result = documents.pdf_text(name, data)
    elif name.lower().endswith((".txt", ".md", ".markdown")):
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
        result = {"text": text.replace("\x00", ""), "pages": 1, "pages_read": 1}
    else:
        raise AppError(400, "Use a PDF, .txt or .md file. For Word, save it as PDF first.")

    limit = notes_service.MAX_BODY
    out = {"title": name.rsplit(".", 1)[0][:200], "text": result["text"][:limit],
           "truncated": len(result["text"]) > limit, "pages": result["pages"]}
    return out


@router.get("")
def list_notes(course_id: str | None = None, ctx: Ctx = Depends(require_user)):
    return notes_service.list_notes(get_db(), ctx, course_id)


@router.post("")
def create_note(body: NoteBody, ctx: Ctx = Depends(require_user)):
    db = get_db()
    ratelimit.hit(db, f"note:user:{ctx.user_id}", 60, 3600)
    return notes_service.create_note(db, ctx, **body.model_dump())


@router.get("/{note_id}")
def get_note(note_id: str, ctx: Ctx = Depends(require_user)):
    return notes_service.get_note(get_db(), ctx, note_id)


@router.put("/{note_id}")
def update_note(note_id: str, body: NoteUpdate, ctx: Ctx = Depends(require_user)):
    return notes_service.update_note(get_db(), ctx, note_id, **body.model_dump())


@router.delete("/{note_id}")
def delete_note(note_id: str, ctx: Ctx = Depends(require_user)):
    notes_service.delete_note(get_db(), ctx, note_id)
    return {"ok": True}


@router.post("/{note_id}/generate")
def generate(note_id: str, ctx: Ctx = Depends(require_user)):
    """Build the exploded view and every concept's Basics (runs in the background)."""
    db = get_db()
    ratelimit.hit(db, f"generate:user:{ctx.user_id}", 30, 3600, "You have rebuilt many notes this hour. Try again later.")
    return notes_service.generate_basics(db, ctx, note_id)


@router.post("/{note_id}/thread")
def open_thread(note_id: str, body: ThreadBody, ctx: Ctx = Depends(require_user)):
    """The learner opened a concept: run the engine again for it."""
    db = get_db()
    ratelimit.hit(db, f"thread:user:{ctx.user_id}", 120, 3600, "You have opened many concepts this hour. Take a short break and try again.")
    return notes_service.open_thread(db, ctx, note_id, body.concept, body.trail)


@router.post("/{note_id}/done")
def mark_done(note_id: str, body: DoneBody, ctx: Ctx = Depends(require_user)):
    return {"done": notes_service.set_lesson_done(get_db(), ctx, note_id, body.done)}


@router.post("/{note_id}/comments")
def add_comment(note_id: str, body: CommentBody, ctx: Ctx = Depends(require_user)):
    db = get_db()
    ratelimit.hit(db, f"comment:user:{ctx.user_id}", 30, 600, "You are commenting very fast. Wait a moment.")
    return notes_service.add_comment(db, ctx, note_id, body.body)


@router.post("/{note_id}/comments/{comment_id}/like")
def like(note_id: str, comment_id: str, ctx: Ctx = Depends(require_user)):
    return notes_service.toggle_like(get_db(), ctx, note_id, comment_id)


@router.get("/{note_id}/videos")
def module_videos(note_id: str, module: int = 0, ctx: Ctx = Depends(require_user)):
    """Suggested YouTube videos for one module of the note (off without a YouTube key)."""
    return videos_service.for_module(get_db(), ctx, note_id, module)
