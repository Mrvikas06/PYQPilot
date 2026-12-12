"""Notes ingestion, FTS5 search, and cited local-Ollama tutoring."""

import hashlib
import json
import re
import sqlite3
from io import BytesIO
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from pyqpilot.config import Settings, load_settings
from pyqpilot.db import save_note_with_chunks, search_chunks_fts
from pyqpilot.ingest import sanitize_filename
from pyqpilot.llm import generate_text

ALLOWED_NOTE_EXTENSIONS = {".pdf", ".txt", ".md"}
MAX_NOTE_MB = 25


def validate_note_upload(
    filename: str,
    data: bytes,
    max_mb: int = MAX_NOTE_MB,
) -> tuple[bool, str]:
    """Validate an uploaded study note file (.pdf, .txt, .md)."""
    clean_name = Path(filename).name.strip()
    if not clean_name:
        return False, "Missing note file name."
    suffix = Path(clean_name).suffix.lower()
    if suffix not in ALLOWED_NOTE_EXTENSIONS:
        return False, f"{clean_name}: only .pdf, .txt, and .md notes are supported."
    if not data:
        return False, f"{clean_name}: file is empty."
    if len(data) > max_mb * 1024 * 1024:
        return False, f"{clean_name}: exceeds {max_mb} MB limit."
    if suffix == ".pdf" and b"%PDF-" not in data[:1024]:
        return False, f"{clean_name}: invalid PDF header."
    return True, ""


def extract_note_pages(filename: str, data: bytes) -> list[tuple[int, str]]:
    """Extract (page_number, text) pairs from a note file (.pdf, .txt, .md)."""
    ok, err = validate_note_upload(filename, data)
    if not ok:
        raise ValueError(err)

    suffix = Path(filename).suffix.lower()
    if suffix in {".txt", ".md"}:
        text = data.decode("utf-8", errors="replace").strip()
        return [(1, text)] if text else []

    reader = PdfReader(BytesIO(data))
    pages: list[tuple[int, str]] = []
    for idx, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append((idx, text))
    return pages


def split_note_chunks(
    pages: list[tuple[int, str]],
    chunk_size: int = 800,
    overlap: int = 120,
) -> list[dict[str, Any]]:
    """Split extracted note pages into overlapping chunks with page numbers."""
    chunks: list[dict[str, Any]] = []
    step = max(1, chunk_size - overlap)
    chunk_index = 0

    for page_number, text in pages:
        cleaned = " ".join(text.split())
        if not cleaned:
            continue
        start = 0
        while start < len(cleaned):
            piece = cleaned[start : start + chunk_size].strip()
            if piece:
                chunks.append(
                    {
                        "page_number": page_number,
                        "chunk_index": chunk_index,
                        "content": piece,
                    }
                )
                chunk_index += 1
            if start + chunk_size >= len(cleaned):
                break
            start += step
    return chunks


def ingest_note(
    conn: sqlite3.Connection,
    subject_id: int,
    filename: str,
    data: bytes,
) -> tuple[int, int, bool]:
    """Extract, chunk, and FTS-index a note file; return (note_id, chunk_count, created)."""
    pages = extract_note_pages(filename, data)
    chunks = split_note_chunks(pages)
    file_hash = hashlib.sha256(data).hexdigest()
    note_id, created = save_note_with_chunks(
        conn=conn,
        subject_id=subject_id,
        file_name=sanitize_filename(filename),
        file_hash=file_hash,
        chunks=chunks,
    )
    return note_id, len(chunks), created


_FTS_STOPWORDS = {
    "what",
    "is",
    "the",
    "are",
    "how",
    "why",
    "explain",
    "define",
    "about",
    "with",
    "for",
    "and",
    "in",
    "of",
    "to",
    "a",
    "an",
}


def clean_fts_query(user_query: str) -> str:
    """Convert raw user text into a safe FTS5 OR query."""
    tokens = re.findall(r"[a-zA-Z0-9]+", user_query.lower())
    filtered = [t for t in tokens if len(t) >= 2 and t not in _FTS_STOPWORDS]
    if not filtered:
        filtered = [t for t in tokens if len(t) >= 2]
    if not filtered:
        return ""
    return " OR ".join(f'"{tok}"' for tok in filtered[:10])


