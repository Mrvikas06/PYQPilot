"""Local ASGI web server for PYQPilot (Starlette + Uvicorn, zero extra deps)."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from pyqpilot.backup import create_backup
from pyqpilot.config import load_settings
from pyqpilot.db import (
    clear_chat_messages,
    delete_mock,
    delete_note,
    ensure_subject,
    get_connection,
    get_exam_date,
    get_mock,
    get_pattern,
    init_db,
    insert_questions,
    list_attempts,
    list_chat_messages,
    list_mocks,
    list_notes,
    list_papers,
    list_questions_for_paper,
    list_revision_tasks,
    list_subject_questions,
    list_subjects,
    list_topics_for_subject,
    override_attempt_grade,
    replace_reviewed_questions,
    reschedule_missed_tasks,
    reset_subject_progress,
    save_attempt,
    save_chat_message,
    save_exam_date,
    save_mock_paper,
    save_pattern,
    save_revision_tasks,
    save_syllabus_units,
    set_task_done,
    update_paper_text,
    update_question_topic,
)
from pyqpilot.ingest import (
    read_paper_text,
    save_uploaded_paper,
    split_paper_questions,
    tag_question_details,
    validate_extracted_questions,
    validate_pdf_upload,
)
from pyqpilot.learn import (
    answer_question,
    find_related_questions,
    format_tutor_answer,
    ingest_note,
    validate_note_upload,
)
from pyqpilot.llm import OllamaError, check_ollama_health
from pyqpilot.mock import (
    PaperPattern,
    build_mock_paper,
    default_paper_pattern,
    export_mock_markdown,
    replace_mock_question,
)
from pyqpilot.predict import (
    check_data_sufficiency,
    load_syllabus_text,
    match_subject_questions,
    parse_syllabus,
    rank_topics,
    run_backtest,
)
from pyqpilot.quiz import (
    build_revision_plan,
    compute_study_streak,
    compute_topic_mastery,
    find_weak_topics,
    format_attempt_feedback,
    generate_topic_quiz,
    grade_choice_answer,
    grade_written_answer,
    is_past_exam_date,
    rank_revision_topics,
)
from pyqpilot.sample import seed_sample_cn_data
from pyqpilot.ui import friendly_ollama_error

WEB_DIR = Path(__file__).parent / "web"

DEFAULT_SUBJECTS = {
    "CN": "Computer Networks",
    "DAA": "Design and Analysis of Algorithms",
    "FLA": "Formal Languages and Automata",
    "SE": "Software Engineering",
    "CC": "Cloud Computing",
}


def _open_db() -> sqlite3.Connection:
    settings = load_settings()
    conn = get_connection(settings.db_path)
    init_db(conn)
    return conn


def _count(conn: sqlite3.Connection, table: str) -> int:
    row = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
    return int(row[0]) if row else 0


async def api_overview(request: Request) -> JSONResponse:
    """Return home dashboard metrics, subjects, and fast Ollama status."""
    settings = load_settings()
    ollama_ok, ollama_msg = check_ollama_health(settings)
    conn = _open_db()
    try:
        subjects = [dict(r) for r in list_subjects(conn)]
        return JSONResponse(
            {
                "university": "Any School or College",
                "semester": None,
                "ollama_ok": ollama_ok,
                "ollama_message": ollama_msg,
                "model": settings.ollama_model,
                "subjects": subjects,
                "default_subjects": [
                    {"code": k, "name": v} for k, v in DEFAULT_SUBJECTS.items()
                ],
                "counts": {
                    "subjects": len(subjects),
                    "papers": _count(conn, "papers"),
                    "questions": _count(conn, "questions"),
                    "topics": _count(conn, "topics"),
                    "notes": _count(conn, "notes"),
                    "mocks": _count(conn, "mocks"),
                    "attempts": _count(conn, "attempts"),
                    "tasks": _count(conn, "revision_tasks"),
                },
            }
        )
    finally:
        conn.close()


async def api_create_subject(request: Request) -> JSONResponse:
    """Create a custom subject for any school, college, board, class, or semester."""
    body = await request.json()
    code = str(body.get("code") or "").strip().upper()
    name = str(body.get("name") or "").strip()
    university = str(body.get("university") or "General").strip()
    try:
        semester = int(body.get("semester") or 1)
    except (TypeError, ValueError):
        return JSONResponse({"error": "Class / Semester must be a number."}, status_code=400)

    if not code or not name:
        return JSONResponse(
            {"error": "Subject code and subject name are required."},
            status_code=400,
        )

    conn = _open_db()
    try:
        subject_id = ensure_subject(conn, code, name, university, semester)
        return JSONResponse(
            {
                "ok": True,
                "subject": {
                    "id": subject_id,
                    "code": code,
                    "name": name,
                    "university": university,
                    "semester": semester,
                },
            }
        )
    finally:
        conn.close()


async def api_seed_sample(request: Request) -> JSONResponse:
    """Seed sample Gurugram University 5th-sem CN data."""
    conn = _open_db()
    try:
        subject_id = seed_sample_cn_data(conn)
        return JSONResponse({"ok": True, "subject_id": subject_id})
    finally:
        conn.close()


async def api_list_papers(request: Request) -> JSONResponse:
    """List papers, optionally filtered by subject_id."""
    raw_sid = request.query_params.get("subject_id")
    sid = int(raw_sid) if raw_sid and raw_sid.isdigit() else None
    conn = _open_db()
    try:
        rows = [dict(r) for r in list_papers(conn, sid)]
        return JSONResponse({"papers": rows})
    finally:
        conn.close()


async def api_upload_papers(request: Request) -> JSONResponse:
    """Upload, validate, extract/OCR, split, tag, and save PDF question papers."""
    settings = load_settings()
    form = await request.form()
    code = str(form.get("subject_code") or "SUB").strip().upper()
    name = str(form.get("subject_name") or DEFAULT_SUBJECTS.get(code, code)).strip()
    university = str(form.get("university") or "General").strip()
    semester_raw = form.get("semester")
    semester = int(semester_raw) if semester_raw not in (None, "") else settings.semester
    year_raw = form.get("year")
    year = int(year_raw) if year_raw not in (None, "") else 2024
    exam_session = str(form.get("exam_session") or "").strip()
    uploads = form.getlist("files")

    conn = _open_db()
    results: list[dict[str, Any]] = []
    try:
        subject_id = ensure_subject(conn, code, name, university, semester)
        for item in uploads:
            if not hasattr(item, "read"):
                continue
            filename = getattr(item, "filename", "paper.pdf")
            data = await item.read()
            ok, err = validate_pdf_upload(filename, data)
            if not ok:
                results.append({"file": filename, "ok": False, "message": err})
                continue

            paper_id, saved_path, created = save_uploaded_paper(
                conn=conn,
                data_dir=settings.data_dir,
                subject_id=subject_id,
                subject_code=code,
                filename=filename,
                data=data,
                year=year,
                exam_session=exam_session,
            )
            if not created:
                results.append(
                    {
                        "file": filename,
                        "ok": True,
                        "paper_id": paper_id,
                        "message": f"Already uploaded (paper #{paper_id}).",
                    }
                )
                continue

            try:
                raw_text, ocr_used = read_paper_text(saved_path)
                update_paper_text(conn, paper_id, raw_text, ocr_used, status="extracted")
                split_qs = split_paper_questions(raw_text, settings=settings)
                tagged_qs = tag_question_details(split_qs, paper_year=year)
                checked_qs = validate_extracted_questions(tagged_qs)
                count = insert_questions(conn, paper_id, checked_qs, reviewed=False)
                mode = "OCR" if ocr_used else "PDF text"
                results.append(
                    {
                        "file": filename,
                        "ok": True,
                        "paper_id": paper_id,
                        "count": count,
                        "message": f"Extracted {count} questions via {mode}.",
                    }
                )
            except (OllamaError, RuntimeError, ValueError) as exc:
                results.append(
                    {
                        "file": filename,
                        "ok": False,
                        "paper_id": paper_id,
                        "message": friendly_ollama_error(exc),
                    }
                )
        return JSONResponse({"subject_id": subject_id, "results": results})
    finally:
        conn.close()


async def api_paper_questions(request: Request) -> JSONResponse:
    """Get extracted questions and subject topics for a paper."""
    paper_id = int(request.path_params["paper_id"])
    conn = _open_db()
    try:
        paper_row = conn.execute(
            "SELECT id, subject_id, file_name, year, status FROM papers WHERE id = ?",
            (paper_id,),
        ).fetchone()
        if paper_row is None:
            return JSONResponse({"error": "Paper not found."}, status_code=404)
        q_rows = conn.execute(
            """
            SELECT id, question_number, question_text, marks, year, question_type,
                   topic_id, is_reviewed
            FROM questions WHERE paper_id = ? ORDER BY id
            """,
            (paper_id,),
        ).fetchall()
        topics = [dict(r) for r in list_topics_for_subject(conn, int(paper_row["subject_id"]))]
        return JSONResponse(
            {
                "paper": dict(paper_row),
                "questions": [dict(r) for r in q_rows],
                "topics": topics,
            }
        )
    finally:
        conn.close()


async def api_save_reviewed(request: Request) -> JSONResponse:
    """Replace a paper's questions with reviewed edits."""
    paper_id = int(request.path_params["paper_id"])
    body = await request.json()
    raw_questions = body.get("questions", [])
    cleaned = validate_extracted_questions(raw_questions)
    conn = _open_db()
    try:
        count = replace_reviewed_questions(conn, paper_id, cleaned)
        rows = [dict(r) for r in list_questions_for_paper(conn, paper_id)]
        return JSONResponse({"saved": count, "questions": rows})
    finally:
        conn.close()


