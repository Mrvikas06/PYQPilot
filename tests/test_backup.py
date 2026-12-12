"""Tests for SQLite backup, integrity check, and restore."""

from pathlib import Path

import pytest

from pyqpilot.backup import create_backup, restore_backup, verify_sqlite_file
from pyqpilot.db import ensure_subject, get_connection, init_db, list_subjects


def test_backup_and_restore_preserves_data(tmp_path: Path) -> None:
    """Backing up and restoring a SQLite DB preserves all rows."""
    db_path = tmp_path / "live.db"
    backup_path = tmp_path / "backup.db"
    restored_path = tmp_path / "restored.db"

    conn = get_connection(db_path)
    init_db(conn)
    ensure_subject(conn, "CN", "Computer Networks", "Gurugram University", 5)
    conn.close()

    create_backup(db_path, backup_path)
    assert verify_sqlite_file(backup_path) is True

    restore_backup(backup_path, restored_path)
    conn2 = get_connection(restored_path)
    subjects = list_subjects(conn2)
    conn2.close()

    assert len(subjects) == 1
    assert subjects[0]["code"] == "CN"


def test_restore_rejects_corrupt_backup(tmp_path: Path) -> None:
    """Corrupted backup files must be rejected before overwriting."""
    bad = tmp_path / "corrupt.db"
    bad.write_bytes(b"not a sqlite database")
    assert verify_sqlite_file(bad) is False
    with pytest.raises(ValueError):
        restore_backup(bad, tmp_path / "target.db")
