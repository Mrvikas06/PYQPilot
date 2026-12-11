"""Tests for mock paper patterns, topic allocation, generation, and export."""

from pyqpilot.mock import (
    PaperPattern,
    PaperSection,
    allocate_paper_slots,
    default_paper_pattern,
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
