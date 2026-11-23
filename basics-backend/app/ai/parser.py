
import json
import re
from typing import Any

from pydantic import ValidationError

from app.schemas.reasoning import ReasoningAnalysis


def _extract_content(ai_output: dict[str, Any]) -> Any:
    """Extract the assistant's content from a chat-completion response."""

    if not isinstance(ai_output, dict):
        raise ValueError("AI response must be a dictionary.")

    choices = ai_output.get("choices")

    if not isinstance(choices, list) or not choices:
        raise ValueError("AI response contains no completion choices.")

    choice = choices[0]

    if not isinstance(choice, dict):
        raise ValueError("AI response contains an invalid completion choice.")

    # Do not accept a response that stopped because the token limit was hit.
    finish_reason = choice.get("finish_reason")

    if finish_reason == "length":
        raise ValueError(
            "AI response was truncated because it reached the token limit. "
            "Retry with a higher output-token limit."
        )

    if finish_reason not in (None, "stop"):
        raise ValueError(
            f"AI response did not finish normally: {finish_reason!r}."
        )

    message = choice.get("message")

    if not isinstance(message, dict):
        raise ValueError("AI response contains no valid assistant message.")

    content = message.get("content")

    if content is None:
        raise ValueError("AI response contains no message content.")

    return content


def _decode_content(content: Any) -> dict[str, Any]:
    """Convert dictionary or JSON-string content into a dictionary."""

    if isinstance(content, dict):
        return content

    if not isinstance(content, str):
        raise ValueError(
            "AI message content must be a JSON object or JSON string."
        )

    content = content.strip()

    # Accommodate models that wrap JSON in Markdown code fences.
    content = re.sub(
        r"\A```(?:json)?\s*|\s*```\Z",
        "",
        content,
        flags=re.IGNORECASE,
    ).strip()

    try:
        decoded = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"AI response did not contain valid JSON: {exc.msg}."
        ) from exc

    if not isinstance(decoded, dict):
        raise ValueError("AI response JSON must be an object.")

    return decoded


def _validate_reasoning_consistency(
    analysis: ReasoningAnalysis,
) -> None:
    """
    Validate structural consistency between analyzed steps and errors.

    These checks do not independently prove the model's mathematical
    or subject-specific reasoning is correct.
    """

    steps = analysis.errors
    step_numbers = [step.step_number for step in steps]

    if len(step_numbers) != len(set(step_numbers)):
        raise ValueError("Reasoning analysis contains duplicate step numbers.")

    if any(number < 1 for number in step_numbers):
        raise ValueError("Reasoning step numbers must be positive integers.")

    invalid_steps = [
        step for step in steps
        if not step.valid
    ]

    if invalid_steps:
        first_invalid = min(
            invalid_steps,
            key=lambda step: step.step_number,
        )

        if analysis.first_invalid_step != first_invalid.step_number:
            raise ValueError(
                "first_invalid_step must identify the earliest invalid "
                "step in the reasoning analysis."
            )
    elif analysis.first_invalid_step is not None:
        raise ValueError(
            "first_invalid_step must be null when no invalid steps exist."
        )

    for step in steps:
        if step.valid:
            if step.error_type is not None:
                raise ValueError(
                    f"Step {step.step_number} is marked valid but has "
                    "an error_type."
                )
            continue

        if not step.student_work.strip():
            raise ValueError(
                f"Invalid step {step.step_number} has no student_work."
            )

        if not step.error_type:
            raise ValueError(
                f"Invalid step {step.step_number} has no error_type."
            )

        if not step.error_description or not step.error_description.strip():
            raise ValueError(
                f"Invalid step {step.step_number} has no error_description."
            )


def parse_reasoning_analysis(
    ai_output: dict[str, Any],
) -> ReasoningAnalysis:
    """
    Parse and validate a model's reasoning-analysis response.

    Rejects truncated responses, malformed JSON, schema violations,
    and inconsistencies between invalid steps and first_invalid_step.
    """

    content = _extract_content(ai_output)
    data = _decode_content(content)

    try:
        analysis = ReasoningAnalysis.model_validate(data)
    except ValidationError as exc:
        raise ValueError(
            f"AI reasoning response does not match the Basics schema: {exc}"
        ) from exc

    _validate_reasoning_consistency(analysis)

    return analysis
