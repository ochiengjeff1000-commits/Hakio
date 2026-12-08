import io
import re

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, UnidentifiedImageError

USERNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.]{2,29}$")
RESERVED_USERNAMES = {
    "admin", "administrator", "root", "support", "help", "hakio", "official", "security", "system",
    "staff", "moderator", "api", "www", "mail", "postmaster", "noreply", "no-reply", "billing", "null",
}
PHOTO_FORMATS = {"JPEG", "PNG", "WEBP"}
PHONE_RE = re.compile(r"^\+?[0-9][0-9 ()\-]{6,19}$")


def validate_username(value: str) -> str:
    value = value.strip()
    if not USERNAME_RE.match(value):
        raise ValidationError(
            "Use 3–30 characters: letters, numbers, underscores or dots, starting with a letter."
        )
    if ".." in value or "__" in value or value.endswith((".", "_")):
        raise ValidationError("Usernames can't contain repeated dots/underscores or end with one.")
    if value.lower() in RESERVED_USERNAMES:
        raise ValidationError("This username is reserved. Choose another.")
    return value


def validate_phone(value: str) -> str:
    value = value.strip()
    if value and not PHONE_RE.match(value):
        raise ValidationError("Enter a valid phone number, for example +254 700 000 000.")
    return value


def process_profile_photo(upload, max_bytes=2 * 1024 * 1024, max_side=512):
    """Validate and re-encode an uploaded image (strips metadata, bounds size). Returns ContentFile."""
    if upload.size > max_bytes:
        raise ValidationError("Profile photo must be 2 MB or smaller.")
    try:
        img = Image.open(upload)
        img.verify()
        upload.seek(0)
        img = Image.open(upload)
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise ValidationError("Upload a valid JPEG, PNG or WebP image.")
    if img.format not in {"JPEG", "PNG", "WEBP"}:
        raise ValidationError("Upload a valid JPEG, PNG or WebP image.")
    img = img.convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88, optimize=True)
    return ContentFile(buf.getvalue(), name="photo.jpg")
