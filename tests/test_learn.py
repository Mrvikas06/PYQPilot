"""Tests for notes extraction, chunking, FTS5 search, and cited tutoring."""

import json
from pathlib import Path
from unittest.mock import patch

from pyqpilot.config import Settings
from pyqpilot.db import delete_note, ensure_subject, get_connection, init_db
from pyqpilot.learn import (
    answer_question,
    clean_fts_query,
    extract_note_pages,
    format_citations,
    format_tutor_answer,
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


def test_answer_question_returns_deduplicated_citations(tmp_path: Path) -> None:
    """Tutor answers include page citations and formatted examples."""
    conn = get_connection(tmp_path / "test.db")
    init_db(conn)
    sid = ensure_subject(conn, "CN", "Computer Networks", "Gurugram University", 5)
    ingest_note(conn, sid, "tcp.md", b"TCP congestion window grows slowly during slow start.")

    cfg = Settings("http://localhost:11434", "qwen2.5:7b", 10, tmp_path, tmp_path / "t.db", "GU", 5)
    fake_json = json.dumps(
        {
            "explanation": "Slow start doubles cwnd each RTT until threshold.",
            "example": "cwnd goes 1 -> 2 -> 4 -> 8 MSS.",
            "used_outside_knowledge": False,
        }
    )
    with patch("pyqpilot.learn.generate_text", return_value=fake_json):
        res = answer_question(conn, sid, "Explain TCP slow start", settings=cfg)
    conn.close()

    assert res["citation_labels"] == ["tcp.md — p. 1"]
    assert res["used_outside_knowledge"] is False
    rendered = format_tutor_answer(res)
    assert "Slow start doubles" in rendered
    assert "Simple Example" in rendered
    assert format_citations([{"file_name": "a.pdf", "page_number": 2}] * 2) == ["a.pdf — p. 2"]


def test_answer_question_handles_empty_note_results(tmp_path: Path) -> None:
    """Empty search results clearly flag outside knowledge instead of failing."""
    conn = get_connection(tmp_path / "test.db")
    init_db(conn)
    sid = ensure_subject(conn, "CN", "Computer Networks", "Gurugram University", 5)

    cfg = Settings("http://localhost:11434", "qwen2.5:7b", 10, tmp_path, tmp_path / "t.db", "GU", 5)
    fake_json = json.dumps(
        {
            "explanation": "BGP is an inter-domain routing protocol.",
            "example": "AS 100 exchanges prefixes with AS 200.",
            "used_outside_knowledge": True,
        }
    )
    with patch("pyqpilot.learn.generate_text", return_value=fake_json):
        res = answer_question(conn, sid, "Explain BGP", settings=cfg)
    conn.close()

    assert res["citation_labels"] == []
    assert res["used_outside_knowledge"] is True
    assert "Outside your notes" in res["notice"]


def test_answer_question_caches_repeated_queries(tmp_path: Path) -> None:
    """Second identical question uses cached tutor answer without calling Ollama."""
    conn = get_connection(tmp_path / "test.db")
    init_db(conn)
    sid = ensure_subject(conn, "CN", "Computer Networks", "Gurugram University", 5)
    ingest_note(conn, sid, "udp.txt", b"UDP is connectionless and has minimal header overhead.")
    cfg = Settings("http://localhost:11434", "qwen2.5:7b", 10, tmp_path, tmp_path / "t.db", "GU", 5)
    fake_json = json.dumps(
        {
            "explanation": "UDP sends datagrams without a handshake.",
            "example": "DNS queries commonly use UDP.",
            "used_outside_knowledge": False,
        }
    )
    with patch("pyqpilot.learn.generate_text", return_value=fake_json) as mocked:
        first = answer_question(conn, sid, "Why use UDP?", settings=cfg)
        second = answer_question(conn, sid, "Why use UDP?", settings=cfg)
    conn.close()

    assert mocked.call_count == 1
    assert first["explanation"] == second["explanation"]
