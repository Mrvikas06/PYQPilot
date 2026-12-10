"""Tests for SQLite schema and database helpers."""

import sqlite3
from pathlib import Path

import pytest

from pyqpilot.db import ensure_subject, get_connection, init_db, list_subjects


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
