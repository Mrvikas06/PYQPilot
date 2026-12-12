"""Consistent SQLite database backup and restore helpers."""

import sqlite3
from pathlib import Path


def create_backup(db_path: Path, backup_path: Path) -> Path:
    """Create a consistent SQLite backup using the online backup API."""
    if not db_path.exists():
        raise FileNotFoundError(f"Database file not found: {db_path}")
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(backup_path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return backup_path


def verify_sqlite_file(path: Path) -> bool:
    """Return True if path is a valid, intact SQLite database."""
    if not path.exists() or path.stat().st_size == 0:
        return False
    conn = sqlite3.connect(path)
    try:
        row = conn.execute("PRAGMA integrity_check;").fetchone()
        return row is not None and str(row[0]).lower() == "ok"
    except sqlite3.DatabaseError:
        return False
    finally:
        conn.close()


def restore_backup(backup_path: Path, db_path: Path) -> Path:
    """Verify and restore a SQLite backup into db_path."""
    if not verify_sqlite_file(backup_path):
        raise ValueError(f"Backup file is invalid or corrupted: {backup_path}")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(backup_path)
    dst = sqlite3.connect(db_path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return db_path
