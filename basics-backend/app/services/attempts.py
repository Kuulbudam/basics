import re

from app.schemas.reasoning import StudentAttempt, StudentWorkStep

_NUMBERING = re.compile(r"^\s*(?:step\s*)?\d+\s*[.):-]\s*", re.IGNORECASE)


def parse_attempt_text(
    text: str,
    final_answer: str | None = None,
) -> StudentAttempt:
    """Turn transcribed student work (one step per line, numbered or not)
    into the StudentAttempt the diagnosis pipeline expects."""

    steps = []

    for line in (text or "").splitlines():
        cleaned = _NUMBERING.sub("", line).strip()

        if cleaned:
            steps.append(
                StudentWorkStep(
                    step_number=len(steps) + 1,
                    student_work=cleaned,
                    interpretation="",
                )
            )

    return StudentAttempt(
        steps=steps,
        final_answer=final_answer or None,
        attempted=bool(steps),
    )