async def api_update_question_topic(request: Request) -> JSONResponse:
    """Update topic assignment for one question."""
    question_id = int(request.path_params["question_id"])
    body = await request.json()
    raw_tid = body.get("topic_id")
    topic_id = int(raw_tid) if raw_tid not in (None, "", "none") else None
    conn = _open_db()
    try:
        update_question_topic(conn, question_id, topic_id)
        return JSONResponse({"ok": True, "topic_id": topic_id})
    finally:
        conn.close()


async def api_save_syllabus(request: Request) -> JSONResponse:
    """Parse and save syllabus from uploaded file or pasted text, then match questions."""
    content_type = request.headers.get("content-type", "")
    if "multipart/form-data" in content_type:
        form = await request.form()
        subject_id = int(str(form.get("subject_id") or 0))
        raw_text = str(form.get("text") or "").strip()
        uploaded = form.get("file")
        if uploaded is not None and hasattr(uploaded, "read"):
            data = await uploaded.read()
            if data:
                raw_text = load_syllabus_text(getattr(uploaded, "filename", "syllabus.txt"), data)
    else:
        body = await request.json()
        subject_id = int(body.get("subject_id", 0))
        raw_text = str(body.get("text") or "").strip()

    if not subject_id or not raw_text:
        return JSONResponse(
            {"error": "Select a subject and provide syllabus text."},
            status_code=400,
        )

    conn = _open_db()
    try:
        units = parse_syllabus(raw_text)
        saved_topics = save_syllabus_units(conn, subject_id, units)
        matched = match_subject_questions(conn, subject_id)
        return JSONResponse({"ok": True, "saved_topics": saved_topics, "matched": matched})
    finally:
        conn.close()


