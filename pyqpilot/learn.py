"""Notes ingestion, FTS5 search, and cited local-Ollama tutoring."""

from pathlib import Path

ALLOWED_NOTE_EXTENSIONS = {".pdf", ".txt", ".md"}
MAX_NOTE_MB = 25


def validate_note_upload(
    filename: str,
    data: bytes,
    max_mb: int = MAX_NOTE_MB,
) -> tuple[bool, str]:
    """Validate an uploaded study note file (.pdf, .txt, .md)."""
    clean_name = Path(filename).name.strip()
    if not clean_name:
        return False, "Missing note file name."
    suffix = Path(clean_name).suffix.lower()
    if suffix not in ALLOWED_NOTE_EXTENSIONS:
        return False, f"{clean_name}: only .pdf, .txt, and .md notes are supported."
    if not data:
        return False, f"{clean_name}: file is empty."
    if len(data) > max_mb * 1024 * 1024:
        return False, f"{clean_name}: exceeds {max_mb} MB limit."
    if suffix == ".pdf" and b"%PDF-" not in data[:1024]:
        return False, f"{clean_name}: invalid PDF header."
    return True, ""
