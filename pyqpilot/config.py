"""Environment configuration loader for PYQPilot."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    ollama_base_url: str
    ollama_model: str
    ollama_timeout_seconds: int
    data_dir: Path
    db_path: Path
    university: str
    semester: int


def load_settings(env_path: Path | None = None) -> Settings:
    """Load settings from .env (if present) and environment variables."""
    # Load local overrides without overwriting variables already set in the process.
    load_dotenv(dotenv_path=env_path, override=False)

    data_dir = Path(os.getenv("PYQPILOT_DATA_DIR", "data"))
    db_path = Path(os.getenv("PYQPILOT_DB_PATH", str(data_dir / "pyqpilot.db")))
    timeout_raw = os.getenv("OLLAMA_TIMEOUT_SECONDS", "60")
    semester_raw = os.getenv("PYQPILOT_SEMESTER", "5")

    return Settings(
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/"),
        ollama_model=os.getenv("OLLAMA_MODEL", "qwen2.5:7b"),
        ollama_timeout_seconds=max(5, int(timeout_raw)),
        data_dir=data_dir,
        db_path=db_path,
        university=os.getenv("PYQPILOT_UNIVERSITY", "Gurugram University"),
        semester=int(semester_raw),
    )
