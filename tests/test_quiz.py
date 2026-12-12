"""Tests for quiz generation, grading, mastery scoring, and revision planning."""

import json
from datetime import date

from pyqpilot.quiz import (
    build_revision_plan,
    compute_topic_mastery,
    grade_choice_answer,
    is_past_exam_date,
    parse_and_validate_quiz,
    rank_revision_topics,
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


def test_wrong_answers_reorder_revision_plan_and_fit_dates() -> None:
    """Lower mastery raises revision priority, and dates stay before exam day."""
    ranked = [
        {"topic_id": 1, "topic_name": "OSI Model", "score": 0.8},
        {"topic_id": 2, "topic_name": "TCP Congestion", "score": 0.8},
    ]
    # Topic 1 mastered (1.0), Topic 2 missed (0.0) -> Topic 2 comes first!
    rev = rank_revision_topics(ranked, {1: 1.0, 2: 0.0})
    assert [t["topic_id"] for t in rev] == [2, 1]

    start = date(2026, 12, 10)
    exam = date(2026, 12, 13)
    plan = build_revision_plan(rev, exam_date=exam, start_date=start)

    assert len(plan) == 2
    assert plan[0]["topic_name"] == "TCP Congestion"
    assert plan[0]["task_date"] == "2026-12-10"
    assert plan[1]["task_date"] == "2026-12-11"


def test_build_revision_plan_handles_past_exam_date() -> None:
    """Past exam dates clamp all tasks to start_date without failing."""
    today = date(2026, 12, 10)
    past = date(2026, 12, 5)
    assert is_past_exam_date(past, today=today) is True
    plan = build_revision_plan(
        [{"topic_id": 1, "topic_name": "ARP"}],
        exam_date=past,
        start_date=today,
    )
    assert plan[0]["task_date"] == "2026-12-10"
