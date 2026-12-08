import os
import secrets
import mimetypes

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible

from .validators import PHOTO_FORMATS
from PIL import Image, UnidentifiedImageError
import io


@deconstructible
class PrivateStorage(FileSystemStorage):
    """Sensitive uploads live outside MEDIA_ROOT and have no public URL."""

    def __init__(self):
        super().__init__(location=str(settings.PRIVATE_MEDIA_ROOT), base_url=None)

    def url(self, name):  # pragma: no cover - guard
        raise ValueError("Private files have no public URL; serve them through an authorised view.")


private_storage = PrivateStorage()


def random_name(prefix: str, ext: str) -> str:
    return f"{prefix}/{secrets.token_hex(16)}{ext}"


def process_upload(upload, *, allow_pdf: bool, max_bytes=5 * 1024 * 1024, max_side=2000):
    """Validate by content (not by filename/Content-Type): images are re-encoded to JPEG (strips EXIF/GPS and any
    embedded payload), PDFs must start with %PDF and are size-capped. Returns (ContentFile, content_type)."""
    if upload.size > max_bytes:
        raise ValidationError("File must be 5 MB or smaller.")
    head = upload.read(8)
    upload.seek(0)
    if allow_pdf and head.startswith(b"%PDF-"):
        data = upload.read()
        upload.seek(0)
        return ContentFile(data), "application/pdf"
    try:
        img = Image.open(upload)
        img.verify()
        upload.seek(0)
        img = Image.open(upload)
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise ValidationError("Upload a JPEG, PNG or WebP image" + (" or a PDF." if allow_pdf else "."))
    if img.format not in PHOTO_FORMATS:
        raise ValidationError("Upload a JPEG, PNG or WebP image" + (" or a PDF." if allow_pdf else "."))
    img = img.convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85, optimize=True)
    return ContentFile(buf.getvalue()), "image/jpeg"
