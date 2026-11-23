import re

from app.schemas.transcribed_script import (
    TranscribedScript,
    TranscribedStep,
)


QUESTION_MARKER = "QUESTION:"
WORK_MARKER = "STUDENT WORK:"
ANSWER_MARKER = "FINAL ANSWER:"


def parse_transcription(raw_text: str) -> TranscribedScript:
    """Parse Qwen's transcription without interpreting student work."""

    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValueError("Transcription is empty.")

    question_pos = raw_text.find(QUESTION_MARKER)
    work_pos = raw_text.find(WORK_MARKER)
    answer_pos = raw_text.find(ANSWER_MARKER)

    if not (
        0 <= question_pos < work_pos < answer_pos
    ):
        raise ValueError(
            "Transcription must contain QUESTION:, STUDENT WORK:, "
            "and FINAL ANSWER: sections in that order."
        )

    question_text = raw_text[
        question_pos + len(QUESTION_MARKER):work_pos
    ].strip()

    work_text = raw_text[
        work_pos + len(WORK_MARKER):answer_pos
    ].strip()

    final_answer = raw_text[
        answer_pos + len(ANSWER_MARKER):
    ].strip()

    if not question_text:
        raise ValueError("Transcription contains no question text.")

    if not work_text:
        raise ValueError("Transcription contains no student work.")

    steps = []

    for line in work_text.splitlines():
        line = line.strip()

        if not line:
            continue

        match = re.match(r"^(\d+)\.\s+(.+)$", line)

        if not match:
            raise ValueError(
                f"Student-work line is not numbered correctly: {line!r}"
            )

        step_number = int(match.group(1))
        student_work = match.group(2).strip()

        if not student_work:
            raise ValueError(
                f"Student-work step {step_number} is empty."
            )

        steps.append(
            TranscribedStep(
                step_number=step_number,
                student_work=student_work,
            )
        )

    if not steps:
        raise ValueError("Transcription contains no numbered work steps.")

    expected_numbers = list(range(1, len(steps) + 1))
    actual_numbers = [step.step_number for step in steps]

    if actual_numbers != expected_numbers:
        raise ValueError(
            "Student-work step numbers must be sequential, starting at 1."
        )

    return TranscribedScript(
        question_text=question_text,
        steps=steps,
        final_answer=final_answer or None,
        raw_transcription=raw_text,
    )