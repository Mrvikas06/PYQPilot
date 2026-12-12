"""Topic quiz generation, grading, mastery scoring, and revision planning."""

import json
from datetime import date, timedelta
from typing import Any

from pyqpilot.config import Settings
from pyqpilot.llm import OllamaError, generate_text


def build_quiz_prompt(
    topic_name: str,
    count: int = 4,
    context: str = "",
) -> tuple[str, str]:
    """Build system and user prompts to generate a mixed topic quiz."""
    system = (
        "You are a B.Tech CSE examiner. Generate a topic quiz as ONLY valid JSON: "
        '{"questions": [{"question_text": string, "question_type": "mcq" | "written", '
        '"options": [string, ...], "correct_answer": string, "explanation": string}]}. '
        "For 'mcq' give exactly 4 options and set 'correct_answer' to the exact option text. "
        "For 'written' set 'options' to []."
    )
    notes_hint = f"\nUse these notes if helpful:\n{context[:2000]}\n" if context.strip() else ""
    user = (
        f"Topic: {topic_name}\n"
        f"Number of questions: {count} (mix of mcq and written).\n"
        f"{notes_hint}"
        "Keep questions clear, concise, and exam-relevant."
    )
    return system, user


def generate_topic_quiz(
    topic_name: str,
    count: int = 4,
    context: str = "",
    settings: Settings | None = None,
    use_cache: bool = True,
) -> list[dict[str, Any]]:
    """Generate a list of quiz questions for a topic using local Ollama."""
    system, user = build_quiz_prompt(topic_name, count=count, context=context)
    raw = generate_text(
        prompt=user,
        system=system,
        json_mode=True,
        use_cache=use_cache,
        settings=settings,
    )
    return parse_and_validate_quiz(raw)


