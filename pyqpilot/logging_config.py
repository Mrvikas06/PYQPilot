"""Local logging configuration for PYQPilot."""

import logging
from pathlib import Path


def configure_logging(log_dir: Path | None = None, level: int = logging.INFO) -> logging.Logger:
    """Configure and return the pyqpilot application logger."""
    logger = logging.getLogger("pyqpilot")
    if logger.handlers:
        return logger

    logger.setLevel(level)
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    if log_dir is not None:
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_dir / "pyqpilot.log", encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def redact_preview(text: str, max_len: int = 80) -> str:
    """Truncate user content before logging to avoid storing private notes."""
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_len:
        return f"<{len(cleaned)} chars>"
    return f"<{len(cleaned)} chars>"
