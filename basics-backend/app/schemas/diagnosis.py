from pydantic import BaseModel, Field

from app.engine.schemas import PublicUnit, TopicMap
from app.schemas.reasoning import ReasoningAnalysis


class Error(BaseModel):
    type: str
    description: str
    confidence: float


class ComponentFailure(BaseModel):
    """
    A specific thing the student failed to understand,
    apply, calculate, identify, or execute.
    """

    name: str
    type: str
    description: str
    reason: str
    confidence: float


class QuestionConcept(BaseModel):
    """
    The larger concept represented by the entire question.
    """

    name: str
    description: str


class Diagnosis(BaseModel):
    """
    Complete diagnosis of a student's response.

    Component level: every distinct thing the student got wrong, each with
    its own Basics unit (concept, understanding, implementation, mastery).

    Question level: the concept the whole question tests, with its own
    Basics unit and an exploded view of how every element of the question
    interlinks.

    Units here are the student view: the mastery answer key never leaves
    the server.
    """

    correct: bool

    errors: list[Error]

    component_failures: list[ComponentFailure]

    component_basics: list[PublicUnit] = Field(default_factory=list)

    question_concept: QuestionConcept | None = None

    question_basics: PublicUnit | None = None

    exploded_view: TopicMap | None = None

    reasoning_analysis: ReasoningAnalysis | None = None
