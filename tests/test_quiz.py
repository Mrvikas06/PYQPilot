"""Tests for quiz generation, grading, mastery scoring, and revision planning."""

import json

from pyqpilot.quiz import (
    compute_topic_mastery,
    grade_choice_answer,
    parse_and_validate_quiz,
)


def test_parse_and_validate_quiz_handles_mcq_and_written() -> None:
    """Validate MCQ options, convert malformed MCQ to written, and drop tiny items."""
    raw = json.dumps(
        {
            "questions": [
                {
                    "question_text": "Which protocol provides reliable delivery?",
                    "question_type": "mcq",
                    "options": ["UDP", "TCP", "IP", "ARP"],
                    "correct_answer": "TCP",
                    "explanation": "TCP uses sequence numbers and ACKs.",
                },
                {
                    "question_text": "Explain Dijkstra's shortest path algorithm.",
                    "question_type": "mcq",
                    "options": [],
                    "correct_answer": "Greedy relaxation.",
                    "explanation": "Uses a priority queue.",
                },
                {"question_text": "hi", "question_type": "written"},
            ]
        }
    )
    items = parse_and_validate_quiz(f"```json\n{raw}\n```")

    assert len(items) == 2
    assert items[0]["question_type"] == "mcq"
    assert items[0]["correct_answer"] == "TCP"
    assert items[1]["question_type"] == "written"
    assert items[1]["options"] == []


def test_grade_choice_answer_is_case_insensitive() -> None:
    """MCQ grading ignores casing and surrounding whitespace."""
    assert grade_choice_answer("TCP", "  tcp ") == {"is_correct": True, "score": 1.0}
    assert grade_choice_answer("TCP", "UDP") == {"is_correct": False, "score": 0.0}


def test_compute_topic_mastery_averages_scores() -> None:
    """Mastery averages scores per topic and defaults unattempted topics to 0."""
    topics = [{"id": 1, "name": "TCP"}, {"id": 2, "name": "DNS"}]
    attempts = [
        {"topic_id": 1, "score": 1.0},
        {"topic_id": 1, "score": 0.5},
    ]
    assert compute_topic_mastery(attempts, topics) == {1: 0.75, 2: 0.0}