async def api_predict(request: Request) -> JSONResponse:
    """Return ranked topics, evidence, warnings, skipped topics, and backtest."""
    raw_sid = request.query_params.get("subject_id")
    if not raw_sid or not raw_sid.isdigit():
        return JSONResponse({"error": "subject_id is required."}, status_code=400)
    subject_id = int(raw_sid)
    top_k = max(1, min(15, int(request.query_params.get("top_k", "5"))))

    conn = _open_db()
    try:
        topics = [dict(r) for r in list_topics_for_subject(conn, subject_id)]
        questions = [dict(r) for r in list_subject_questions(conn, subject_id)]
        papers = list_papers(conn, subject_id)
        warnings = check_data_sufficiency(questions, paper_count=len(papers))
        ranked = rank_topics(questions, topics) if topics else []
        skipped = [r for r in ranked if r["frequency"] == 0]
        backtest = run_backtest(questions, topics, top_k=top_k) if topics else None
        return JSONResponse(
            {
                "ranked": ranked,
                "skipped": skipped,
                "warnings": warnings,
                "backtest": backtest,
                "topics_count": len(topics),
                "questions_count": len(questions),
                "papers_count": len(papers),
            }
        )
    finally:
        conn.close()


async def api_get_pattern(request: Request) -> JSONResponse:
    """Get saved or default exam pattern for a subject."""
    subject_id = int(request.query_params.get("subject_id", "0"))
    conn = _open_db()
    try:
        saved = get_pattern(conn, subject_id) if subject_id else None
        pattern = PaperPattern.from_dict(saved) if saved else default_paper_pattern()
        return JSONResponse({"pattern": pattern.to_dict()})
    finally:
        conn.close()


