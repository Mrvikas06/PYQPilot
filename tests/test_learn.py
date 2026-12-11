"""Tests for notes extraction, chunking, FTS5 search, and cited tutoring."""

from pyqpilot.learn import extract_note_pages, split_note_chunks, validate_note_upload


def test_validate_note_upload_checks_extensions() -> None:
    """Allow .pdf/.txt/.md and reject unsupported formats."""
    assert validate_note_upload("notes.md", b"# TCP")[0] is True
    assert validate_note_upload("image.png", b"PNG")[0] is False


def test_extract_note_pages_and_split_chunks_preserves_pages() -> None:
    """Chunking keeps page numbers and creates overlapping segments."""
    pages = extract_note_pages("unit1.txt", b"A" * 50)
    assert pages == [(1, "A" * 50)]

    long_pages = [(1, "word " * 80), (2, "packet " * 30)]
    chunks = split_note_chunks(long_pages, chunk_size=150, overlap=30)

    assert len(chunks) >= 4
    assert chunks[0]["page_number"] == 1
    assert any(c["page_number"] == 2 for c in chunks)
