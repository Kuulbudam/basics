from pydantic import BaseModel

from app.ai.models import ScriptImage
from app.schemas.reasoning import StudentAttempt


class QuestionSubmission(BaseModel):
    question_number: int
    question_text: str
    student_attempt: StudentAttempt
    script_images: list[ScriptImage] = []


class TestSubmission(BaseModel):
    subject: str
    questions: list[QuestionSubmission]