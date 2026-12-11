"""Notes ingestion, FTS5 search, and cited local-Ollama tutoring."""

from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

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


def extract_note_pages(filename: str, data: bytes) -> list[tuple[int, str]]:
    """Extract (page_number, text) pairs from a note file (.pdf, .txt, .md)."""
    ok, err = validate_note_upload(filename, data)
    if not ok:
        raise ValueError(err)

    suffix = Path(filename).suffix.lower()
    if suffix in {".txt", ".md"}:
        text = data.decode("utf-8", errors="replace").strip()
        return [(1, text)] if text else []

    reader = PdfReader(BytesIO(data))
    pages: list[tuple[int, str]] = []
    for idx, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append((idx, text))
    return pages
