from pydantic import BaseModel


class QuestionAnalysisRequest(BaseModel):
    subject: str
    topic: str | None = None
    question: str
    student_answer: str