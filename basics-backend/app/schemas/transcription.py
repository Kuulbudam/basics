from pydantic import BaseModel, Field, field_validator

from app.schemas.reasoning import StudentAttempt
from app.services.attempts import parse_attempt_text


class TranscriptionAnalysisRequest(BaseModel):
    subject: str = Field(min_length=1)
    topic: str | None = None
    question_number: int = 1
    question_text: str = Field(min_length=1)
    student_attempt: StudentAttempt | str
    final_answer: str | None = None

    @field_validator("student_attempt", mode="before")
    @classmethod
    def accept_plain_text(cls, value):
        # Plain transcribed text ("1. v = 100 x 20") becomes structured steps.
        if isinstance(value, str):
            if not value.strip():
                raise ValueError("student_attempt must not be empty.")
            return parse_attempt_text(value)
        return value
