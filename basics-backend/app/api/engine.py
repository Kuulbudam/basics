import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.engine import EngineError, get_engine
from app.engine.schemas import MasteryGrade, PublicUnit, TopicMap

logger = logging.getLogger("basics.api")

router = APIRouter(prefix="/engine", tags=["Basics Engine"])

STATUS_BY_KIND = {"not_found": 404, "invalid": 422, "provider": 502}


def _http_error(exc: EngineError) -> HTTPException:
    logger.warning("Engine error (%s): %s", exc.kind, exc)
    return HTTPException(
        status_code=STATUS_BY_KIND.get(exc.kind, 502),
        detail=str(exc),
    )


# ------------------------------------------------------------------
# Lecture Basics: map a note, then pull on any concept
# ------------------------------------------------------------------

class NoteMapRequest(BaseModel):
    subject: str = Field(min_length=1)
    title: str | None = None
    note_text: str = Field(min_length=40)


class NoteMapResponse(BaseModel):
    note_id: str
    topic_map: TopicMap


@router.post("/notes/map", response_model=NoteMapResponse)
def map_note(request: NoteMapRequest):
    try:
        note_id, topic_map = get_engine().map_note(
            note_text=request.note_text,
            subject=request.subject,
            title=request.title,
        )
    except EngineError as exc:
        raise _http_error(exc) from exc

    return NoteMapResponse(note_id=note_id, topic_map=topic_map)


class ThreadOpenRequest(BaseModel):
    note_id: str
    concept: str = Field(min_length=1)
    trail: list[str] = Field(default_factory=list)


class ThreadOpenResponse(BaseModel):
    unit: PublicUnit
    ui: dict


@router.post("/thread/open", response_model=ThreadOpenResponse)
def open_thread_concept(request: ThreadOpenRequest):
    try:
        unit = get_engine().open_concept(
            note_id=request.note_id,
            concept=request.concept,
            trail=request.trail,
        )
    except EngineError as exc:
        raise _http_error(exc) from exc

    public = unit.public()
    return ThreadOpenResponse(unit=public, ui=public.to_ui())


# ------------------------------------------------------------------
# Test Basics: exploded view of a question
# ------------------------------------------------------------------

class QuestionExplodeRequest(BaseModel):
    subject: str = Field(min_length=1)
    question_text: str = Field(min_length=5)
    anchor_hint: str | None = None


@router.post("/question/explode", response_model=TopicMap)
def explode_question(request: QuestionExplodeRequest):
    try:
        return get_engine().explode_question(
            question_text=request.question_text,
            subject=request.subject,
            anchor_hint=request.anchor_hint,
        )
    except EngineError as exc:
        raise _http_error(exc) from exc


# ------------------------------------------------------------------
# Mastery
# ------------------------------------------------------------------

class MasteryGradeRequest(BaseModel):
    unit_id: str
    answer: str


@router.post("/mastery/grade", response_model=MasteryGrade)
def grade_mastery(request: MasteryGradeRequest):
    try:
        return get_engine().grade_mastery(
            unit_id=request.unit_id,
            answer=request.answer,
        )
    except EngineError as exc:
        raise _http_error(exc) from exc


# ------------------------------------------------------------------
# Health
# ------------------------------------------------------------------

@router.get("/health")
def engine_health():
    engine = get_engine()

    return {
        "status": "ok",
        "provider": engine.provider.name,
        "model": getattr(engine.provider, "model", ""),
        "strategy": engine.settings.strategy,
        "workers": engine.settings.workers,
    }