async def api_save_pattern(request: Request) -> JSONResponse:
    """Validate and save exam pattern."""
    body = await request.json()
    subject_id = int(body.get("subject_id", 0))
    pattern = PaperPattern.from_dict(body.get("pattern", {}))
    ok, err = pattern.validate()
    if not ok:
        return JSONResponse({"error": err}, status_code=400)
    conn = _open_db()
    try:
        save_pattern(conn, subject_id, pattern.to_dict())
        return JSONResponse({"ok": True, "pattern": pattern.to_dict()})
    finally:
        conn.close()


async def api_list_mocks(request: Request) -> JSONResponse:
    """List saved mock papers for a subject."""
    subject_id = int(request.query_params.get("subject_id", "0"))
    conn = _open_db()
    try:
        rows = [dict(r) for r in list_mocks(conn, subject_id)] if subject_id else []
        return JSONResponse({"mocks": rows})
    finally:
        conn.close()


async def api_generate_mock(request: Request) -> JSONResponse:
    """Generate and persist a mock paper."""
    settings = load_settings()
    body = await request.json()
    subject_id = int(body.get("subject_id", 0))
    title = str(body.get("title") or "Practice Mock Paper").strip()
    conn = _open_db()
    try:
        subj = conn.execute(
            "SELECT code, name FROM subjects WHERE id = ?", (subject_id,)
        ).fetchone()
        if subj is None:
            return JSONResponse({"error": "Subject not found."}, status_code=404)
        subject_label = f"{subj['code']} — {subj['name']}"
        saved_pat = get_pattern(conn, subject_id)
        pattern = PaperPattern.from_dict(saved_pat) if saved_pat else default_paper_pattern()
        topics = [dict(r) for r in list_topics_for_subject(conn, subject_id)]
        questions = [dict(r) for r in list_subject_questions(conn, subject_id)]
        ranked = rank_topics(questions, topics)
        paper = build_mock_paper(
            pattern=pattern,
            ranked_topics=ranked,
            subject_name=subject_label,
            settings=settings,
        )
        mock_id = save_mock_paper(conn, subject_id, title, paper)
        return JSONResponse({"mock_id": mock_id, "paper": paper})
    finally:
        conn.close()


