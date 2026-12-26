"""
claims/evidence_files.py  -  the optional proof file of a claim (photo or PDF).
(PHP: app/services/evidence_files.php)

These files are PRIVATE: they are saved in private_storage/evidence/ (outside the public folders)
and can only be opened through the evidence_file view, which checks who is asking.
"""
import secrets
from pathlib import Path

from django.conf import settings

from items.images import MAX_BYTES, process_image, validate_image


def evidence_dir():
    folder = Path(settings.PRIVATE_EVIDENCE_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _is_pdf(upload):
    return (upload.name or "").lower().endswith(".pdf")


def proof_validate(upload):
    """Error message or None. Images use the same checks as listing photos; PDFs are checked by content."""
    if not _is_pdf(upload):
        return validate_image(upload)

    label = (upload.name or "The file")[:40]
    if upload.size <= 0 or upload.size > MAX_BYTES:
        return f"{label} is too large (maximum 2 MB)."
    upload.seek(0)
    header = upload.read(5)
    upload.seek(0)
    if header != b"%PDF-":
        return f"{label} is not a valid PDF."
    return None


def proof_store(upload):
    """Saves the validated file under a random name and returns that name."""
    folder = evidence_dir()
    if _is_pdf(upload):
        name = secrets.token_hex(16) + ".pdf"
        upload.seek(0)
        (folder / name).write_bytes(upload.read())
        return name
    name, data = process_image(upload)        # images are re-encoded, like public photos
    (folder / name).write_bytes(data)
    return name


def proof_delete(name):
    """Removes a stored file again (used when the database step fails after the file was written)."""
    (evidence_dir() / Path(name).name).unlink(missing_ok=True)
