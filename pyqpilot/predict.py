"""Syllabus parsing, topic matching, scoring, and backtesting for PYQPilot."""

import re
import sqlite3
from io import BytesIO
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from pyqpilot.db import list_subject_questions, list_topics_for_subject, update_question_topic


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


_STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "in",
    "of",
    "to",
    "on",
    "an",
    "is",
    "detail",
    "explain",
    "define",
    "what",
    "are",
    "how",
    "why",
    "write",
    "short",
    "note",
    "notes",
    "describe",
    "compare",
    "between",
    "difference",
    "briefly",
}


def _tokenize(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if len(w) >= 2 and w not in _STOPWORDS}


def match_question_to_topic(
    question_text: str,
    topics: list[dict[str, Any]],
) -> int | None:
    """Return the best matching topic id for a question, or None if no match."""
    q_lower = question_text.lower()
    q_tokens = _tokenize(question_text)
    if not q_tokens:
        return None

    best_id: int | None = None
    best_score = 0.0
    for topic in topics:
        t_name = str(topic["name"]).strip()
        if not t_name:
            continue
        t_lower = t_name.lower()
        t_tokens = _tokenize(t_name)
        if not t_tokens:
            continue

        # Exact phrase match gets a strong boost over simple word overlap.
        overlap = len(q_tokens & t_tokens) / len(t_tokens)
        score = overlap + (1.0 if t_lower in q_lower else 0.0)
        if overlap >= 0.4 and score > best_score:
            best_score = score
            best_id = int(topic["id"])
    return best_id


def match_subject_questions(conn: sqlite3.Connection, subject_id: int) -> int:
    """Auto-match unmatched questions for a subject to syllabus topics."""
    topics = [dict(row) for row in list_topics_for_subject(conn, subject_id)]
    if not topics:
        return 0

    matched = 0
    for row in list_subject_questions(conn, subject_id):
        if row["topic_id"] is not None:
            continue
        topic_id = match_question_to_topic(str(row["question_text"]), topics)
        if topic_id is not None:
            update_question_topic(conn, int(row["id"]), topic_id)
            matched += 1
    return matched


def get_unmatched_questions(conn: sqlite3.Connection, subject_id: int) -> list[dict[str, Any]]:
    """Return questions for a subject that are not yet linked to a syllabus topic."""
    return [
        dict(row)
        for row in list_subject_questions(conn, subject_id)
        if row["topic_id"] is None
    ]


def _question_similarity(text_a: str, text_b: str) -> float:
    tokens_a = _tokenize(text_a)
    tokens_b = _tokenize(text_b)
    if not tokens_a or not tokens_b:
        return 0.0
    union = tokens_a | tokens_b
    return len(tokens_a & tokens_b) / len(union)


def find_repeated_questions(
    questions: list[dict[str, Any]],
    threshold: float = 0.65,
) -> list[list[dict[str, Any]]]:
    """Group near-duplicate questions appearing across papers."""
    groups: list[list[dict[str, Any]]] = []
    used: set[int] = set()

    for idx, q in enumerate(questions):
        if idx in used:
            continue
        group = [q]
        text_a = str(q.get("question_text", ""))
        for other_idx in range(idx + 1, len(questions)):
            if other_idx in used:
                continue
            text_b = str(questions[other_idx].get("question_text", ""))
            if _question_similarity(text_a, text_b) >= threshold:
                group.append(questions[other_idx])
                used.add(other_idx)
        if len(group) > 1:
            used.add(idx)
            groups.append(group)
    return groups


def count_topic_frequency(
    questions: list[dict[str, Any]],
    topics: list[dict[str, Any]],
) -> dict[int, int]:
    """Count how many past questions map to each syllabus topic id."""
    counts = {int(t["id"]): 0 for t in topics}
    for q in questions:
        tid = q.get("topic_id")
        if tid is not None and int(tid) in counts:
            counts[int(tid)] += 1
    return counts


