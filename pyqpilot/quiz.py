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
    data = json.loads(raw)
    if isinstance(data, dict) and isinstance(data.get("questions"), list):
        return [item for item in data["questions"] if isinstance(item, dict)]
    return []
