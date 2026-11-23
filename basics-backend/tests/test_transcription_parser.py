import pytest

from app.services.transcription_parser import parse_transcription


VALID_TRANSCRIPTION = """QUESTION:
A car travels 100m in 20 seconds. Calculate its velocity.

STUDENT WORK:
1. v = 100 × 20
2. v = 2000 m/s

FINAL ANSWER:
2000 m/s
"""


def test_parse_valid_transcription():
    result = parse_transcription(VALID_TRANSCRIPTION)

    assert result.question_text == (
        "A car travels 100m in 20 seconds. Calculate its velocity."
    )

    assert len(result.steps) == 2

    assert result.steps[0].step_number == 1
    assert result.steps[0].student_work == "v = 100 × 20"

    assert result.steps[1].step_number == 2
    assert result.steps[1].student_work == "v = 2000 m/s"

    assert result.final_answer == "2000 m/s"
    assert result.raw_transcription == VALID_TRANSCRIPTION


def test_parse_preserves_unclear_symbols():
    transcription = """QUESTION:
Calculate the velocity.

STUDENT WORK:
1. v = [unclear] / 20 s

FINAL ANSWER:
[unclear]
"""

    result = parse_transcription(transcription)

    assert result.steps[0].student_work == "v = [unclear] / 20 s"
    assert result.final_answer == "[unclear]"


def test_parse_rejects_missing_section():
    transcription = """QUESTION:
Calculate the velocity.

STUDENT WORK:
1. v = 100 / 20
"""

    with pytest.raises(ValueError, match="sections"):
        parse_transcription(transcription)


def test_parse_rejects_unnumbered_work():
    transcription = """QUESTION:
Calculate the velocity.

STUDENT WORK:
v = 100 / 20

FINAL ANSWER:
5 m/s
"""

    with pytest.raises(ValueError, match="not numbered"):
        parse_transcription(transcription)


def test_parse_rejects_nonsequential_steps():
    transcription = """QUESTION:
Calculate the velocity.

STUDENT WORK:
1. v = 100 / 20
3. v = 5 m/s

FINAL ANSWER:
5 m/s
"""

    with pytest.raises(ValueError, match="sequential"):
        parse_transcription(transcription)


def test_parse_rejects_empty_transcription():
    with pytest.raises(ValueError, match="empty"):
        parse_transcription("")