async def api_get_mock(request: Request) -> JSONResponse:
    """Fetch a single saved mock paper."""
    mock_id = int(request.path_params["mock_id"])
    conn = _open_db()
    try:
        paper = get_mock(conn, mock_id)
        if paper is None:
            return JSONResponse({"error": "Mock paper not found."}, status_code=404)
        return JSONResponse({"mock_id": mock_id, "paper": paper})
    finally:
        conn.close()


async def api_delete_mock(request: Request) -> JSONResponse:
    """Delete a saved mock paper."""
    mock_id = int(request.path_params["mock_id"])
    conn = _open_db()
    try:
        delete_mock(conn, mock_id)
        return JSONResponse({"ok": True})
    finally:
        conn.close()


async def api_replace_mock_question(request: Request) -> JSONResponse:
    """Regenerate one question inside a mock paper."""
    settings = load_settings()
    mock_id = int(request.path_params["mock_id"])
    body = await request.json()
    q_num = str(body.get("question_number", ""))
    conn = _open_db()
    try:
        paper = get_mock(conn, mock_id)
        if paper is None:
            return JSONResponse({"error": "Mock paper not found."}, status_code=404)
        updated = replace_mock_question(
            paper, q_num, str(paper.get("subject_name", "")), settings=settings
        )
        conn.execute(
            "UPDATE mocks SET paper_json = ? WHERE id = ?",
            (json.dumps(updated, ensure_ascii=False), mock_id),
        )
        conn.commit()
        return JSONResponse({"mock_id": mock_id, "paper": updated})
    finally:
        conn.close()


async def api_export_mock(request: Request) -> Response:
    """Export a mock paper as downloadable Markdown."""
    mock_id = int(request.path_params["mock_id"])
    conn = _open_db()
    try:
        paper = get_mock(conn, mock_id)
        if paper is None:
            return JSONResponse({"error": "Mock paper not found."}, status_code=404)
        md = export_mock_markdown(paper)
        return PlainTextResponse(
            md,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="mock_paper_{mock_id}.md"'},
        )
    finally:
        conn.close()


async def api_list_notes(request: Request) -> JSONResponse:
    """List indexed study notes for a subject."""
    subject_id = int(request.query_params.get("subject_id", "0"))
    conn = _open_db()
    try:
        notes = [dict(r) for r in list_notes(conn, subject_id)] if subject_id else []
        return JSONResponse({"notes": notes})
    finally:
        conn.close()


async def api_upload_notes(request: Request) -> JSONResponse:
    """Upload and FTS5-index study notes."""
    form = await request.form()
    subject_id = int(str(form.get("subject_id") or 0))
    uploads = form.getlist("files")
    conn = _open_db()
    results: list[dict[str, Any]] = []
    try:
        for item in uploads:
            if not hasattr(item, "read"):
                continue
            filename = getattr(item, "filename", "note.txt")
            data = await item.read()
            ok, err = validate_note_upload(filename, data)
            if not ok:
                results.append({"file": filename, "ok": False, "message": err})
                continue
            note_id, chunk_count, created = ingest_note(conn, subject_id, filename, data)
            msg = (
                f"Indexed {chunk_count} chunks (note #{note_id})."
                if created
                else f"Already indexed (note #{note_id})."
            )
            results.append({"file": filename, "ok": True, "message": msg})
        return JSONResponse({"results": results})
    finally:
        conn.close()


async def api_delete_note(request: Request) -> JSONResponse:
    """Delete a note and remove its chunks from FTS5."""
    note_id = int(request.path_params["note_id"])
    conn = _open_db()
    try:
        delete_note(conn, note_id)
        return JSONResponse({"ok": True})
    finally:
        conn.close()


async def api_get_chat(request: Request) -> JSONResponse:
    """Get chat history and top ranked topics for a subject."""
    subject_id = int(request.query_params.get("subject_id", "0"))
    conn = _open_db()
    try:
        messages = list_chat_messages(conn, subject_id) if subject_id else []
        topics = (
            [dict(r) for r in list_topics_for_subject(conn, subject_id)] if subject_id else []
        )
        questions = (
            [dict(r) for r in list_subject_questions(conn, subject_id)] if subject_id else []
        )
        ranked = rank_topics(questions, topics)[:5] if topics else []
        return JSONResponse({"messages": messages, "top_topics": ranked})
    finally:
        conn.close()


