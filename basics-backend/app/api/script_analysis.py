import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.engine import EngineError
from app.schemas.reasoning import StudentAttempt, StudentWorkStep
from app.schemas.transcription import TranscriptionAnalysisRequest
from app.services.diagnostic import diagnose_question
from app.services.transcription_parser import parse_transcription

logger = logging.getLogger("basics.api")

router = APIRouter(
    prefix="/script-analysis",
    tags=["Script Analysis"],
)


def _diagnose(
    *,
    subject: str,
    topic: str | None,
    question_number: int,
    question_text: str,
    attempt: StudentAttempt,
):
    try:
        diagnosis = diagnose_question(
            question_number=question_number,
            question_text=question_text,
            student_attempt=attempt,
            subject=subject,
        )
    except EngineError as exc:
        logger.exception("Question diagnosis failed")
        status = 404 if exc.kind == "not_found" else 502
        raise HTTPException(
            status_code=status,
            detail=f"Question diagnosis failed: {exc}",
        ) from exc

    return {
        "status": "analyzed",
        "subject": subject,
        "topic": topic,
        "question_number": question_number,
        "question": question_text,
        "student_work": attempt,
        "final_answer": attempt.final_answer,
        "diagnosis": diagnosis,
    }


@router.post("/question")
def analyze_transcribed_question(
    request: TranscriptionAnalysisRequest,
):
    attempt = request.student_attempt

    if request.final_answer and not attempt.final_answer:
        attempt = attempt.model_copy(
            update={"final_answer": request.final_answer}
        )

    return _diagnose(
        subject=request.subject,
        topic=request.topic,
        question_number=request.question_number,
        question_text=request.question_text,
        attempt=attempt,
    )


class FromTranscriptionRequest(BaseModel):
    subject: str = Field(min_length=1)
    topic: str | None = None
    question_number: int = 1
    transcription: str = Field(min_length=10)


@router.post("/from-transcription")
def analyze_from_transcription(request: FromTranscriptionRequest):
    """Raw Qwen text (QUESTION / STUDENT WORK / FINAL ANSWER) in, full
    Basics diagnosis out. Use after POST /transcription/image."""

    try:
        script = parse_transcription(request.transcription)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"The transcription could not be parsed: {exc}",
        ) from exc

    attempt = StudentAttempt(
        steps=[
            StudentWorkStep(
                step_number=step.step_number,
                student_work=step.student_work,
                interpretation="",
            )
            for step in script.steps
        ],
        final_answer=script.final_answer,
        attempted=True,
    )

    return _diagnose(
        subject=request.subject,
        topic=request.topic,
        question_number=request.question_number,
        question_text=script.question_text,
        attempt=attempt,
    )
