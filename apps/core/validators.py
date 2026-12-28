import os
from django.conf import settings
from django.core.exceptions import ValidationError

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_DOC_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}


def _validate_file_size(value):
    max_mb = getattr(settings, "UPLOAD_MAX_SIZE_MB", 5)
    max_bytes = max_mb * 1024 * 1024
    if value.size > max_bytes:
        raise ValidationError(f"File size must not exceed {max_mb} MB.")


def validate_image_file(value):
    """Validate uploaded images by extension and max size."""
    ext = os.path.splitext(value.name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError(
            f"Unsupported image format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))}."
        )
    _validate_file_size(value)


def validate_document_file(value):
    """Validate uploaded shop license documents by extension and max size."""
    ext = os.path.splitext(value.name)[1].lower()
    if ext not in ALLOWED_DOC_EXTENSIONS:
        raise ValidationError(
            f"Unsupported document format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_DOC_EXTENSIONS))}."
        )
    _validate_file_size(value)