async def api_send_chat(request: Request) -> JSONResponse:
    """Ask the local notes tutor and persist the turn."""
    settings = load_settings()
    body = await request.json()
    subject_id = int(body.get("subject_id", 0))
    prompt = str(body.get("prompt") or "").strip()
    depth = str(body.get("depth") or "standard").strip().lower()
    if not subject_id or not prompt:
        return JSONResponse({"error": "Provide subject_id and prompt."}, status_code=400)

    conn = _open_db()
    try:
        save_chat_message(conn, subject_id, "user", prompt)
        try:
            res = answer_question(conn, subject_id, prompt, depth=depth, settings=settings)
        except (OllamaError, ValueError) as exc:
            return JSONResponse({"error": friendly_ollama_error(exc)}, status_code=503)
        formatted = format_tutor_answer(res)
        subject_questions = [dict(r) for r in list_subject_questions(conn, subject_id)]
        related = find_related_questions(prompt, subject_questions)
        save_chat_message(
            conn,
            subject_id,
            "assistant",
            formatted,
            notice=str(res.get("notice", "")),
            citations=list(res.get("citation_labels", [])),
        )
        return JSONResponse(
            {
                "content": formatted,
                "notice": res.get("notice", ""),
                "citations": res.get("citation_labels", []),
                "related_questions": related,
            }
        )
    finally:
        conn.close()


async def api_clear_chat(request: Request) -> JSONResponse:
    """Clear tutor chat history for a subject."""
    subject_id = int(request.query_params.get("subject_id", "0"))
    conn = _open_db()
    try:
        clear_chat_messages(conn, subject_id)
        return JSONResponse({"ok": True})
    finally:
        conn.close()


async def api_quiz_generate(request: Request) -> JSONResponse:
    """Generate a mixed MCQ + written topic quiz."""
    settings = load_settings()
    body = await request.json()
    topic_name = str(body.get("topic_name") or "").strip()
    count = max(2, min(8, int(body.get("count", 4))))
    if not topic_name:
        return JSONResponse({"error": "topic_name is required."}, status_code=400)
    try:
        questions = generate_topic_quiz(topic_name, count=count, settings=settings)
        return JSONResponse({"questions": questions})
    except (OllamaError, ValueError) as exc:
        return JSONResponse({"error": friendly_ollama_error(exc)}, status_code=503)


async def api_quiz_submit(request: Request) -> JSONResponse:
    """Grade quiz answers and save attempts."""
    settings = load_settings()
    body = await request.json()
    subject_id = int(body.get("subject_id", 0))
    raw_tid = body.get("topic_id")
    topic_id = int(raw_tid) if raw_tid not in (None, "") else None
    questions = body.get("questions", [])
    answers = body.get("answers", [])
    conn = _open_db()
    results: list[dict[str, Any]] = []
    try:
        for q, ans in zip(questions, answers, strict=False):
            ans_str = str(ans or "")
            if q.get("question_type") == "mcq":
                res = grade_choice_answer(str(q.get("correct_answer", "")), ans_str)
            else:
                res = grade_written_answer(
                    str(q.get("question_text", "")),
                    str(q.get("correct_answer", "")),
                    ans_str,
                    settings=settings,
                )
            fb = format_attempt_feedback(q, res)
            attempt_id = save_attempt(
                conn,
                subject_id,
                topic_id,
                q,
                ans_str,
                bool(res["is_correct"]),
                float(res["score"]),
                fb,
            )
            results.append(
                {
                    "attempt_id": attempt_id,
                    "question": q.get("question_text", ""),
                    "is_correct": bool(res["is_correct"]),
                    "score": float(res["score"]),
                    "feedback": fb,
                }
            )
        return JSONResponse({"results": results})
    finally:
        conn.close()


