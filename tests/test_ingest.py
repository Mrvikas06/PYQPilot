"""Tests for PDF upload validation, saving, OCR detection, and question splitting."""

import json
from pathlib import Path
from unittest.mock import patch

from pyqpilot.db import ensure_subject, get_connection, init_db
from pyqpilot.ingest import (
    needs_ocr,
    save_uploaded_paper,
    split_paper_questions,
    tag_question_details,
    validate_extracted_questions,
    validate_pdf_upload,
)


def test_validate_pdf_upload_checks_extension_and_magic_bytes() -> None:
    """Reject non-PDF extensions, empty payloads, and invalid headers."""
    assert validate_pdf_upload("cn_2024.pdf", b"%PDF-1.4 body")[0] is True
    assert validate_pdf_upload("notes.txt", b"hello")[0] is False
    assert validate_pdf_upload("empty.pdf", b"")[0] is False
    assert validate_pdf_upload("fake.pdf", b"NOT_A_PDF")[0] is False


def test_save_uploaded_paper_deduplicates_by_hash(tmp_path: Path) -> None:
    """Uploading identical PDF bytes twice for a subject reuses the same paper row."""
    conn = get_connection(tmp_path / "test.db")
    init_db(conn)
    subject_id = ensure_subject(conn, "CN", "Computer Networks", "Gurugram University", 5)

    first_id, path1, created1 = save_uploaded_paper(
        conn, tmp_path, subject_id, "CN", "cn_2024.pdf", b"%PDF-1.4 sample", year=2024
    )
    second_id, path2, created2 = save_uploaded_paper(
        conn, tmp_path, subject_id, "CN", "cn_2024.pdf", b"%PDF-1.4 sample", year=2024
    )
    conn.close()

    assert created1 is True
    assert created2 is False
    assert first_id == second_id
    assert path1 == path2
    assert path1.exists()


def test_needs_ocr_detects_sparse_pages() -> None:
    """Empty or very short pages should trigger OCR fallback."""
    assert needs_ocr([]) is True
    assert needs_ocr(["", "  "]) is True
    assert needs_ocr(["Q1. Explain TCP congestion control in detail with neat diagram."]) is False


def test_split_paper_questions_parses_mocked_model_json() -> None:
    """Split question list from mocked Ollama JSON output."""
    fake_payload = json.dumps(
        {
            "questions": [
                {
                    "question_number": "1(a)",
                    "question_text": "Explain OSI reference model layers.",
                    "marks": 7.5,
                    "question_type": "long",
                },
                {
                    "question_number": "1(b)",
                    "question_text": "Define subnetting with an example.",
                    "marks": 2.5,
                    "question_type": "short",
                },
            ]
        }
    )
    with patch("pyqpilot.ingest.generate_text", return_value=fake_payload):
        questions = split_paper_questions("Q1(a) Explain OSI... Q1(b) Define subnetting...")

    assert len(questions) == 2
    assert questions[0]["question_number"] == "1(a)"
    assert questions[1]["question_type"] == "short"


def test_validate_extracted_questions_filters_invalid_model_output() -> None:
    """Drop empty items, clamp marks, and normalize unknown question types."""
    raw = [
        {"question_number": "1", "question_text": "ok", "marks": 5, "question_type": "short"},
        {
            "question_number": "2",
            "question_text": "Explain sliding window protocol.",
            "marks": 999,
            "question_type": "essay",
            "year": 2024,
        },
    ]
    tagged = tag_question_details(raw, paper_year=2024)
    checked = validate_extracted_questions(tagged)

    assert len(checked) == 1
    assert checked[0]["marks"] == 100.0
    assert checked[0]["question_type"] == "unknown"
    assert checked[0]["year"] == 2024
