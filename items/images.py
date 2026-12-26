"""
items/images.py  -  checking and saving uploaded photos safely.   (PHP: app/services/images.php)

Why so careful? A visitor could upload a file that is NOT really an image (for example a script).
So we:  1) check size and file extension,  2) open it with Pillow to prove it is a real JPG/PNG/WebP,
3) re-encode it (this removes hidden data and GPS/metadata),  4) save it under a random name.
"""
import secrets
from io import BytesIO

from PIL import Image, ImageOps

MAX_BYTES = 2 * 1024 * 1024        # 2 MB per image
MAX_PIXELS = 16_000_000            # 16 megapixels (protects server memory)
MAX_COUNT = 4                      # images per listing
FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}   # real formats we accept -> file extension


def validate_image(upload):
    """Returns an error message, or None if the upload is acceptable. Nothing is saved here."""
    name = upload.name or ""
    label = (name or "An image")[:40]

    if upload.size <= 0 or upload.size > MAX_BYTES:
        return f"{label} is too large (maximum 2 MB per image)."

    extension = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if extension not in ("jpg", "jpeg", "png", "webp"):
        return f"{label} must be a JPG, PNG or WebP image."

    # The REAL type comes from the file's content, not from its name.
    not_valid = f"{label} is not a valid image. Only real JPG, PNG or WebP files are accepted."
    try:
        upload.seek(0)
        image = Image.open(upload)
        real_format = image.format
        width, height = image.size
        image.verify()
    except Exception:
        return not_valid
    finally:
        upload.seek(0)

    if real_format not in FORMATS:
        return not_valid
    if width * height > MAX_PIXELS:
        return f"{label} has too many pixels (maximum 16 megapixels)."
    return None


def validate_all(uploads, already_attached):
    """Checks the count and every file. Returns the first error or None."""
    if already_attached + len(uploads) > MAX_COUNT:
        return (f"A listing can have at most {MAX_COUNT} images in total "
                f"(this one already has {already_attached}).")
    for upload in uploads:
        error = validate_image(upload)
        if error:
            return error
    return None


def process_image(upload):
    """
    Re-encodes the image and returns (file_name, file_bytes).
    The file name is random, so nobody can guess it and the original name is never used.
    """
    upload.seek(0)
    image = Image.open(upload)
    real_format = image.format
    image = ImageOps.exif_transpose(image)     # phone photos store rotation in metadata: apply it first

    output = BytesIO()
    if real_format == "JPEG":
        image.convert("RGB").save(output, "JPEG", quality=85)
    elif real_format == "PNG":
        image.save(output, "PNG", optimize=True)
    else:
        image.save(output, "WEBP", quality=85)

    return secrets.token_hex(16) + "." + FORMATS[real_format], output.getvalue()
