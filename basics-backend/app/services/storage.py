"""Uploaded script photos.

Every upload is opened as an image and re-encoded as a fresh JPEG before it is
stored. That does three jobs at once:
  * a file that only pretends to be an image (by its name) is rejected;
  * location data and other EXIF metadata from the phone are removed;
  * pages are shrunk to a sensible size, so storage lasts much longer.

Where the bytes go is chosen with BASICS_STORAGE:
  local     a folder (BASICS_UPLOAD_DIR) on a disk that survives restarts
  database  the file_blobs table (for hosts whose disk is wiped on restart)"""

import io
import logging
from datetime import timedelta
from pathlib import Path

from app.core.config import get_settings
from app.core.db import Conn, Database, iso, new_id, now
from app.core.errors import AppError, bad_request

logger = logging.getLogger("basics.storage")

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "MPO", "HEIF"}
MAX_PIXELS = 60_000_000          # refuse "decompression bombs"


def sanitize_image(name: str, data: bytes) -> bytes:
    """Return a clean JPEG of the photo, or raise a 400/413 error."""
    settings = get_settings()

    if not data:
        raise bad_request(f"{name} is empty.")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise AppError(413, f"{name} is larger than {settings.max_upload_mb} MB.")

    try:
        from PIL import Image, ImageOps
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("Pillow is required for uploads: pip install pillow") from exc

    Image.MAX_IMAGE_PIXELS = MAX_PIXELS

    try:
        with Image.open(io.BytesIO(data)) as probe:
            if probe.format not in ALLOWED_FORMATS:
                raise bad_request(f"{name}: upload a JPEG, PNG or WebP photo.")
            probe.verify()

        with Image.open(io.BytesIO(data)) as img:
            img = ImageOps.exif_transpose(img)          # keep the page the right way up
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            side = settings.max_image_side
            if max(img.size) > side:
                img.thumbnail((side, side))
            out = io.BytesIO()
            img.save(out, format="JPEG", quality=85, optimize=True)   # no exif= -> metadata dropped
            return out.getvalue()
    except AppError:
        raise
    except Exception as exc:
        raise bad_request(f"{name} could not be read as an image.") from exc


def save(c: Conn, *, org_id: str, folder_key: str, name: str, data: bytes) -> tuple[str, str]:
    """Store a sanitized image. Returns (storage kind, path or blob id)."""
    settings = get_settings()

    if settings.storage == "database":
        blob_id = new_id()
        c.execute(
            "INSERT INTO file_blobs (id, organization_id, content_type, size, data, created_at) "
            "VALUES (?, ?, 'image/jpeg', ?, ?, ?)",
            (blob_id, org_id, len(data), data, iso()),
        )
        return "database", blob_id

    folder = Path(settings.upload_dir).expanduser().resolve() / org_id / folder_key
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(data)
    try:
        path.chmod(0o600)
    except OSError:  # pragma: no cover
        pass
    return "local", str(path)


def read(db: Database, row: dict) -> bytes:
    """Bytes of one submission_files row."""
    if row.get("storage") == "database":
        blob = db.one("SELECT data FROM file_blobs WHERE id = ?", (row["path"],))
        if blob is None:
            raise FileNotFoundError("That page is no longer stored.")
        return bytes(blob["data"])

    root = Path(get_settings().upload_dir).expanduser().resolve()
    path = Path(row["path"]).resolve()
    if root not in path.parents:
        raise FileNotFoundError("That page is outside the upload folder.")
    return path.read_bytes()


def remove(c: Conn, row: dict) -> None:
    if row.get("storage") == "database":
        c.execute("DELETE FROM file_blobs WHERE id = ?", (row["path"],))
        return
    try:
        path = Path(row["path"])
        path.unlink(missing_ok=True)
        if path.parent.exists() and not any(path.parent.iterdir()):
            path.parent.rmdir()
    except OSError:  # pragma: no cover
        logger.warning("could not delete %s", row["path"])


def remove_for_submission(c: Conn, submission_id: str) -> None:
    for row in c.query("SELECT * FROM submission_files WHERE submission_id = ?", (submission_id,)):
        remove(c, row)


def delete_older_than(db: Database, days: int) -> int:
    """Delete uploaded photos older than the retention period. The diagnosis and
    transcription stay; only the images go."""
    cutoff = iso(now() - timedelta(days=days))
    rows = db.query(
        "SELECT f.* FROM submission_files f JOIN submissions s ON s.id = f.submission_id "
        "WHERE COALESCE(f.created_at, s.submitted_at) < ? AND s.status <> 'processing'",
        (cutoff,),
    )
    if not rows:
        return 0
    with db.tx() as c:
        for row in rows:
            remove(c, row)
            c.execute("DELETE FROM submission_files WHERE id = ?", (row["id"],))
    return len(rows)
