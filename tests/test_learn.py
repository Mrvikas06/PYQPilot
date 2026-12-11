"""Tests for notes extraction, chunking, FTS5 search, and cited tutoring."""

from pathlib import Path

from pyqpilot.db import delete_note, ensure_subject, get_connection, init_db
from pyqpilot.learn import (
    clean_fts_query,
    extract_note_pages,
    ingest_note,
    search_notes,
    split_note_chunks,
    validate_note_upload,
)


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


def test_clean_fts_query_strips_special_syntax() -> None:
    """FTS5 special characters should be safely sanitized."""
    query = clean_fts_query('What is "TCP/IP" (SYN-ACK): *?')
    assert '"tcp"' in query
    assert '"syn"' in query
    assert "*" not in query


def test_ingest_and_search_notes_returns_ranked_chunks(tmp_path: Path) -> None:
    """Indexed notes are searchable via FTS5 with filename and page number."""
    conn = get_connection(tmp_path / "test.db")
    init_db(conn)
    sid = ensure_subject(conn, "CN", "Computer Networks", "Gurugram University", 5)

    ingest_note(
        conn,
        sid,
        "transport.md",
        b"TCP uses a three-way handshake (SYN, SYN-ACK, ACK) to establish connections.",
    )
    ingest_note(
        conn,
        sid,
        "routing.md",
        b"Dijkstra algorithm computes shortest paths in link-state routing.",
    )

    hits = search_notes(conn, sid, "How does TCP handshake work?")
    conn.close()

    assert len(hits) == 1
    assert hits[0]["file_name"] == "transport.md"
    assert hits[0]["page_number"] == 1


def test_delete_note_removes_chunks_from_fts_index(tmp_path: Path) -> None:
    """Deleting a note removes its chunks from FTS5 search results."""
    conn = get_connection(tmp_path / "test.db")
    init_db(conn)
    sid = ensure_subject(conn, "CN", "Computer Networks", "Gurugram University", 5)
    note_id, _, _ = ingest_note(conn, sid, "arp.txt", b"ARP maps IP addresses to MAC addresses.")
    assert len(search_notes(conn, sid, "ARP MAC")) == 1

    delete_note(conn, note_id)
    assert search_notes(conn, sid, "ARP MAC") == []
    conn.close()
