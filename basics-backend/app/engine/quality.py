"""Quality gates applied to every model answer after schema validation.

Each check returns a list of plain-English problems. The engine feeds the
problems back to the model for a retry; if they persist, the unit is still
returned but carries the problems in `warnings`."""

import re

from app.engine.schemas import (
    ConceptStage,
    ImplementationStage,
    MasteryChallenge,
    TopicMap,
    UnderstandingStage,
)

MAX_NAME_WORDS = 5          # a node name longer than this is a sentence, not a concept
MAX_EVIDENCE_CHARS = 250    # evidence is one sentence, never the whole note

PLACEHOLDER = re.compile(
    r"\b(lorem ipsum|tbd|todo|placeholder|as an ai|i cannot|i can't)\b",
    re.IGNORECASE,
)


def words(text: str) -> int:
    return len((text or "").split())


def _blank(text: str) -> bool:
    return not (text or "").strip()


def _placeholder_problems(label: str, *texts: str) -> list[str]:
    return [
        f"{label} contains placeholder or refusal text."
        for text in texts
        if PLACEHOLDER.search(text or "")
    ][:1]


def check_concept(stage: ConceptStage) -> list[str]:
    problems = []

    if words(stage.definition) < 12:
        problems.append(
            "concept_stage.definition must be an extensive definition "
            "(at least 12 words)."
        )
    if words(stage.how_it_works) < 8:
        problems.append("concept_stage.how_it_works must explain the mechanism.")
    if not stage.essential_properties:
        problems.append("concept_stage.essential_properties must not be empty.")
    if _blank(stage.in_context) or _blank(stage.check_task):
        problems.append("in_context and check_task must not be empty.")

    problems += _placeholder_problems(
        "concept_stage", stage.definition, stage.how_it_works
    )
    return problems


def check_understanding(stage: UnderstandingStage) -> list[str]:
    problems = []

    if _blank(stage.key_meaning):
        problems.append("understanding_stage.key_meaning must not be empty.")
    if not stage.relationships:
        problems.append(
            "understanding_stage.relationships must name at least one "
            "related element."
        )
    if not (stage.effects_inside or stage.effects_outside):
        problems.append(
            "understanding_stage needs effects inside and/or outside the topic."
        )
    if words(stage.in_depth) < 15:
        problems.append(
            "understanding_stage.in_depth must tie the relationships and "
            "effects together (at least 15 words)."
        )

    problems += _placeholder_problems(
        "understanding_stage", stage.key_meaning, stage.in_depth
    )
    return problems


def check_implementation(stage: ImplementationStage) -> list[str]:
    problems = []

    if not stage.manipulations:
        problems.append(
            "implementation_stage.manipulations must show how the concept is "
            "or could be manipulated in other systems."
        )
    if len(stage.system_components) < 3:
        problems.append(
            "implementation_stage.system_components needs at least 3 components."
        )
    if words(stage.functioning_system) < 10:
        problems.append(
            "implementation_stage.functioning_system must describe a concrete "
            "working system."
        )
    if _blank(stage.concept_role) or _blank(stage.consequence_of_absence):
        problems.append(
            "concept_role and consequence_of_absence must not be empty."
        )
    return problems


def check_mastery(challenge: MasteryChallenge) -> list[str]:
    problems = []

    removed = [e.strip() for e in challenge.removed_elements if e.strip()]

    if not removed:
        problems.append("mastery.removed_elements must list what was removed.")

    visible = " ".join(
        [challenge.scenario, challenge.observed_result, challenge.question]
    ).lower()

    leaked = [e for e in removed if e.lower() in visible]

    if leaked:
        problems.append(
            "The student-visible scenario, observed_result and question must "
            f"NOT name the removed element(s): {', '.join(leaked)}. "
            "Describe only the symptom."
        )

    if words(challenge.scenario) < 12:
        problems.append("mastery.scenario must describe a real scenario.")
    if words(challenge.observed_result) < 5:
        problems.append("mastery.observed_result must state a concrete result.")
    if not challenge.answer_key.proofs:
        problems.append("mastery.answer_key.proofs must not be empty.")
    if not (3 <= len(challenge.rubric) <= 6):
        problems.append("mastery.rubric must have 3 to 6 criteria.")

    problems += _placeholder_problems(
        "mastery", challenge.scenario, challenge.question
    )
    return problems


def check_map(topic_map: TopicMap) -> list[str]:
    problems = []

    if len(topic_map.nodes) < 2:
        problems.append("The map needs at least 2 nodes (anchor plus elements).")
    if not any(node.parent is None for node in topic_map.nodes):
        problems.append("Exactly one node (the anchor) must have parent null.")

    long_names = [n.name for n in topic_map.nodes if len(n.name.split()) > MAX_NAME_WORDS]
    if long_names:
        problems.append(
            "Node names must be short noun phrases of 1 to 4 words, not sentences: "
            + "; ".join(long_names[:3])
        )

    long_evidence = [
        n.name for n in topic_map.nodes
        if n.evidence and len(n.evidence) > MAX_EVIDENCE_CHARS
    ]
    if long_evidence:
        problems.append(
            "evidence must be a single sentence copied from the material, "
            "not the whole text: " + "; ".join(long_evidence[:3])
        )

    return problems
