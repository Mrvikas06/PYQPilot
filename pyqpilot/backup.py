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
