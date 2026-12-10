"""PDF upload validation, storage, text extraction, OCR, and question parsing."""

import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
import pytesseract
from pypdf import PdfReader

from pyqpilot.config import Settings
from pyqpilot.db import insert_paper
from pyqpilot.llm import generate_text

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


def ocr_pdf_pages(pdf_path: Path, scale: float = 2.0) -> list[str]:
    """Render each PDF page and run Tesseract OCR."""
    doc = pdfium.PdfDocument(str(pdf_path))
    pages: list[str] = []
    try:
        for index in range(len(doc)):
            page = doc[index]
            bitmap = page.render(scale=scale)
            pil_image = bitmap.to_pil()
            try:
                text = pytesseract.image_to_string(pil_image)
            except pytesseract.TesseractNotFoundError as exc:
                raise RuntimeError(
                    "Tesseract OCR binary not found. Install Tesseract and add it to PATH."
                ) from exc
            pages.append(text.strip())
    finally:
        doc.close()
    return pages


def read_paper_text(pdf_path: Path) -> tuple[str, bool]:
    """Extract paper text using pypdf, falling back to Tesseract OCR for scans."""
    pages = extract_pdf_text(pdf_path)
    if not needs_ocr(pages):
        return "\n\n".join(pages).strip(), False

    ocr_pages = ocr_pdf_pages(pdf_path)
    return "\n\n".join(ocr_pages).strip(), True


def split_paper_questions(
    raw_text: str,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """Use local Ollama to split raw exam paper text into question dicts."""
    cleaned = raw_text.strip()
    if not cleaned:
        return []

    system = (
        "You extract exam questions from B.Tech university question papers. "
        "Return ONLY valid JSON: a JSON object with a single key 'questions' "
        "containing a list of objects with keys: "
        "question_number (string), question_text (string), marks (number), "
        "question_type (one of 'short', 'long', 'mcq', 'numerical', 'unknown')."
    )
    prompt = f"Split this exam paper into individual questions:\n\n{cleaned[:12000]}"
    raw_json = generate_text(prompt=prompt, system=system, json_mode=True, settings=settings)
    parsed = json.loads(raw_json)
    if isinstance(parsed, dict) and isinstance(parsed.get("questions"), list):
        return [item for item in parsed["questions"] if isinstance(item, dict)]
    if isinstance(parsed, list):
        return [item for item in parsed if isinstance(item, dict)]
    return []


def tag_question_details(
    questions: list[dict[str, Any]],
    paper_year: int | None = None,
) -> list[dict[str, Any]]:
    """Fill missing year, marks, and question_type tags on extracted questions."""
    tagged: list[dict[str, Any]] = []
    for index, raw in enumerate(questions, start=1):
        item = dict(raw)
        item["question_number"] = str(item.get("question_number") or index).strip()
        item["question_text"] = str(item.get("question_text") or "").strip()

        raw_marks = item.get("marks", 0)
        try:
            marks = float(raw_marks) if raw_marks is not None else 0.0
        except (TypeError, ValueError):
            marks = 0.0
        item["marks"] = max(0.0, marks)

        q_year = item.get("year") or paper_year
        item["year"] = int(q_year) if q_year is not None else None

        q_type = str(item.get("question_type") or "unknown").strip().lower()
        if q_type == "unknown" and marks > 0:
            # Standard university papers use <=4 marks for short and >=5 for long answers.
            q_type = "short" if marks <= 4 else "long"
        item["question_type"] = q_type
        tagged.append(item)
    return tagged


VALID_QUESTION_TYPES = {"short", "long", "mcq", "numerical", "unknown"}


def validate_extracted_questions(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate and sanitize model-extracted question records before saving."""
    validated: list[dict[str, Any]] = []
    for item in questions:
        text = str(item.get("question_text") or "").strip()
        if len(text) < 5:
            continue

        try:
            marks = float(item.get("marks", 0))
        except (TypeError, ValueError):
            marks = 0.0
        marks = max(0.0, min(100.0, marks))

        q_type = str(item.get("question_type") or "unknown").strip().lower()
        if q_type not in VALID_QUESTION_TYPES:
            q_type = "unknown"

        year_val = item.get("year")
        year = int(year_val) if isinstance(year_val, int) and 2000 <= year_val <= 2035 else None

        validated.append(
            {
                "question_number": str(item.get("question_number") or "").strip(),
                "question_text": text,
                "marks": marks,
                "year": year,
                "question_type": q_type,
            }
        )
    return validated
