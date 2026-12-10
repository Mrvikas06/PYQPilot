"""Tests for SQLite schema and database helpers."""

import sqlite3
from pathlib import Path

import pytest

from pyqpilot.db import (
    ensure_subject,
    get_connection,
    init_db,
    insert_paper,
    insert_questions,
    list_papers,
    list_questions_for_paper,
    list_subjects,
    replace_reviewed_questions,
)


def test_init_db_creates_expected_tables(tmp_path: Path) -> None:
    """Ensure all core Phase 1 tables are created."""
    conn = get_connection(tmp_path / "test.db")
    init_db(conn)
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    tables = {row["name"] for row in rows}
    conn.close()

    assert {"subjects", "units", "topics", "papers", "questions"} <= tables


def test_ensure_subject_is_idempotent(tmp_path: Path) -> None:
    """Inserting the same subject twice returns the existing row id."""
    conn = get_connection(tmp_path / "test.db")
    init_db(conn)

    first_id = ensure_subject(conn, "cn", "Computer Networks", "Gurugram University", 5)
    second_id = ensure_subject(conn, "CN", "Computer Networks", "Gurugram University", 5)
    subjects = list_subjects(conn)
    conn.close()

    assert first_id == second_id
    assert len(subjects) == 1
    assert subjects[0]["code"] == "CN"


def test_foreign_keys_are_enforced(tmp_path: Path) -> None:
    """Inserting a question for a missing paper must fail."""
    conn = get_connection(tmp_path / "test.db")
    init_db(conn)

    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO questions (paper_id, question_text) VALUES (?, ?)",
            (999, "Explain OSI model layers."),
        )
    conn.close()


def test_replace_reviewed_questions_updates_paper_status(tmp_path: Path) -> None:
    """Saving reviewed questions replaces drafts and marks paper reviewed."""
    conn = get_connection(tmp_path / "test.db")
    init_db(conn)
    sid = ensure_subject(conn, "CN", "Computer Networks", "Gurugram University", 5)
    pid, _ = insert_paper(conn, sid, "cn_2024.pdf", "data/cn_2024.pdf", "abc123", year=2024)
    insert_questions(
        conn,
        pid,
        [{"question_number": "1", "question_text": "Draft question", "marks": 5}],
        reviewed=False,
    )

    saved = replace_reviewed_questions(
        conn,
        pid,
        [
            {
                "question_number": "1(a)",
                "question_text": "Explain TCP congestion control.",
                "marks": 7.5,
                "year": 2024,
                "question_type": "long",
            }
        ],
    )
    questions = list_questions_for_paper(conn, pid)
    papers = list_papers(conn, sid)
    conn.close()

    assert saved == 1
    assert len(questions) == 1
    assert questions[0]["is_reviewed"] == 1
    assert papers[0]["status"] == "reviewed"
