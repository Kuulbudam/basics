"""Data model of the Basics engine.

Four stages per concept, exactly as designed:
  Concept        - what it is, defined extensively
  Understanding  - how it relates to other elements and what it does in
                   systems inside and outside the topic
  Implementation - how it is or could be manipulated in other systems and in
                   the core question/topic
  Mastery        - a real scenario with the element removed; the student must
                   fix the system and prove how the element fixes it

`BasicsUnit` is the full record (includes the hidden answer key) and stays on
the server. `PublicUnit` is what students and the UI receive."""

import re
from typing import Any

from pydantic import BaseModel, Field


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


# ------------------------------------------------------------------
# Exploded view (map of every element around an anchor concept)
# ------------------------------------------------------------------

class Relation(BaseModel):
    target: str
    kind: str
    explanation: str


class MapNode(BaseModel):
    id: str
    name: str
    parent: str | None = None
    summary: str
    role_in_anchor: str
    evidence: str | None = None
    relations: list[Relation] = Field(default_factory=list)


class Highlight(BaseModel):
    phrase: str
    node: str


class Section(BaseModel):
    """A module of a note: its title and where it starts in the note text."""
    title: str
    start: str = ""                         # first words of the module, verbatim
    at: int = 0                             # character offset in the note (set by the engine)


class TopicMap(BaseModel):
    kind: str = "note"                      # note | question
    topic: str
    subject: str = ""
    anchor: str                             # id of the anchor node
    lineage: list[str] = Field(default_factory=list)
    nodes: list[MapNode]
    highlights: list[Highlight] = Field(default_factory=list)
    sections: list[Section] = Field(default_factory=list)   # notes only: modules in reading order
    warnings: list[str] = Field(default_factory=list)


# ------------------------------------------------------------------
# Stage 1 - Concept
# ------------------------------------------------------------------

class KidRef(BaseModel):
    name: str
    why: str = ""


class ConceptStage(BaseModel):
    definition: str
    how_it_works: str
    essential_properties: list[str] = Field(default_factory=list)
    parts: list[KidRef] = Field(default_factory=list)
    in_context: str
    check_task: str


# ------------------------------------------------------------------
# Stage 2 - Understanding
# ------------------------------------------------------------------

class Relationship(BaseModel):
    element: str
    relation: str
    explanation: str


class SystemEffect(BaseModel):
    system: str
    effect: str


class UnderstandingStage(BaseModel):
    key_meaning: str
    relationships: list[Relationship]
    effects_inside: list[SystemEffect] = Field(default_factory=list)
    effects_outside: list[SystemEffect] = Field(default_factory=list)
    in_depth: str


# ------------------------------------------------------------------
# Stage 3 - Implementation
# ------------------------------------------------------------------

class Manipulation(BaseModel):
    system: str
    manipulation: str
    result: str


class ImplementationStage(BaseModel):
    core_system_use: str
    manipulations: list[Manipulation]
    functioning_system: str
    system_components: list[str]
    concept_role: str
    consequence_of_absence: str


# ------------------------------------------------------------------
# Stage 4 - Mastery
# ------------------------------------------------------------------

class RubricItem(BaseModel):
    criterion: str
    weight: int = Field(default=1, ge=1, le=3)


class AnswerKey(BaseModel):
    fix: str
    proofs: list[str]
    details: list[str] = Field(default_factory=list)


class MasteryChallenge(BaseModel):
    scenario: str
    removed_elements: list[str]
    observed_result: str
    question: str
    answer_key: AnswerKey
    rubric: list[RubricItem]


class PublicMastery(BaseModel):
    """The student-visible part of the mastery challenge."""

    scenario: str
    observed_result: str
    question: str


# ------------------------------------------------------------------
# One call can return all four stages (strategy = single)
# ------------------------------------------------------------------

class UnitCore(BaseModel):
    concept_stage: ConceptStage
    understanding_stage: UnderstandingStage
    implementation_stage: ImplementationStage
    mastery: MasteryChallenge


# ------------------------------------------------------------------
# The complete unit
# ------------------------------------------------------------------

class BasicsUnit(BaseModel):
    unit_id: str
    concept: str
    subject: str
    mode: str                               # note | failure | question
    ctx: str
    up: str = ""
    trail: list[str] = Field(default_factory=list)
    concept_stage: ConceptStage
    understanding_stage: UnderstandingStage
    implementation_stage: ImplementationStage
    mastery: MasteryChallenge
    kids: list[KidRef] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    provider: str = ""
    model: str = ""

    def public(self) -> "PublicUnit":
        return PublicUnit(
            unit_id=self.unit_id,
            concept=self.concept,
            subject=self.subject,
            mode=self.mode,
            ctx=self.ctx,
            up=self.up,
            trail=self.trail,
            concept_stage=self.concept_stage,
            understanding_stage=self.understanding_stage,
            implementation_stage=self.implementation_stage,
            mastery=PublicMastery(
                scenario=self.mastery.scenario,
                observed_result=self.mastery.observed_result,
                question=self.mastery.question,
            ),
            kids=self.kids,
            warnings=self.warnings,
        )


class PublicUnit(BaseModel):
    unit_id: str
    concept: str
    subject: str
    mode: str
    ctx: str
    up: str = ""
    trail: list[str] = Field(default_factory=list)
    concept_stage: ConceptStage
    understanding_stage: UnderstandingStage
    implementation_stage: ImplementationStage
    mastery: PublicMastery
    kids: list[KidRef] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    def to_ui(self) -> dict[str, Any]:
        """Shape consumed by the Basics Thread panel in the UI (the `C` map)."""

        cs = self.concept_stage
        us = self.understanding_stage
        im = self.implementation_stage
        m = self.mastery

        return {
            "id": slug(self.concept),
            "unit_id": self.unit_id,
            "n": self.concept,
            "up": self.up,
            "kids": [slug(k.name) for k in self.kids],
            "kid_names": [k.name for k in self.kids],
            "ctx": self.ctx,
            "cs": {
                "e": f"{cs.definition} {cs.how_it_works}".strip(),
                "a": cs.check_task,
            },
            "us": {"k": us.key_meaning, "d": us.in_depth},
            "im": {"f": im.functioning_system, "c": im.system_components},
            "q": f"{m.scenario} {m.observed_result} {m.question}".strip(),
        }


# ------------------------------------------------------------------
# Mastery grading
# ------------------------------------------------------------------

class CriterionResult(BaseModel):
    criterion: str
    met: bool
    evidence: str | None = None
    comment: str = ""


class GradeLLM(BaseModel):
    criteria: list[CriterionResult]
    feedback: str
    misconceptions: list[str] = Field(default_factory=list)


class MasteryGrade(BaseModel):
    unit_id: str
    score: float
    mastered: bool
    criteria: list[CriterionResult]
    feedback: str
    misconceptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


# ------------------------------------------------------------------
# Multiple choice diagnosis: what a wrong option reveals
# ------------------------------------------------------------------

class ChoiceItem(BaseModel):
    number: int
    question_concept: str
    misconception: str | None = None     # the concept the wrong choice shows is misunderstood
    explanation: str | None = None       # what the chosen option reveals about the student's thinking


class ChoiceDiagnosis(BaseModel):
    items: list[ChoiceItem] = Field(default_factory=list)
