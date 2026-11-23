from mlx_vlm import load, generate
from mlx_vlm.prompt_utils import apply_chat_template
from mlx_vlm.utils import load_config


MODEL = "mlx-community/Qwen3-VL-2B-Instruct-4bit"
import os

IMAGE = os.environ.get(
    "BASICS_IMAGE_PATH",
    "vlm_tests/images/test_image2.jpg",
)
PROMPT = """
You are transcribing a handwritten student's physics solution from an image.

Your only task is faithful transcription. Do not solve, correct, explain, or diagnose the work.

TRANSCRIPTION RULES:
1. Preserve every visible line in its original order.
2. Put each distinct handwritten line on its own numbered line.
3. Do not combine multiple lines into one step.
4. Do not duplicate any line.
5. Preserve all symbols, operators, numbers, units, and exponents exactly as written.
6. Pay particular attention to distinguishing the handwritten symbols u, 4, t, and the superscript ².
7. If a character or symbol cannot be read confidently, write [unclear] for that part only. Never guess.
8. Do not infer missing symbols or restore a formula from memory.
9. Separate the question from the student's working.
10. The final answer section must contain only the student's explicitly written final answer, not a copy of the entire solution.

Return exactly this structure:

QUESTION:
[transcribe the question]

STUDENT WORK:
1. [first visible line]
2. [second visible line]
Continue in the order written.

FINAL ANSWER:
[final answer as written]

Rules:
- Preserve mathematical symbols, numbers, units, and operators.
- Preserve the order of the student's steps.
- If a symbol, number, word, or equation is genuinely impossible to read,
  write [unclear] instead of guessing.
- Never invent a missing step.
- Never repeat a step.
- Do not continue a calculation that the student did not write.
- Stop immediately after the student's final written answer.
"""

def main():
    print("Loading model...")

    model, processor = load(MODEL)
    config = load_config(MODEL)

    print("Model loaded.")
    print("Processing image...")
    print()

    formatted_prompt = apply_chat_template(
        processor,
        config,
        PROMPT,
        num_images=1,
    )

    result = generate(
        model,
        processor,
        formatted_prompt,
        [IMAGE],
        max_tokens=500,
        temperature=0.0,
        repetition_penalty=1.1,
        verbose=False,
    )

    print("========== QWEN TRANSCRIPTION ==========")
    print(result.text)
    print("=========================================")


if __name__ == "__main__":
    main()