"""Syllabus parsing, topic matching, scoring, and backtesting for PYQPilot."""

from io import BytesIO
from pathlib import Path

from pypdf import PdfReader


def load_syllabus_text(filename: str, data: bytes) -> str:
    """Load syllabus text from a .txt, .md, or .pdf upload."""
    suffix = Path(filename).suffix.lower()
    if suffix in {".txt", ".md"}:
        return data.decode("utf-8", errors="replace").strip()
    if suffix == ".pdf":
        reader = PdfReader(BytesIO(data))
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
        return "\n".join(p for p in pages if p).strip()
    raise ValueError(f"Unsupported syllabus format '{suffix}'. Use .txt, .md, or .pdf.")