def search_notes(
    conn: sqlite3.Connection,
    subject_id: int,
    query: str,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Search indexed notes safely for a subject."""
    fts_query = clean_fts_query(query)
    if not fts_query:
        return []
    rows = search_chunks_fts(conn, subject_id, fts_query, limit=limit)
    return [dict(r) for r in rows]


DEPTH_INSTRUCTIONS = {
    "quick": "Keep the explanation to 3-4 crisp bullet points for quick revision.",
    "standard": "Give a clear, exam-ready explanation with key terms and steps.",
    "deep": "Give a thorough, step-by-step explanation with edge cases and details.",
}


def build_tutor_prompt(
    question: str,
    context: str,
    depth: str = "standard",
) -> tuple[str, str]:
    """Build system and user prompts for the local notes tutor."""
    depth_guide = DEPTH_INSTRUCTIONS.get(depth.lower(), DEPTH_INSTRUCTIONS["standard"])
    system = (
        "You are a B.Tech CSE study tutor. Answer using ONLY the provided study notes "
        "whenever possible. Always include a concrete, easy-to-remember example in 'example'. "
        "Return ONLY valid JSON with keys: "
        "explanation (string), example (string), used_outside_knowledge (boolean). "
        "Set used_outside_knowledge to true if the notes did not cover the question."
    )
    notes_section = context.strip() if context.strip() else "(No matching notes found.)"
    user = (
        f"Style: {depth_guide}\n\n"
        f"Study Notes Excerpts:\n{notes_section}\n\n"
        f"Student Question: {question.strip()}"
    )
    return system, user


def build_answer_context(chunks: list[dict[str, Any]], max_chars: int = 3500) -> str:
    """Format retrieved note chunks with file and page labels within a char budget."""
    parts: list[str] = []
    total = 0
    for chunk in chunks:
        source = f"[{chunk.get('file_name', 'note')}, p. {chunk.get('page_number', 1)}]"
        entry = f"{source}\n{str(chunk.get('content', '')).strip()}"
        if total + len(entry) > max_chars and parts:
            break
        parts.append(entry)
        total += len(entry)
    return "\n\n".join(parts)


def parse_tutor_response(raw_output: str) -> dict[str, Any]:
    """Parse JSON response from Ollama tutor, with safe plain-text fallback."""
    cleaned = raw_output.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`").removeprefix("json").strip()
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            return {
                "explanation": str(data.get("explanation", "")).strip(),
                "example": str(data.get("example", "")).strip(),
                "used_outside_knowledge": bool(data.get("used_outside_knowledge", False)),
            }
    except ValueError:
        pass
    return {
        "explanation": cleaned,
        "example": "",
        "used_outside_knowledge": False,
    }


def answer_question(
    conn: sqlite3.Connection,
    subject_id: int,
    question: str,
    depth: str = "standard",
    settings: Settings | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Answer a student question using indexed notes and local Ollama."""
    if not question.strip():
        return {
            "explanation": "Please enter a question to study.",
            "example": "",
            "citations": [],
            "citation_labels": [],
            "used_outside_knowledge": False,
            "notice": "",
        }
    hits = search_notes(conn, subject_id, question, limit=5)
    labels = format_citations(hits)
    cfg = settings or load_settings()
    cache_dir = cfg.data_dir / "tutor_cache"
    cache_key = hashlib.sha256(
        json.dumps(
            {
                "subject_id": subject_id,
                "question": question.strip().lower(),
                "depth": depth.lower(),
                "citations": labels,
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    cache_path = cache_dir / f"{cache_key}.json"
    if use_cache and cache_path.exists():
        return dict(json.loads(cache_path.read_text(encoding="utf-8")))

    context = build_answer_context(hits)
    system, user = build_tutor_prompt(question, context, depth=depth)
    raw = generate_text(
        prompt=user,
        system=system,
        json_mode=True,
        use_cache=use_cache,
        settings=cfg,
    )
    parsed = parse_tutor_response(raw)
    outside = parsed["used_outside_knowledge"] or not hits
    result = {
        "explanation": parsed["explanation"],
        "example": parsed["example"],
        "citations": hits,
        "citation_labels": labels,
        "used_outside_knowledge": outside,
        "notice": outside_knowledge_notice(outside, bool(hits)),
    }
    if use_cache:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return result


def outside_knowledge_notice(used_outside_knowledge: bool, has_citations: bool) -> str:
    """Return an explicit honesty label when an answer goes beyond uploaded notes."""
    if not has_citations:
        return "Outside your notes: no matching note excerpts were found for this question."
    if used_outside_knowledge:
        return "Includes outside knowledge: parts of this answer were not in your uploaded notes."
    return ""


def find_related_questions(
    query: str,
    questions: list[dict[str, Any]],
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Find past-paper questions sharing keywords with the student's query."""
    q_tokens = set(re.findall(r"[a-zA-Z0-9]+", query.lower())) - _FTS_STOPWORDS
    if not q_tokens:
        return []

    scored: list[tuple[int, dict[str, Any]]] = []
    for item in questions:
        text_tokens = set(
            re.findall(r"[a-zA-Z0-9]+", str(item.get("question_text", "")).lower())
        )
        overlap = len(q_tokens & text_tokens)
        if overlap > 0:
            scored.append((overlap, item))

    scored.sort(key=lambda pair: (-pair[0], -(int(pair[1].get("year") or 0))))
    return [pair[1] for pair in scored[:limit]]


def format_citations(chunks: list[dict[str, Any]]) -> list[str]:
    """Return deduplicated 'file_name — p. N' citation labels in order."""
    labels: list[str] = []
    seen: set[tuple[str, int]] = set()
    for chunk in chunks:
        name = str(chunk.get("file_name", "note"))
        page = int(chunk.get("page_number", 1) or 1)
        key = (name, page)
        if key not in seen:
            seen.add(key)
            labels.append(f"{name} — p. {page}")
    return labels


def format_tutor_answer(result: dict[str, Any]) -> str:
    """Format explanation and simple example into readable Markdown."""
    parts = [str(result.get("explanation", "")).strip()]
    example = str(result.get("example", "")).strip()
    if example:
        parts.append(f"**Simple Example:**\n{example}")
    return "\n\n".join(p for p in parts if p)
