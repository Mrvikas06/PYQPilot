"""Tests for syllabus parsing, topic matching, scoring, and backtesting."""

from pyqpilot.predict import (
    compute_recency_scores,
    count_topic_frequency,
    find_repeated_questions,
    load_syllabus_text,
    match_question_to_topic,
    parse_syllabus,
    rank_topics,
    run_backtest,
)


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


def test_match_question_to_topic_picks_best_overlap() -> None:
    """Match a question to the syllabus topic with strongest overlap."""
    topics = [
        {"id": 1, "name": "OSI Reference Model"},
        {"id": 2, "name": "Sliding Window Protocol"},
    ]
    assert match_question_to_topic("Explain Sliding Window Protocol with diagram.", topics) == 2
    assert match_question_to_topic("Discuss quantum entanglement.", topics) is None


def test_find_repeated_questions_groups_near_duplicates() -> None:
    """Group paraphrased repeats across papers while leaving unique items out."""
    questions = [
        {"id": 1, "year": 2021, "question_text": "Explain TCP three way handshake."},
        {"id": 2, "year": 2022, "question_text": "Define distance vector routing."},
        {"id": 3, "year": 2024, "question_text": "Explain the TCP three way handshake in detail."},
    ]
    groups = find_repeated_questions(questions)

    assert len(groups) == 1
    assert [item["id"] for item in groups[0]] == [1, 3]


def test_count_topic_frequency_includes_zero_hit_topics() -> None:
    """Every syllabus topic appears in frequency counts, even with zero questions."""
    topics = [{"id": 1, "name": "OSI"}, {"id": 2, "name": "ARP"}]
    questions = [
        {"id": 10, "topic_id": 1},
        {"id": 11, "topic_id": 1},
        {"id": 12, "topic_id": None},
    ]
    counts = count_topic_frequency(questions, topics)

    assert counts == {1: 2, 2: 0}


def test_compute_recency_scores_prefers_recent_appearances() -> None:
    """Topic asked in 2024 outscores topic asked only in 2020."""
    topics = [{"id": 1, "name": "Old Topic"}, {"id": 2, "name": "Recent Topic"}]
    questions = [
        {"id": 1, "topic_id": 1, "year": 2020},
        {"id": 2, "topic_id": 2, "year": 2024},
    ]
    scores = compute_recency_scores(questions, topics)

    assert scores[2] == 1.0
    assert scores[1] < scores[2]


def test_rank_topics_combines_signals_and_keeps_all_topics() -> None:
    """All syllabus topics are ranked with evidence and zero-hit topics at bottom."""
    topics = [
        {"id": 1, "name": "Routing", "unit_number": 3, "unit_title": "Network"},
        {"id": 2, "name": "CRC", "unit_number": 2, "unit_title": "Data Link"},
        {"id": 3, "name": "Unused", "unit_number": 1, "unit_title": "Intro"},
    ]
    questions = [
        {"id": 10, "topic_id": 1, "year": 2024, "marks": 10, "question_text": "Explain routing."},
        {"id": 11, "topic_id": 1, "year": 2023, "marks": 10, "question_text": "OSPF routing."},
        {"id": 12, "topic_id": 2, "year": 2021, "marks": 2, "question_text": "Define CRC."},
    ]
    ranked = rank_topics(questions, topics)

    assert [r["topic_id"] for r in ranked] == [1, 2, 3]
    assert ranked[0]["frequency"] == 2
    assert len(ranked[0]["evidence"]) == 2
    assert ranked[2]["frequency"] == 0


def test_rank_topics_handles_missing_years() -> None:
    """Ranking still succeeds when all or some questions are missing year tags."""
    topics = [
        {"id": 1, "name": "TCP", "unit_number": 4},
        {"id": 2, "name": "UDP", "unit_number": 4},
    ]
    questions = [
        {"id": 1, "topic_id": 1, "year": None, "marks": 10, "question_text": "Explain TCP."},
        {"id": 2, "topic_id": 2, "year": None, "marks": 2, "question_text": "Define UDP."},
    ]
    ranked = rank_topics(questions, topics)

    assert [r["topic_id"] for r in ranked] == [1, 2]
    assert ranked[0]["recency_score"] == 0.0


def test_backtest_beats_plain_frequency_baseline() -> None:
    """Weighted scoring outperforms plain frequency on a hidden latest paper."""
    topics = [
        {"id": 1, "name": "Legacy Modems", "unit_number": 1},
        {"id": 2, "name": "TCP Congestion", "unit_number": 4},
        {"id": 3, "name": "OSPF Routing", "unit_number": 3},
    ]
    questions = [
        # Legacy Modems appeared 3 times in 2018-2019 as 2-mark questions.
        {"id": 1, "topic_id": 1, "year": 2018, "marks": 2},
        {"id": 2, "topic_id": 1, "year": 2018, "marks": 2},
        {"id": 3, "topic_id": 1, "year": 2019, "marks": 2},
        # TCP Congestion & OSPF Routing appeared recently (2022-2023) with high marks.
        {"id": 4, "topic_id": 2, "year": 2022, "marks": 10},
        {"id": 5, "topic_id": 2, "year": 2023, "marks": 10},
        {"id": 6, "topic_id": 3, "year": 2022, "marks": 10},
        {"id": 7, "topic_id": 3, "year": 2023, "marks": 10},
        # Hidden 2024 paper asks TCP Congestion & OSPF Routing.
        {"id": 8, "topic_id": 2, "year": 2024, "marks": 10},
        {"id": 9, "topic_id": 3, "year": 2024, "marks": 10},
    ]
    result = run_backtest(questions, topics, top_k=2)

    assert result["latest_year"] == 2024
    assert result["model_hit_rate"] == 1.0
    assert result["baseline_hit_rate"] == 0.5
    assert result["beats_baseline"] is True
