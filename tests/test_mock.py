"""Tests for mock paper patterns, topic allocation, generation, and export."""

import json
from pathlib import Path
from unittest.mock import patch

from pyqpilot.config import Settings
from pyqpilot.llm import OllamaError
from pyqpilot.mock import (
    PaperPattern,
    PaperSection,
    allocate_paper_slots,
    build_mock_paper,
    default_paper_pattern,
    export_mock_markdown,
    generate_slot_with_retry,
    is_valid_mock_question,
    replace_mock_question,
)


def test_default_paper_pattern_is_valid_75_marks() -> None:
    """Default B.Tech pattern sums to 75 marks and passes validation."""
    pattern = default_paper_pattern()
    ok, err = pattern.validate()

    assert ok is True
    assert err == ""
    assert pattern.computed_marks() == 75.0


def test_pattern_validation_rejects_bad_totals_and_counts() -> None:
    """Reject mismatched total marks and pool_count < attempt_count."""
    bad_total = PaperPattern(
        name="Bad Total",
        total_marks=100.0,
        sections=[PaperSection("Sec A", "short", 5, 5, 3.0)],
    )
    ok_total, _ = bad_total.validate()
    assert ok_total is False

    bad_pool = PaperPattern(
        name="Bad Pool",
        total_marks=15.0,
        sections=[PaperSection("Sec A", "short", 5, 3, 3.0)],
    )
    ok_pool, _ = bad_pool.validate()
    assert ok_pool is False


def test_pattern_round_trip_serialization() -> None:
    """Serializing and deserializing a pattern preserves all sections."""
    original = default_paper_pattern()
    restored = PaperPattern.from_dict(original.to_dict())

    assert restored.name == original.name
    assert restored.total_marks == original.total_marks
    assert len(restored.sections) == len(original.sections)


def test_allocate_paper_slots_matches_pattern_marks_and_balances_units() -> None:
    """Allocated slots sum to pattern total marks and cover multiple units."""
    pattern = default_paper_pattern()
    ranked = [
        {
            "topic_id": i,
            "topic_name": f"Topic {i}",
            "unit_number": (i % 4) + 1,
            "score": 1.0 - i * 0.05,
        }
        for i in range(1, 15)
    ]
    slots = allocate_paper_slots(pattern, ranked)
    counted_marks = sum(s["marks"] for s in slots if s["counts_toward_total"])
    units_covered = {s["unit_number"] for s in slots}

    assert len(slots) == 13
    assert counted_marks == 75.0
    assert units_covered == {1, 2, 3, 4}
    topic_ids = [s["topic_id"] for s in slots]
    assert len(topic_ids) == len(set(topic_ids))


def test_is_valid_mock_question_rejects_bad_outputs() -> None:
    """Reject short, AI-refusal, and answer-leaking text."""
    assert is_valid_mock_question("Too short", 3.0)[0] is False
    assert is_valid_mock_question("As an AI, I cannot write exam questions.", 5.0)[0] is False
    assert is_valid_mock_question("Explain TCP congestion control. Answer: AIMD", 10.0)[0] is False
    assert is_valid_mock_question("Explain TCP slow start and congestion avoidance.", 10.0)[0]


def test_generate_slot_with_retry_recovers_after_bad_json() -> None:
    """Retry succeeds when the first model call returns invalid JSON."""
    slot = {"question_number": "1", "topic_name": "TCP", "question_type": "short", "marks": 3.0}
    good = json.dumps({"question_text": "Explain TCP three-way handshake steps.", "marks": 3})
    with patch("pyqpilot.mock.generate_text", side_effect=["not-json", good]):
        res = generate_slot_with_retry(slot, "Computer Networks", use_cache=False)

    assert "three-way handshake" in res["question_text"]


def test_build_mock_paper_replace_and_export(tmp_path: Path) -> None:
    """Build a full mock paper, replace one question, and export Markdown."""
    cfg = Settings("http://localhost:11434", "qwen2.5:7b", 10, tmp_path, tmp_path / "t.db", "GU", 5)
    pattern = default_paper_pattern()
    ranked = [
        {"topic_id": i, "topic_name": f"Topic {i}", "unit_number": (i % 4) + 1, "score": 0.9}
        for i in range(1, 15)
    ]
    fake = json.dumps({"question_text": "Explain sliding window flow control in detail."})
    with patch("pyqpilot.mock.generate_text", return_value=fake):
        paper = build_mock_paper(pattern, ranked, "CN — Computer Networks", settings=cfg)

    assert len(paper["questions"]) == 13
    assert paper["total_marks"] == 75.0
    assert any(q["choice_label"] == "OR — Option B" for q in paper["questions"])

    replacement = json.dumps({"question_text": "Compare Go-Back-N and Selective Repeat ARQ."})
    with patch("pyqpilot.mock.generate_text", return_value=replacement):
        updated = replace_mock_question(paper, "1", "CN — Computer Networks", settings=cfg)

    assert "Go-Back-N" in updated["questions"][0]["question_text"]
    md = export_mock_markdown(updated)
    assert "Section A" in md and "Section B" in md and "75.0" in md


def test_build_mock_paper_uses_fallback_on_ollama_error(tmp_path: Path) -> None:
    """Slow/failing Ollama falls back per slot instead of losing the paper."""
    cfg = Settings("http://localhost:11434", "qwen2.5:7b", 10, tmp_path, tmp_path / "t.db", "GU", 5)
    pattern = PaperPattern(
        name="Mini",
        total_marks=3.0,
        sections=[PaperSection("Sec A", "short", 1, 1, 3.0)],
    )
    ranked = [{"topic_id": 1, "topic_name": "ARP", "unit_number": 2, "score": 0.8}]
    with patch("pyqpilot.mock.generate_text", side_effect=OllamaError("timeout")):
        paper = build_mock_paper(pattern, ranked, "CN", settings=cfg, use_cache=False)

    assert len(paper["questions"]) == 1
    assert paper["questions"][0]["is_fallback"] is True
    assert len(paper["warnings"]) == 1