async def api_override_attempt(request: Request) -> JSONResponse:
    """Manually mark an attempt correct or incorrect."""
    attempt_id = int(request.path_params["attempt_id"])
    body = await request.json()
    is_correct = bool(body.get("is_correct", True))
    conn = _open_db()
    try:
        override_attempt_grade(conn, attempt_id, is_correct=is_correct)
        return JSONResponse({"ok": True})
    finally:
        conn.close()


async def api_revision_state(request: Request) -> JSONResponse:
    """Get weak topics, mastery chart data, streak, exam date, and daily tasks."""
    subject_id = int(request.query_params.get("subject_id", "0"))
    conn = _open_db()
    try:
        topics = [dict(r) for r in list_topics_for_subject(conn, subject_id)] if subject_id else []
        attempts = [dict(r) for r in list_attempts(conn, subject_id)] if subject_id else []
        tasks = [dict(r) for r in list_revision_tasks(conn, subject_id)] if subject_id else []
        saved_exam = get_exam_date(conn, subject_id) if subject_id else None
        default_exam = saved_exam or (date.today() + timedelta(days=14)).isoformat()
        mastery_map = compute_topic_mastery(attempts, topics)
        mastery_rows = [
            {"topic": str(t["name"]), "mastery": round(mastery_map.get(int(t["id"]), 0.0) * 100, 1)}
            for t in topics
        ]
        missed = [
            {
                "question_text": str(a["question_text"]),
                "question_type": str(a["question_type"]),
                "options": json.loads(str(a.get("options_json") or "[]")),
                "correct_answer": str(a.get("correct_answer", "")),
                "explanation": str(a.get("explanation", "")),
            }
            for a in attempts
            if not a.get("is_correct")
        ][:5]
        return JSONResponse(
            {
                "topics": topics,
                "streak": compute_study_streak(attempts),
                "attempts_count": len(attempts),
                "weak_topics": find_weak_topics(attempts, topics),
                "mastery": mastery_rows,
                "exam_date": default_exam,
                "is_past_date": is_past_exam_date(date.fromisoformat(default_exam)),
                "tasks": tasks,
                "missed_questions": missed,
            }
        )
    finally:
        conn.close()


async def api_revision_build(request: Request) -> JSONResponse:
    """Build or update the daily revision plan toward exam_date."""
    body = await request.json()
    subject_id = int(body.get("subject_id", 0))
    exam_date = date.fromisoformat(str(body.get("exam_date")))
    conn = _open_db()
    try:
        save_exam_date(conn, subject_id, exam_date.isoformat())
        topics = [dict(r) for r in list_topics_for_subject(conn, subject_id)]
        questions = [dict(r) for r in list_subject_questions(conn, subject_id)]
        attempts = [dict(r) for r in list_attempts(conn, subject_id)]
        ranked = rank_topics(questions, topics)
        mastery = compute_topic_mastery(attempts, topics)
        rev_topics = rank_revision_topics(ranked, mastery)
        plan = build_revision_plan(rev_topics, exam_date=exam_date)
        save_revision_tasks(conn, subject_id, plan)
        return JSONResponse({"ok": True, "count": len(plan)})
    finally:
        conn.close()


async def api_revision_toggle(request: Request) -> JSONResponse:
    """Toggle task completion."""
    task_id = int(request.path_params["task_id"])
    body = await request.json()
    conn = _open_db()
    try:
        set_task_done(conn, task_id, bool(body.get("done", False)))
        return JSONResponse({"ok": True})
    finally:
        conn.close()


async def api_revision_reschedule(request: Request) -> JSONResponse:
    """Move overdue incomplete tasks to today."""
    body = await request.json()
    subject_id = int(body.get("subject_id", 0))
    conn = _open_db()
    try:
        moved = reschedule_missed_tasks(conn, subject_id, date.today().isoformat())
        return JSONResponse({"moved": moved})
    finally:
        conn.close()


