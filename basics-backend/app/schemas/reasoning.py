from pydantic import BaseModel


class StudentWorkStep(BaseModel):
    step_number: int
    student_work: str
    interpretation: str


class StudentAttempt(BaseModel):
    steps: list[StudentWorkStep]
    final_answer: str | None = None
    attempted: bool = True


class ReasoningStep(BaseModel):
    step_number: int
    student_work: str
    interpretation: str
    valid: bool
    error_type: str | None = None
    error_description: str | None = None
    concept_involved: str | None = None
    confidence: float


class QuestionConceptAnalysis(BaseModel):
    """
    Represents the larger concept being tested by the
    entire question, independently of the student's
    individual failures.
    """

    name: str
    description: str


class ReasoningAnalysis(BaseModel):
    question_number: int
    attempt_status: str
    first_invalid_step: int | None = None

    errors: list[ReasoningStep]

    overall_reasoning_assessment: str

    component_failures: list[str]

    question_concept: QuestionConceptAnalysis | None = None