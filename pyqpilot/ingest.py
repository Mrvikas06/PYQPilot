"""PDF upload validation, storage, text extraction, OCR, and question parsing."""

import hashlib
import re
import sqlite3
from pathlib import Path

from pypdf import PdfReader

from pyqpilot.db import insert_paper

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


def sanitize_filename(filename: str) -> str:
    """Keep only safe filename characters."""
    base = Path(filename).name.strip()
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base)
    return cleaned or "paper.pdf"


def save_uploaded_paper(
    conn: sqlite3.Connection,
    data_dir: Path,
    subject_id: int,
    subject_code: str,
    filename: str,
    data: bytes,
    year: int | None = None,
    exam_session: str = "",
) -> tuple[int, Path, bool]:
    """Validate, store on disk, and record an uploaded paper in SQLite."""
    ok, error = validate_pdf_upload(filename, data)
    if not ok:
        raise ValueError(error)

    file_hash = hashlib.sha256(data).hexdigest()
    safe_name = sanitize_filename(filename)
    target_dir = data_dir / "papers" / subject_code.strip().upper()
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / f"{file_hash[:12]}_{safe_name}"

    if not target_path.exists():
        target_path.write_bytes(data)

    paper_id, created = insert_paper(
        conn=conn,
        subject_id=subject_id,
        file_name=safe_name,
        file_path=str(target_path),
        file_hash=file_hash,
        year=year,
        exam_session=exam_session,
    )
    return paper_id, target_path, created


def extract_pdf_text(pdf_path: Path) -> list[str]:
    """Extract embedded text from each page of a PDF."""
    reader = PdfReader(str(pdf_path))
    pages: list[str] = []
    for page in reader.pages:
        text = (page.extract_text() or "").strip()
        pages.append(text)
    return pages


def needs_ocr(pages_text: list[str], min_chars_per_page: int = 40) -> bool:
    """Return True if embedded text is too sparse and OCR is needed."""
    if not pages_text:
        return True
    total_chars = sum(len(page.strip()) for page in pages_text)
    avg_chars = total_chars / len(pages_text)
    return avg_chars < min_chars_per_page
