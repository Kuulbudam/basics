from app.engine import BasicsEngine, get_engine
from app.engine.engine import UnitRequest
from app.schemas.diagnosis import (
    ComponentFailure,
    Diagnosis,
    Error,
    QuestionConcept,
)
from app.schemas.reasoning import StudentAttempt


def diagnose_question(
    question_number: int,
    question_text: str,
    student_attempt: StudentAttempt,
    subject: str,
    engine: BasicsEngine | None = None,
    scope: str = "",
) -> Diagnosis:
    engine = engine or get_engine()

    # ------------------------------------------------------------
    # 1. Analyse the student's reasoning step by step
    # ------------------------------------------------------------

    reasoning = engine.analyze_reasoning(
        subject=subject,
        question_number=question_number,
        question_text=question_text,
        student_attempt=student_attempt,
    )

    # ------------------------------------------------------------
    # 2. Errors (every step that went wrong)
    # ------------------------------------------------------------

    errors = [
        Error(
            type=step.error_type,
            description=step.error_description or "",
            confidence=step.confidence,
        )
        for step in reasoning.errors
        if step.error_type is not None
    ]

    # ------------------------------------------------------------
    # 3. Component failures: one per distinct concept
    # ------------------------------------------------------------

    failures: list[ComponentFailure] = []
    failing_work: dict[str, str] = {}

    for step in reasoning.errors:
        if step.error_type is None or not step.concept_involved:
            continue

        name = step.concept_involved.strip()
        key = name.lower()

        if key in failing_work:
            continue

        failing_work[key] = step.student_work

        failures.append(
            ComponentFailure(
                name=name,
                type=step.error_type,
                description=step.interpretation,
                reason=step.error_description or "",
                confidence=step.confidence,
            )
        )

    # ------------------------------------------------------------
    # 4. The concept the whole question tests
    # ------------------------------------------------------------

    question_concept = None

    if reasoning.question_concept is not None:
        question_concept = QuestionConcept(
            name=reasoning.question_concept.name,
            description=reasoning.question_concept.description,
        )

    correct = (
        reasoning.attempt_status == "attempted"
        and not errors
        and not failures
    )

    # ------------------------------------------------------------
    # 5. Basics units: one per failure, one for the whole question
    # ------------------------------------------------------------

    requests = [
        UnitRequest(
            concept=failure.name,
            subject=subject,
            mode="failure",
            scope=scope,
            context=question_text,
            failure={
                "question_number": question_number,
                "student_work": failing_work[failure.name.lower()],
                "error_type": failure.type,
                "error_description": failure.reason,
            },
            ctx_override=(
                f"In question {question_number} you wrote "
                f"\"{failing_work[failure.name.lower()]}\". {failure.reason}"
            ).strip(),
        )
        for failure in failures
    ]

    build_question_unit = question_concept is not None and (
        not correct or engine.settings.mastery_on_correct
    )

    if build_question_unit:
        requests.append(
            UnitRequest(
                concept=question_concept.name,
                subject=subject,
                mode="question",
                scope=scope,
                context=question_text,
                ctx_override=(
                    f"Question {question_number} tests {question_concept.name} "
                    f"as a whole. {question_concept.description}"
                ).strip(),
            )
        )

    units = [unit.public() for unit in engine.build_units(requests)]

    question_basics = units.pop() if build_question_unit else None
    component_basics = units

    # ------------------------------------------------------------
    # 6. Exploded view of the question
    # ------------------------------------------------------------

    exploded_view = None

    if question_concept is not None:
        exploded_view = engine.explode_question(
            question_text=question_text,
            subject=subject,
            anchor_hint=question_concept.name,
        )

    return Diagnosis(
        correct=correct,
        errors=errors,
        component_failures=failures,
        component_basics=component_basics,
        question_concept=question_concept,
        question_basics=question_basics,
        exploded_view=exploded_view,
        reasoning_analysis=reasoning,
    )
