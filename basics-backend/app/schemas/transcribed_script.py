from pydantic import BaseModel, Field, field_validator


class TranscribedStep(BaseModel):
    """One verbatim line of student work transcribed from an image."""

    step_number: int = Field(ge=1)
    student_work: str = Field(min_length=1)


class TranscribedScript(BaseModel):
    """Faithful transcription, kept separate from AI diagnosis."""

    question_text: str = Field(min_length=1)
    steps: list[TranscribedStep]
    final_answer: str | None = None
    raw_transcription: str = Field(min_length=1)

    @field_validator("question_text", "raw_transcription")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("This field must not be blank.")
        return value

    @field_validator("final_answer")
    @classmethod
    def normalize_empty_final_answer(
        cls,
        value: str | None,
    ) -> str | None:
        if value is not None and not value.strip():
            return None
        return value