"""SQLite database connection and schema management for PYQPilot."""

import sqlite3
from pathlib import Path

from pyqpilot.config import load_settings


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys and row access enabled."""
    target = db_path if db_path is not None else load_settings().db_path
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    # SQLite disables foreign key enforcement per connection by default.
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn
