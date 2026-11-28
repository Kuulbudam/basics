"""PDF support: text from PDF notes, and page images from PDF scripts.

The PDF itself is opened by app/services/pdf_worker.py in its own process with a
memory cap and a time limit, so a broken or hostile file cannot hurt the server."""

import base64
import json
import logging
import os
import subprocess
import sys
import threading

from app.core.config import get_settings
from app.core.errors import AppError, bad_request

logger = logging.getLogger("basics.documents")

PDF_MAGIC = b"%PDF-"
WORKER_SECONDS = int(os.getenv("BASICS_PDF_SECONDS", "60"))
WORKER_MEMORY_MB = int(os.getenv("BASICS_PDF_MEMORY_MB", "400"))
# PDFs read at the same moment (each in its own process). Keeps a small server's memory safe.
_SLOTS = threading.BoundedSemaphore(int(os.getenv("BASICS_PDF_CONCURRENCY", "2")))


def is_pdf(name: str, data: bytes) -> bool:
    return data[:1024].lstrip().startswith(PDF_MAGIC) or (name or "").lower().endswith(".pdf")


def _limit_resources():  # pragma: no cover - runs in the child process
    try:
        import resource

        cap = WORKER_MEMORY_MB * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
        resource.setrlimit(resource.RLIMIT_CPU, (WORKER_SECONDS, WORKER_SECONDS + 5))
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))          # it may not write files
    except Exception:
        pass


def _run(name: str, data: bytes, mode: str, limit: int) -> dict:
    settings = get_settings()
    if not data:
        raise bad_request(f"{name} is empty.")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise AppError(413, f"{name} is larger than {settings.max_upload_mb} MB.")
    if not data[:1024].lstrip().startswith(PDF_MAGIC):
        raise bad_request(f"{name} is not a PDF file.")

    if not _SLOTS.acquire(timeout=WORKER_SECONDS):
        raise AppError(503, "Many files are being read right now. Try again in a minute.")
    try:
        done = subprocess.run(
            [sys.executable, "-E", "-s", "-m", "app.services.pdf_worker", mode, str(limit),
             str(settings.max_image_side)],
            input=data, capture_output=True, timeout=WORKER_SECONDS,
            preexec_fn=_limit_resources if os.name == "posix" else None,
            cwd=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
            env={"PATH": os.environ.get("PATH", ""), "PYTHONPATH": os.environ.get("PYTHONPATH", "")},
        )
    except subprocess.TimeoutExpired as exc:
        raise bad_request(f"{name} took too long to read. Try a smaller PDF.") from exc
    finally:
        _SLOTS.release()

    if done.returncode != 0:
        logger.warning("PDF worker failed for %s: %s", name, done.stderr[-300:].decode("utf-8", "replace"))
        raise bad_request(f"{name} could not be read. It may be damaged; try saving it again as a PDF.")

    try:
        result = json.loads(done.stdout)
    except ValueError as exc:
        raise bad_request(f"{name} could not be read.") from exc

    if result.get("error") == "password":
        raise bad_request(f"{name} is protected with a password. Remove the password and upload it again.")
    if result.get("error"):
        raise bad_request(f"{name} is not a valid PDF.")
    return result


def pdf_text(name: str, data: bytes, max_pages: int = 80) -> dict:
    """Text of a PDF's pages. Refuses scanned PDFs (pictures of pages, no text)."""
    result = _run(name, data, "text", max_pages)
    pages = [" ".join((t or "").split()) for t in result.get("text", [])]
    text = "\n\n".join(p for p in pages if p)

    if len(text) < 40:
        raise bad_request(
            f"{name} has no text in it: it looks like a scan or photos of pages. "
            "Type or paste the notes instead, or export the PDF from the original document."
        )
    return {"text": text, "pages": result["pages"], "pages_read": len(pages)}


def pdf_page_images(name: str, data: bytes, max_pages: int = 30) -> list[tuple[str, bytes]]:
    """Each page of a PDF as a JPEG, named like photos would be."""
    result = _run(name, data, "pages", max_pages)
    if result["pages"] > max_pages:
        raise bad_request(f"{name} has {result['pages']} pages. Upload at most {max_pages} pages.")
    stem = os.path.splitext(os.path.basename(name or "script"))[0][:60] or "script"
    return [
        (f"{stem}_p{i:02d}.jpg", base64.b64decode(img))
        for i, img in enumerate(result.get("images", []), start=1)
    ]
