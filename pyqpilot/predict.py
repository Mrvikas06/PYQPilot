"""Syllabus parsing, topic matching, scoring, and backtesting for PYQPilot."""

import re
from io import BytesIO
from pathlib import Path
from typing import Any

from pypdf import PdfReader


def load_syllabus_text(filename: str, data: bytes) -> str:
    """Load syllabus text from a .txt, .md, or .pdf upload."""
    suffix = Path(filename).suffix.lower()
    if suffix in {".txt", ".md"}:
        return data.decode("utf-8", errors="replace").strip()
    if suffix == ".pdf":
        reader = PdfReader(BytesIO(data))
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
        return "\n".join(p for p in pages if p).strip()
    raise ValueError(f"Unsupported syllabus format '{suffix}'. Use .txt, .md, or .pdf.")


_ROMAN_MAP = {
    "I": 1,
    "II": 2,
    "III": 3,
    "IV": 4,
    "V": 5,
    "VI": 6,
    "VII": 7,
    "VIII": 8,
    "IX": 9,
    "X": 10,
}
_UNIT_RE = re.compile(
    r"^\s*(?:unit|module)\s*[-:.]?\s*(\d+|[ivx]+)\s*[:.\-]?\s*(.*)$",
    re.IGNORECASE,
)


def _parse_unit_number(token: str) -> int:
    upper = token.strip().upper()
    if upper.isdigit():
        return int(upper)
    return _ROMAN_MAP.get(upper, 1)


def _split_topic_items(line: str) -> list[str]:
    cleaned = re.sub(r"^[\s\-*•\d.)]+", "", line).strip()
    if not cleaned:
        return []
    parts = [part.strip(" .:-") for part in re.split(r"[,;\n]+", cleaned)]
    return [part for part in parts if len(part) >= 2]


def parse_syllabus(text: str) -> list[dict[str, Any]]:
    """Parse syllabus text into a list of units with topic names."""
    units: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        match = _UNIT_RE.match(line)
        if match:
            unit_num = _parse_unit_number(match.group(1))
            rest = match.group(2).strip()
            title = rest.split(":", 1)[0].strip() if ":" in rest else rest
            current = {
                "unit_number": unit_num,
                "title": title or f"Unit {unit_num}",
                "weight": 1.0,
                "topics": [],
            }
            units.append(current)
            if ":" in rest:
                for topic in _split_topic_items(rest.split(":", 1)[1]):
                    if topic not in current["topics"]:
                        current["topics"].append(topic)
            continue

        if current is None:
            current = {"unit_number": 1, "title": "Unit 1", "weight": 1.0, "topics": []}
            units.append(current)

        for topic in _split_topic_items(line):
            if topic not in current["topics"]:
                current["topics"].append(topic)

    return [u for u in units if u["topics"] or u["title"]]