def parse_and_validate_quiz(raw_output: str) -> list[dict[str, Any]]:
    """Parse and validate model-generated quiz JSON."""
    cleaned = raw_output.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`").removeprefix("json").strip()
    data = json.loads(cleaned)
    raw_list = data.get("questions", []) if isinstance(data, dict) else []
    if not isinstance(raw_list, list):
        return []

    validated: list[dict[str, Any]] = []
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        text = str(item.get("question_text") or "").strip()
        if len(text) < 5:
            continue
        q_type = str(item.get("question_type") or "written").strip().lower()
        if q_type not in {"mcq", "written"}:
            q_type = "written"
        raw_opts = item.get("options") if isinstance(item.get("options"), list) else []
        options = [str(opt).strip() for opt in raw_opts if str(opt).strip()]
        correct = str(item.get("correct_answer") or "").strip()
        explanation = str(item.get("explanation") or "").strip()

        if q_type == "mcq" and len(options) < 2:
            q_type = "written"
            options = []
        if q_type == "mcq" and correct not in options:
            correct = options[0]

        validated.append(
            {
                "question_text": text,
                "question_type": q_type,
                "options": options,
                "correct_answer": correct,
                "explanation": explanation,
            }
        )
    return validated


def grade_choice_answer(correct_answer: str, user_answer: str) -> dict[str, Any]:
    """Grade an MCQ answer by normalized exact match."""
    is_correct = correct_answer.strip().lower() == user_answer.strip().lower()
    return {
        "is_correct": is_correct,
        "score": 1.0 if is_correct else 0.0,
    }


def grade_written_answer(
    question_text: str,
    expected_answer: str,
    user_answer: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Grade a written quiz answer using local Ollama with safe fallback."""
    if not user_answer.strip():
        return {"is_correct": False, "score": 0.0, "feedback": "No answer provided."}

    system = (
        "You grade B.Tech exam answers fairly. Return ONLY valid JSON with keys: "
        "score (number between 0 and 1), is_correct (boolean, true if score >= 0.6), "
        "feedback (1-2 sentence explanation)."
    )
    prompt = (
        f"Question: {question_text}\n"
        f"Reference Answer: {expected_answer}\n"
        f"Student Answer: {user_answer}\n"
    )
    try:
        raw = generate_text(
            prompt=prompt,
            system=system,
            json_mode=True,
            use_cache=True,
            settings=settings,
        )
        data = json.loads(raw)
        score = max(0.0, min(1.0, float(data.get("score", 0.0))))
        return {
            "is_correct": bool(data.get("is_correct", score >= 0.6)),
            "score": round(score, 2),
            "feedback": str(data.get("feedback", "")).strip(),
        }
    except (OllamaError, ValueError, TypeError):
        return {
            "is_correct": False,
            "score": 0.0,
            "feedback": "Could not auto-grade right now; compare with reference answer.",
        }


def format_attempt_feedback(question: dict[str, Any], result: dict[str, Any]) -> str:
    """Build a concise feedback message for a graded quiz attempt."""
    if result.get("is_correct"):
        return str(result.get("feedback") or question.get("explanation") or "Correct!")
    correct = str(question.get("correct_answer", "")).strip()
    reason = str(result.get("feedback") or question.get("explanation") or "").strip()
    parts = [f"Expected answer: {correct}." if correct else "Needs review."]
    if reason:
        parts.append(reason)
    return " ".join(parts)


def compute_topic_mastery(
    attempts: list[dict[str, Any]],
    topics: list[dict[str, Any]],
) -> dict[int, float]:
    """Compute a 0..1 mastery score for each syllabus topic from quiz attempts."""
    scores_by_topic: dict[int, list[float]] = {int(t["id"]): [] for t in topics}
    for attempt in attempts:
        tid = attempt.get("topic_id")
        if tid is not None and int(tid) in scores_by_topic:
            scores_by_topic[int(tid)].append(float(attempt.get("score", 0.0) or 0.0))

    mastery: dict[int, float] = {}
    for tid, vals in scores_by_topic.items():
        mastery[tid] = round(sum(vals) / len(vals), 3) if vals else 0.0
    return mastery


def find_weak_topics(
    attempts: list[dict[str, Any]],
    topics: list[dict[str, Any]],
    threshold: float = 0.65,
) -> list[dict[str, Any]]:
    """Return attempted topics scoring below mastery threshold, weakest first."""
    mastery = compute_topic_mastery(attempts, topics)
    attempted_ids = {int(a["topic_id"]) for a in attempts if a.get("topic_id") is not None}
    weak: list[dict[str, Any]] = []
    for t in topics:
        tid = int(t["id"])
        if tid in attempted_ids and mastery[tid] < threshold:
            weak.append(
                {
                    "topic_id": tid,
                    "topic_name": t["name"],
                    "unit_number": t.get("unit_number", 1),
                    "mastery": mastery[tid],
                }
            )
    weak.sort(key=lambda item: item["mastery"])
    return weak


def rank_revision_topics(
    ranked_topics: list[dict[str, Any]],
    mastery: dict[int, float],
) -> list[dict[str, Any]]:
    """Prioritize topics that are both likely on the exam and poorly mastered."""
    scored: list[dict[str, Any]] = []
    for item in ranked_topics:
        tid = int(item["topic_id"])
        exam_score = float(item.get("score", 0.0) or 0.0)
        m_score = float(mastery.get(tid, 0.0))
        # Wrong answers lower mastery, increasing priority immediately.
        priority = (1.0 - m_score) * (0.4 + exam_score)
        entry = dict(item)
        entry["mastery"] = round(m_score, 3)
        entry["revision_priority"] = round(priority, 4)
        scored.append(entry)
    scored.sort(key=lambda x: (-x["revision_priority"], -float(x.get("score", 0.0))))
    return scored


def build_revision_plan(
    revision_topics: list[dict[str, Any]],
    exam_date: date,
    start_date: date | None = None,
) -> list[dict[str, Any]]:
    """Assign prioritized topics across daily study slots until exam_date."""
    if not revision_topics:
        return []
    today = start_date or date.today()
    days_left = max(1, (exam_date - today).days)

    tasks: list[dict[str, Any]] = []
    for idx, topic in enumerate(revision_topics):
        day_offset = idx % days_left
        task_day = today + timedelta(days=day_offset)
        tasks.append(
            {
                "topic_id": topic.get("topic_id"),
                "topic_name": str(topic.get("topic_name", "")),
                "task_date": task_day.isoformat(),
                "done": False,
            }
        )
    return tasks


def is_past_exam_date(exam_date: date, today: date | None = None) -> bool:
    """Return True if the configured exam date is before today."""
    return exam_date < (today or date.today())


def compute_study_streak(
    attempts: list[dict[str, Any]],
    today: date | None = None,
) -> int:
    """Count consecutive days with at least one quiz attempt ending today/yesterday."""
    active_days: set[date] = set()
    for item in attempts:
        raw = str(item.get("attempted_at") or "").strip()
        if len(raw) >= 10:
            try:
                active_days.add(date.fromisoformat(raw[:10]))
            except ValueError:
                continue
    if not active_days:
        return 0

    ref = today or date.today()
    if ref not in active_days:
        ref = ref - timedelta(days=1)
    streak = 0
    while ref in active_days:
        streak += 1
        ref -= timedelta(days=1)
    return streak