def compute_recency_scores(
    questions: list[dict[str, Any]],
    topics: list[dict[str, Any]],
    latest_year: int | None = None,
    decay: float = 0.7,
) -> dict[int, float]:
    """Score topics higher when they appeared in more recent exam years."""
    scores = {int(t["id"]): 0.0 for t in topics}
    years = [int(q["year"]) for q in questions if q.get("year") is not None]
    ref_year = latest_year if latest_year is not None else (max(years) if years else None)
    if ref_year is None:
        return scores

    for q in questions:
        tid = q.get("topic_id")
        q_year = q.get("year")
        if tid is None or int(tid) not in scores:
            continue
        if q_year is None:
            # Questions with unknown year receive a neutral middle weight.
            scores[int(tid)] += 0.5
            continue
        age = max(0, ref_year - int(q_year))
        scores[int(tid)] += decay**age

    max_score = max(scores.values(), default=0.0)
    if max_score > 0:
        return {tid: val / max_score for tid, val in scores.items()}
    return scores


def compute_marks_scores(
    questions: list[dict[str, Any]],
    topics: list[dict[str, Any]],
) -> dict[int, float]:
    """Score topics by total marks carried in past papers, normalized to 0..1."""
    totals = {int(t["id"]): 0.0 for t in topics}
    for q in questions:
        tid = q.get("topic_id")
        if tid is None or int(tid) not in totals:
            continue
        totals[int(tid)] += float(q.get("marks", 0) or 0)

    max_marks = max(totals.values(), default=0.0)
    if max_marks > 0:
        return {tid: val / max_marks for tid, val in totals.items()}
    return totals


def compute_gap_scores(
    questions: list[dict[str, Any]],
    topics: list[dict[str, Any]],
    latest_year: int | None = None,
) -> dict[int, float]:
    """Boost recurring topics that were skipped in the most recent exam(s)."""
    last_seen: dict[int, int] = {}
    years = [int(q["year"]) for q in questions if q.get("year") is not None]
    ref_year = latest_year if latest_year is not None else (max(years) if years else None)

    scores = {int(t["id"]): 0.0 for t in topics}
    if ref_year is None:
        return scores

    for q in questions:
        tid = q.get("topic_id")
        q_year = q.get("year")
        if tid is None or q_year is None or int(tid) not in scores:
            continue
        t_id = int(tid)
        y = int(q_year)
        if t_id not in last_seen or y > last_seen[t_id]:
            last_seen[t_id] = y

    for t_id, seen_year in last_seen.items():
        gap = max(0, ref_year - seen_year)
        # Topics skipped for 1-3 years get a bounded overdue boost.
        scores[t_id] = min(1.0, gap / 3.0)
    return scores


def compute_syllabus_weights(topics: list[dict[str, Any]]) -> dict[int, float]:
    """Normalize syllabus_weight values across all topics to 0..1."""
    raw = {int(t["id"]): max(0.0, float(t.get("syllabus_weight", 1.0) or 1.0)) for t in topics}
    max_w = max(raw.values(), default=0.0)
    if max_w > 0:
        return {tid: val / max_w for tid, val in raw.items()}
    return raw


DEFAULT_SCORE_WEIGHTS = {
    "frequency": 0.30,
    "recency": 0.25,
    "marks": 0.20,
    "gap": 0.15,
    "syllabus": 0.10,
}


