"""Mock exam paper pattern, topic selection, generation, and export."""

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from pyqpilot.config import Settings, load_settings
from pyqpilot.llm import OllamaError, generate_text


@dataclass
class PaperSection:
    """One section of a university exam paper."""

    name: str
    question_type: str
    attempt_count: int
    pool_count: int
    marks_each: float
    has_internal_choice: bool = False

    @property
    def section_marks(self) -> float:
        """Total marks counted toward the exam from this section."""
        return round(self.attempt_count * self.marks_each, 2)


@dataclass
class PaperPattern:
    """Full exam pattern definition for a subject."""

    name: str
    total_marks: float
    duration_minutes: int = 180
    sections: list[PaperSection] = field(default_factory=list)

    def computed_marks(self) -> float:
        """Sum of marks across all sections."""
        return round(sum(s.section_marks for s in self.sections), 2)

    def validate(self) -> tuple[bool, str]:
        """Validate section counts, marks, and total marks consistency."""
        if not self.name.strip():
            return False, "Pattern name cannot be empty."
        if not self.sections:
            return False, "Pattern must have at least one section."
        if self.total_marks <= 0:
            return False, "Total marks must be positive."
        for sec in self.sections:
            if sec.attempt_count <= 0 or sec.pool_count < sec.attempt_count:
                return False, f"{sec.name}: pool_count must be >= attempt_count > 0."
            if sec.marks_each <= 0:
                return False, f"{sec.name}: marks_each must be positive."
        if abs(self.computed_marks() - self.total_marks) > 1e-6:
            return (
                False,
                f"Section marks sum to {self.computed_marks()} != total_marks {self.total_marks}.",
            )
        return True, ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize pattern to a JSON-friendly dictionary."""
        return {
            "name": self.name,
            "total_marks": self.total_marks,
            "duration_minutes": self.duration_minutes,
            "sections": [asdict(s) for s in self.sections],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PaperPattern":
        """Deserialize a PaperPattern from a dictionary."""
        sections = [PaperSection(**s) for s in data.get("sections", [])]
        return cls(
            name=str(data.get("name", "Standard Pattern")),
            total_marks=float(data.get("total_marks", 75.0)),
            duration_minutes=int(data.get("duration_minutes", 180)),
            sections=sections,
        )


def default_paper_pattern() -> PaperPattern:
    """Return the default 75-mark Gurugram University B.Tech theory pattern."""
    return PaperPattern(
        name="B.Tech CSE 75-Mark Standard",
        total_marks=75.0,
        duration_minutes=180,
        sections=[
            PaperSection(
                name="Section A (Short Compulsory)",
                question_type="short",
                attempt_count=5,
                pool_count=5,
                marks_each=3.0,
                has_internal_choice=False,
            ),
            PaperSection(
                name="Section B (Long with Choice)",
                question_type="long",
                attempt_count=4,
                pool_count=8,
                marks_each=15.0,
                has_internal_choice=True,
            ),
        ],
    )


def pick_ranked_topics(
    ranked_topics: list[dict[str, Any]],
    count: int,
) -> list[dict[str, Any]]:
    """Pick the top-ranked topics up to count."""
    if not ranked_topics or count <= 0:
        return []
    ordered = sorted(
        ranked_topics,
        key=lambda t: (-float(t.get("score", 0)), -int(t.get("frequency", 0))),
    )
    return ordered[:count]


def balance_unit_coverage(
    ranked_topics: list[dict[str, Any]],
    count: int,
) -> list[dict[str, Any]]:
    """Select topics in round-robin across units so every unit is represented."""
    if not ranked_topics or count <= 0:
        return []

    by_unit: dict[int, list[dict[str, Any]]] = {}
    for topic in sorted(
        ranked_topics,
        key=lambda t: (-float(t.get("score", 0)), -int(t.get("frequency", 0))),
    ):
        unit = int(topic.get("unit_number", 1) or 1)
        by_unit.setdefault(unit, []).append(topic)

    selected: list[dict[str, Any]] = []
    unit_keys = sorted(by_unit.keys())
    while len(selected) < count and any(by_unit.values()):
        for unit in unit_keys:
            if by_unit[unit] and len(selected) < count:
                selected.append(by_unit[unit].pop(0))
    return selected


def allocate_paper_slots(
    pattern: PaperPattern,
    ranked_topics: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build question slots with marks and balanced topics for each section."""
    total_needed = sum(sec.pool_count for sec in pattern.sections)
    chosen = balance_unit_coverage(ranked_topics, total_needed)
    if not chosen:
        chosen = [
            {"topic_id": None, "topic_name": "General Syllabus", "unit_number": 1, "score": 0}
        ]

    # Deduplicate topic_ids while preserving unit-balanced order.
    deduped: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    for topic in chosen:
        tid = topic.get("topic_id")
        if tid is not None and int(tid) in seen_ids:
            continue
        if tid is not None:
            seen_ids.add(int(tid))
        deduped.append(topic)
    chosen = deduped or chosen

    slots: list[dict[str, Any]] = []
    q_counter = 1
    topic_idx = 0

    for sec in pattern.sections:
        for i in range(sec.pool_count):
            topic = chosen[topic_idx % len(chosen)]
            topic_idx += 1
            choice_group = (i // 2) + 1 if sec.has_internal_choice else None
            slots.append(
                {
                    "section_name": sec.name,
                    "question_number": str(q_counter),
                    "question_type": sec.question_type,
                    "marks": sec.marks_each,
                    "counts_toward_total": i < sec.attempt_count,
                    "has_internal_choice": sec.has_internal_choice,
                    "choice_group": choice_group,
                    "topic_id": topic.get("topic_id"),
                    "topic_name": str(topic.get("topic_name", "General")),
                    "unit_number": int(topic.get("unit_number", 1) or 1),
                    "score": float(topic.get("score", 0.0) or 0.0),
                    "frequency": int(topic.get("frequency", 0) or 0),
                }
            )
            q_counter += 1
    return slots


def build_question_prompt(
    subject_name: str,
    topic_name: str,
    question_type: str,
    marks: float,
    past_examples: list[str] | None = None,
) -> tuple[str, str]:
    """Build system and user prompts for generating one university exam question."""
    system = (
        "You are a B.Tech CSE exam setter for Gurugram University. "
        "Return ONLY valid JSON with keys: question_text (string), marks (number), "
        "question_type (string). Do not include answers or markdown fences."
    )
    examples_block = ""
    if past_examples:
        snippets = "\n".join(f"- {ex[:160]}" for ex in past_examples[:3])
        examples_block = f"\nStyle reference from past papers:\n{snippets}\n"

    user = (
        f"Subject: {subject_name}\n"
        f"Topic: {topic_name}\n"
        f"Question type: {question_type}\n"
        f"Marks: {marks}\n"
        f"{examples_block}"
        "Write one clear, exam-ready question matching this mark weight."
    )
    return system, user


def generate_slot_question(
    slot: dict[str, Any],
    subject_name: str,
    settings: Settings | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Generate a single exam question for a blueprint slot using local Ollama."""
    system, user = build_question_prompt(
        subject_name=subject_name,
        topic_name=str(slot.get("topic_name", "")),
        question_type=str(slot.get("question_type", "short")),
        marks=float(slot.get("marks", 3.0)),
        past_examples=slot.get("past_examples"),
    )
    raw = generate_text(
        prompt=user,
        system=system,
        json_mode=True,
        use_cache=use_cache,
        settings=settings,
    )
    parsed = parse_generated_question(raw)
    ok, reason = is_valid_mock_question(parsed["question_text"], float(slot.get("marks", 0)))
    if not ok:
        raise ValueError(reason)
    result = dict(slot)
    result["question_text"] = parsed["question_text"]
    return result


_BAD_PHRASES = ("as an ai", "i cannot", "sorry,", "answer:", "solution:", "[insert")


def is_valid_mock_question(question_text: str, marks: float) -> tuple[bool, str]:
    """Reject empty, placeholder, or answer-leaking generated questions."""
    text = question_text.strip()
    if len(text) < 15:
        return False, "Generated question is too short."
    lower = text.lower()
    for phrase in _BAD_PHRASES:
        if phrase in lower:
            return False, f"Generated question contains disallowed phrase '{phrase}'."
    if marks >= 10 and len(text.split()) < 4:
        return False, "Long-answer question is too vague."
    return True, ""


def parse_generated_question(raw_output: str) -> dict[str, Any]:
    """Parse and check the JSON structure returned by Ollama for a mock question."""
    cleaned = raw_output.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`").removeprefix("json").strip()
    data = json.loads(cleaned)
    if not isinstance(data, dict) or "question_text" not in data:
        raise ValueError("Model output must be a JSON object containing 'question_text'.")
    return {
        "question_text": str(data.get("question_text", "")).strip(),
        "marks": data.get("marks"),
        "question_type": str(data.get("question_type", "")).strip().lower(),
    }


def generate_short_questions(
    slots: list[dict[str, Any]],
    subject_name: str,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """Generate questions for all short-answer slots."""
    return [
        generate_slot_with_retry(slot, subject_name, settings=settings)
        for slot in slots
        if slot.get("question_type") == "short"
    ]


def generate_long_questions(
    slots: list[dict[str, Any]],
    subject_name: str,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """Generate questions for all long/analytical slots."""
    return [
        generate_slot_with_retry(slot, subject_name, settings=settings)
        for slot in slots
        if slot.get("question_type") != "short"
    ]


def generate_slot_with_retry(
    slot: dict[str, Any],
    subject_name: str,
    max_retries: int = 2,
    settings: Settings | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Retry slot generation when the model returns invalid JSON or bad text."""
    last_error: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            # Skip cache on retries so we do not replay a malformed cached output.
            return generate_slot_question(
                slot,
                subject_name,
                settings=settings,
                use_cache=use_cache and attempt == 0,
            )
        except (ValueError, json.JSONDecodeError) as exc:
            last_error = exc
    raise ValueError(f"Failed after {max_retries + 1} attempts: {last_error}")


def _fallback_question_text(slot: dict[str, Any]) -> str:
    topic = str(slot.get("topic_name", "the topic"))
    marks = slot.get("marks", 5)
    if slot.get("question_type") == "short":
        return f"Briefly explain {topic} with an example. ({marks} marks)"
    return f"Explain {topic} in detail with architecture/algorithm and examples. ({marks} marks)"


def _paper_cache_path(
    cache_dir: Path,
    subject_name: str,
    pattern: PaperPattern,
    topic_ids: list[Any],
) -> Path:
    payload = json.dumps(
        {
            "subject_name": subject_name,
            "pattern": pattern.to_dict(),
            "topic_ids": topic_ids,
        },
        sort_keys=True,
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return cache_dir / f"{digest}.json"


def build_mock_paper(
    pattern: PaperPattern,
    ranked_topics: list[dict[str, Any]],
    subject_name: str,
    settings: Settings | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Generate a complete mock paper with timeout/error fallback per slot."""
    ok, err = pattern.validate()
    if not ok:
        raise ValueError(err)

    cfg = settings or load_settings()
    slots = allocate_paper_slots(pattern, ranked_topics)
    cache_dir = cfg.data_dir / "mock_cache"
    cache_path = _paper_cache_path(
        cache_dir, subject_name, pattern, [s.get("topic_id") for s in slots]
    )
    if use_cache and cache_path.exists():
        return dict(json.loads(cache_path.read_text(encoding="utf-8")))

    generated: list[dict[str, Any]] = []
    warnings: list[str] = []

    for slot in slots:
        try:
            item = generate_slot_with_retry(
                slot, subject_name, settings=cfg, use_cache=use_cache
            )
            item["is_fallback"] = False
        except (OllamaError, ValueError) as exc:
            item = dict(slot)
            item["question_text"] = _fallback_question_text(slot)
            item["is_fallback"] = True
            warnings.append(f"Q{slot['question_number']}: used fallback ({exc})")
        generated.append(item)

    paired = pair_choice_questions(generated)
    paper = {
        "pattern_name": pattern.name,
        "total_marks": pattern.total_marks,
        "duration_minutes": pattern.duration_minutes,
        "subject_name": subject_name,
        "questions": paired,
        "warnings": warnings,
    }
    if use_cache and not warnings:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(paper, ensure_ascii=False), encoding="utf-8")
    return paper


def replace_mock_question(
    paper: dict[str, Any],
    question_number: str,
    subject_name: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Regenerate one question inside an existing mock paper."""
    updated = dict(paper)
    new_questions: list[dict[str, Any]] = []
    for q in paper.get("questions", []):
        if str(q.get("question_number")) == str(question_number):
            try:
                replaced = generate_slot_with_retry(
                    q, subject_name, settings=settings, use_cache=False
                )
                replaced["is_fallback"] = False
            except (OllamaError, ValueError):
                replaced = dict(q)
                replaced["question_text"] = _fallback_question_text(q)
                replaced["is_fallback"] = True
            new_questions.append(replaced)
        else:
            new_questions.append(dict(q))
    updated["questions"] = new_questions
    return updated


def export_mock_markdown(paper: dict[str, Any]) -> str:
    """Format a mock paper dictionary as a printable Markdown document."""
    lines = [
        f"# {paper.get('subject_name', 'Mock Paper')}",
        f"**Pattern:** {paper.get('pattern_name', '')} | "
        f"**Total Marks:** {paper.get('total_marks', 0)} | "
        f"**Duration:** {paper.get('duration_minutes', 180)} mins",
        "",
        "> Practice paper generated from topic likelihood scores — not guaranteed exam questions.",
        "",
    ]
    current_section = ""
    for q in paper.get("questions", []):
        sec = str(q.get("section_name", ""))
        if sec != current_section:
            current_section = sec
            lines.append(f"## {current_section}")
            lines.append("")
        label = f"[{q['choice_label']}] " if q.get("choice_label") else ""
        lines.append(
            f"**Q{q.get('question_number', '')}.** {label}{q.get('question_text', '')} "
            f"*({q.get('marks', 0)} marks)*"
        )
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def pair_choice_questions(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mark internal-choice OR pairs within sections that have choices."""
    seen_groups: dict[tuple[str, int], int] = {}
    paired: list[dict[str, Any]] = []
    for item in questions:
        copy = dict(item)
        if copy.get("has_internal_choice") and copy.get("choice_group") is not None:
            key = (str(copy.get("section_name", "")), int(copy["choice_group"]))
            seen_groups[key] = seen_groups.get(key, 0) + 1
            copy["choice_label"] = "Option A" if seen_groups[key] == 1 else "OR — Option B"
        else:
            copy["choice_label"] = ""
        paired.append(copy)
    return paired
