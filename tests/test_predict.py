"""Tests for syllabus parsing, topic matching, scoring, and backtesting."""

from pyqpilot.predict import load_syllabus_text, parse_syllabus


def test_load_syllabus_text_decodes_txt() -> None:
    """Plain text syllabus bytes should decode cleanly."""
    text = load_syllabus_text("cn_syllabus.txt", b"Unit 1: Physical Layer\nOSI Model")
    assert "OSI Model" in text


def test_parse_syllabus_extracts_units_and_topics() -> None:
    """Parse Roman and numeric unit headers with comma-separated topics."""
    raw = """
    Unit I: Introduction & Physical Layer
    OSI Reference Model, TCP/IP Suite, Guided Media
    Unit 2: Data Link Layer
    - Framing
    - CRC; Stop and Wait ARQ
    """
    units = parse_syllabus(raw)

    assert len(units) == 2
    assert units[0]["unit_number"] == 1
    assert units[0]["title"] == "Introduction & Physical Layer"
    assert units[0]["topics"] == ["OSI Reference Model", "TCP/IP Suite", "Guided Media"]
    assert units[1]["unit_number"] == 2
    assert units[1]["topics"] == ["Framing", "CRC", "Stop and Wait ARQ"]