def rank_topics(
    questions: list[dict[str, Any]],
    topics: list[dict[str, Any]],
    latest_year: int | None = None,
    weights: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    """Rank all syllabus topics by combining frequency, recency, marks, gap, and syllabus."""
    if not topics:
        return []

    w = {**DEFAULT_SCORE_WEIGHTS, **(weights or {})}
    freq_counts = count_topic_frequency(questions, topics)
    max_freq = max(freq_counts.values(), default=0)
    freq_norm = {
        tid: (cnt / max_freq if max_freq > 0 else 0.0) for tid, cnt in freq_counts.items()
    }
    recency = compute_recency_scores(questions, topics, latest_year=latest_year)
    marks = compute_marks_scores(questions, topics)
    gap = compute_gap_scores(questions, topics, latest_year=latest_year)
    syllabus = compute_syllabus_weights(topics)

    evidence_by_topic: dict[int, list[dict[str, Any]]] = {int(t["id"]): [] for t in topics}
    for q in questions:
        tid = q.get("topic_id")
        if tid is not None and int(tid) in evidence_by_topic:
            evidence_by_topic[int(tid)].append(q)

    ranked: list[dict[str, Any]] = []
    for t in topics:
        tid = int(t["id"])
        combined = (
            w["frequency"] * freq_norm[tid]
            + w["recency"] * recency[tid]
            + w["marks"] * marks[tid]
            + w["gap"] * gap[tid]
            + w["syllabus"] * syllabus[tid]
        )
        ranked.append(
            {
                "topic_id": tid,
                "topic_name": t["name"],
                "unit_number": t.get("unit_number", 1),
                "unit_title": t.get("unit_title", ""),
                "frequency": freq_counts[tid],
                "frequency_score": round(freq_norm[tid], 3),
                "recency_score": round(recency[tid], 3),
                "marks_score": round(marks[tid], 3),
                "gap_score": round(gap[tid], 3),
                "syllabus_score": round(syllabus[tid], 3),
                "score": round(combined, 4),
                "evidence": evidence_by_topic[tid],
            }
        )

    ranked.sort(key=lambda item: (-item["score"], -item["frequency"], item["unit_number"]))
    return ranked


def check_data_sufficiency(
    questions: list[dict[str, Any]],
    paper_count: int,
    min_papers: int = 3,
    min_matched_ratio: float = 0.5,
) -> list[str]:
    """Return warning messages when data is too thin for reliable topic ranking."""
    warnings: list[str] = []
    if paper_count < min_papers:
        warnings.append(
            f"Thin data: only {paper_count} paper(s) uploaded. Upload at least {min_papers} "
            "papers for steadier rankings."
        )
    if not questions:
        warnings.append("No questions extracted yet for this subject.")
        return warnings

    matched = sum(1 for q in questions if q.get("topic_id") is not None)
    ratio = matched / len(questions)
    if ratio < min_matched_ratio:
        warnings.append(
            f"Only {matched}/{len(questions)} questions are matched to syllabus topics. "
            "Review topic matches for better accuracy."
        )
    return warnings


def split_latest_paper(
    questions: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int | None]:
    """Hold out the latest exam year's questions for backtesting."""
    years = [int(q["year"]) for q in questions if q.get("year") is not None]
    if len(set(years)) < 2:
        return questions, [], (max(years) if years else None)

    latest_year = max(years)
    train = [q for q in questions if q.get("year") != latest_year]
    hidden = [q for q in questions if q.get("year") == latest_year]
    return train, hidden, latest_year


def _hit_rate_for_order(
    predicted_ids: list[int],
    actual_ids: set[int],
    top_k: int,
) -> tuple[int, float]:
    if not actual_ids or top_k <= 0:
        return 0, 0.0
    top_slice = predicted_ids[:top_k]
    hits = sum(1 for tid in top_slice if tid in actual_ids)
    denom = min(top_k, len(actual_ids))
    return hits, round(hits / denom, 3)


def run_backtest(
    questions: list[dict[str, Any]],
    topics: list[dict[str, Any]],
    top_k: int = 5,
) -> dict[str, Any]:
    """Evaluate topic ranking by holding out the latest exam year."""
    train, hidden, latest_year = split_latest_paper(questions)
    actual_ids = {int(q["topic_id"]) for q in hidden if q.get("topic_id") is not None}
    if not hidden or not actual_ids:
        return {
            "latest_year": latest_year,
            "actual_count": 0,
            "model_hits": 0,
            "model_hit_rate": 0.0,
            "baseline_hits": 0,
            "baseline_hit_rate": 0.0,
            "beats_baseline": False,
            "top_k": top_k,
        }

    ranked = rank_topics(train, topics)
    predicted_ids = [int(item["topic_id"]) for item in ranked]
    hits, hit_rate = _hit_rate_for_order(predicted_ids, actual_ids, top_k)

    freq = count_topic_frequency(train, topics)
    baseline_ids = sorted(freq.keys(), key=lambda tid: (-freq[tid], tid))
    base_hits, base_rate = _hit_rate_for_order(baseline_ids, actual_ids, top_k)

    return {
        "latest_year": latest_year,
        "actual_count": len(actual_ids),
        "model_hits": hits,
        "model_hit_rate": hit_rate,
        "baseline_hits": base_hits,
        "baseline_hit_rate": base_rate,
        "beats_baseline": hit_rate > base_rate,
        "top_k": top_k,
    }
