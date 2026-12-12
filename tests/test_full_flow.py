"""End-to-end test covering ingest, predict, mock, tutor, and quiz flows."""

import json
from datetime import date
from pathlib import Path
from unittest.mock import patch

from pyqpilot.config import Settings
from pyqpilot.db import (
    get_connection,
    init_db,
    list_attempts,
    list_subject_questions,
    list_topics_for_subject,
    save_attempt,
)
from pyqpilot.learn import answer_question
from pyqpilot.mock import build_mock_paper, default_paper_pattern, export_mock_markdown
from pyqpilot.predict import rank_topics, run_backtest
from pyqpilot.quiz import build_revision_plan, compute_topic_mastery, rank_revision_topics
from pyqpilot.sample import seed_sample_cn_data


def test_full_pyqpilot_flow(tmp_path: Path) -> None:
    """Verify full workflow from sample CN data through revision planning."""
    db_path = tmp_path / "e2e.db"
    cfg = Settings("http://localhost:11434", "qwen2.5:7b", 10, tmp_path, db_path, "GU", 5)

    conn = get_connection(db_path)
    init_db(conn)
    sid = seed_sample_cn_data(conn)

    topics = [dict(r) for r in list_topics_for_subject(conn, sid)]
    questions = [dict(r) for r in list_subject_questions(conn, sid)]
    assert len(topics) == 12
    assert len(questions) == 9

    ranked = rank_topics(questions, topics)
    assert ranked[0]["frequency"] >= 1
    bt = run_backtest(questions, topics, top_k=3)
    assert bt["latest_year"] == 2024

    mock_json = json.dumps({"question_text": "Explain TCP congestion avoidance using AIMD."})
    with patch("pyqpilot.mock.generate_text", return_value=mock_json):
        mock = build_mock_paper(default_paper_pattern(), ranked, "CN", settings=cfg)
    assert mock["total_marks"] == 75.0
    assert "Section A" in export_mock_markdown(mock)

    tutor_json = json.dumps(
        {
            "explanation": "AIMD increases cwnd linearly and halves it on loss.",
            "example": "cwnd drops from 16 to 8 on timeout.",
            "used_outside_knowledge": False,
        }
    )
    with patch("pyqpilot.learn.generate_text", return_value=tutor_json):
        ans = answer_question(conn, sid, "Explain TCP Congestion Control", settings=cfg)
    assert ans["citation_labels"] == ["cn_quick_notes.md — p. 1"]

    top_tid = int(ranked[0]["topic_id"])
    save_attempt(
        conn,
        sid,
        top_tid,
        {"question_text": "Q?", "question_type": "mcq"},
        "wrong",
        False,
        0.0,
    )
    attempts = [dict(r) for r in list_attempts(conn, sid)]
    mastery = compute_topic_mastery(attempts, topics)
    rev = rank_revision_topics(ranked, mastery)
    plan = build_revision_plan(rev, exam_date=date(2026, 12, 30), start_date=date(2026, 12, 12))
    conn.close()

    assert len(plan) == len(topics)
    assert plan[0]["topic_id"] == top_tid