async def api_revision_reset(request: Request) -> JSONResponse:
    """Reset quiz attempts, revision tasks, and exam date for a subject."""
    body = await request.json()
    subject_id = int(body.get("subject_id", 0))
    conn = _open_db()
    try:
        reset_subject_progress(conn, subject_id)
        return JSONResponse({"ok": True})
    finally:
        conn.close()


async def api_backup_download(request: Request) -> Response:
    """Create and download a consistent SQLite backup file."""
    settings = load_settings()
    backup_path = settings.data_dir / "pyqpilot_backup.db"
    if not settings.db_path.exists():
        conn = _open_db()
        conn.close()
    create_backup(settings.db_path, backup_path)
    return FileResponse(
        backup_path,
        filename="pyqpilot_backup.db",
        media_type="application/octet-stream",
    )


async def index_page(request: Request) -> FileResponse:
    """Serve the local SPA index page."""
    return FileResponse(WEB_DIR / "index.html")


async def favicon_file(request: Request) -> FileResponse:
    """Serve the SVG favicon for browser /favicon.ico requests."""
    return FileResponse(WEB_DIR / "favicon.svg", media_type="image/svg+xml")


routes = [
    Route("/", index_page),
    Route("/favicon.ico", favicon_file),
    Route("/api/overview", api_overview),
    Route("/api/subjects", api_create_subject, methods=["POST"]),
    Route("/api/sample", api_seed_sample, methods=["POST"]),
    Route("/api/papers", api_list_papers),
    Route("/api/papers/upload", api_upload_papers, methods=["POST"]),
    Route("/api/papers/{paper_id:int}/questions", api_paper_questions),
    Route("/api/papers/{paper_id:int}/questions", api_save_reviewed, methods=["POST"]),
    Route("/api/questions/{question_id:int}/topic", api_update_question_topic, methods=["PATCH"]),
    Route("/api/syllabus", api_save_syllabus, methods=["POST"]),
    Route("/api/predict", api_predict),
    Route("/api/pattern", api_get_pattern),
    Route("/api/pattern", api_save_pattern, methods=["POST"]),
    Route("/api/mocks", api_list_mocks),
    Route("/api/mocks/generate", api_generate_mock, methods=["POST"]),
    Route("/api/mocks/{mock_id:int}", api_get_mock),
    Route("/api/mocks/{mock_id:int}", api_delete_mock, methods=["DELETE"]),
    Route("/api/mocks/{mock_id:int}/replace", api_replace_mock_question, methods=["POST"]),
    Route("/api/mocks/{mock_id:int}/export", api_export_mock),
    Route("/api/notes", api_list_notes),
    Route("/api/notes/upload", api_upload_notes, methods=["POST"]),
    Route("/api/notes/{note_id:int}", api_delete_note, methods=["DELETE"]),
    Route("/api/chat", api_get_chat),
    Route("/api/chat", api_send_chat, methods=["POST"]),
    Route("/api/chat", api_clear_chat, methods=["DELETE"]),
    Route("/api/quiz/generate", api_quiz_generate, methods=["POST"]),
    Route("/api/quiz/submit", api_quiz_submit, methods=["POST"]),
    Route("/api/attempts/{attempt_id:int}/override", api_override_attempt, methods=["POST"]),
    Route("/api/revision", api_revision_state),
    Route("/api/revision/build", api_revision_build, methods=["POST"]),
    Route("/api/revision/{task_id:int}", api_revision_toggle, methods=["PATCH"]),
    Route("/api/revision/reschedule", api_revision_reschedule, methods=["POST"]),
    Route("/api/revision/reset", api_revision_reset, methods=["POST"]),
    Route("/api/backup", api_backup_download),
    Mount("/static", app=StaticFiles(directory=str(WEB_DIR)), name="static"),
]

app = Starlette(routes=routes)
