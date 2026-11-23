"""Tolerant JSON extraction for model output.

Small local models often wrap JSON in code fences, add <think> blocks, leave
trailing commas, or get cut off. This turns the good cases into dicts and gives
a precise error message for the bad ones (the message is fed back to the model
on the retry)."""

import json
import re

_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_FENCE_START = re.compile(r"^\s*```[A-Za-z0-9_-]*\s*")
_FENCE_END = re.compile(r"\s*```\s*$")
_TRAILING_COMMA = re.compile(r",(\s*[}\]])")


def strip_noise(text: str) -> str:
    text = _THINK_BLOCK.sub("", text)
    if "</think>" in text.lower():
        text = re.split(r"</think>", text, flags=re.IGNORECASE)[-1]
    text = _FENCE_START.sub("", text.strip())
    text = _FENCE_END.sub("", text)
    return text.strip()


def _first_balanced_object(text: str) -> str | None:
    start = text.find("{")
    if start == -1:
        return None

    depth = 0
    in_string = False
    escaped = False

    for index in range(start, len(text)):
        char = text[index]

        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]

    return None


def _repair(candidate: str) -> str:
    candidate = candidate.replace("\u201c", '"').replace("\u201d", '"')
    return _TRAILING_COMMA.sub(r"\1", candidate)


def extract_json(text: str) -> dict:
    """Return the first JSON object found in `text` or raise ValueError."""

    if not isinstance(text, str) or not text.strip():
        raise ValueError("The model returned an empty answer.")

    cleaned = strip_noise(text)
    candidate = _first_balanced_object(cleaned)

    if candidate is None:
        raise ValueError(
            "No complete JSON object found (the answer may have been "
            "cut off or may not be JSON)."
        )

    last_error = None

    for attempt in (candidate, _repair(candidate)):
        try:
            data = json.loads(attempt)
            break
        except json.JSONDecodeError as exc:
            last_error = exc
    else:
        raise ValueError(
            f"Invalid JSON: {last_error.msg} at line {last_error.lineno}."
        )

    if not isinstance(data, dict):
        raise ValueError("The top-level JSON value must be an object.")

    return data
