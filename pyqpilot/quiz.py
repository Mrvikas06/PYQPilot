"""Topic quiz generation, grading, mastery scoring, and revision planning."""

import json
from typing import Any

from pyqpilot.config import Settings
from pyqpilot.llm import generate_text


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
