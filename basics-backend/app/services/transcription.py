
import os
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
VLM_PYTHON = PROJECT_ROOT / ".vlm-venv" / "bin" / "python"
TRANSCRIPTION_SCRIPT = PROJECT_ROOT / "test_qwen.py"


def transcribe_image(image_path: str) -> dict:
    """
    Run the existing local Qwen VLM script against one image.

    Returns the transcription without attempting to diagnose or
    correct the student's work.
    """
    image = Path(image_path).resolve()

    if not image.is_file():
        raise FileNotFoundError("The submitted image was not found.")

    if not VLM_PYTHON.is_file():
        raise RuntimeError("The local VLM Python environment was not found.")

    if not TRANSCRIPTION_SCRIPT.is_file():
        raise RuntimeError("The Qwen transcription script was not found.")

    env = os.environ.copy()
    env["BASICS_IMAGE_PATH"] = str(image)

    result = subprocess.run(
        [str(VLM_PYTHON), str(TRANSCRIPTION_SCRIPT)],
        cwd=str(PROJECT_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"Qwen transcription failed: {result.stderr[-2000:]}"
        )

    output = result.stdout
    marker = "========== QWEN TRANSCRIPTION =========="

    if marker not in output:
        raise RuntimeError("Qwen did not return the expected transcription.")

    transcription = output.split(marker, 1)[1]
    transcription = transcription.split(
        "=========================================",
        1,
    )[0].strip()

    return {
        "status": "transcribed",
        "source_image": str(image),
        "transcription": transcription,
        "model": "mlx-community/Qwen3-VL-2B-Instruct-4bit",
    }
