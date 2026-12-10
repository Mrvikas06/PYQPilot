"""PDF upload validation, storage, text extraction, OCR, and question parsing."""

from pathlib import Path

MAX_UPLOAD_MB = 25


def validate_pdf_upload(
    filename: str, data: bytes, max_mb: int = MAX_UPLOAD_MB
) -> tuple[bool, str]:
    """Validate an uploaded PDF file by extension, size, and magic header."""
    clean_name = Path(filename).name.strip()
    if not clean_name:
        return False, "Missing file name."
    if Path(clean_name).suffix.lower() != ".pdf":
        return False, f"{clean_name}: only .pdf files are supported."
    if not data:
        return False, f"{clean_name}: file is empty."

    max_bytes = max_mb * 1024 * 1024
    if len(data) > max_bytes:
        return False, f"{clean_name}: exceeds {max_mb} MB limit."

    # Check PDF signature within first 1024 bytes to allow leading whitespace.
    if b"%PDF-" not in data[:1024]:
        return False, f"{clean_name}: file does not look like a valid PDF."

    return True, ""
