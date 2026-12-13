"""Notes upload, FTS5 search, and cited local-Ollama study tutor."""

import streamlit as st

from pyqpilot.config import load_settings
from pyqpilot.db import (
    clear_chat_messages,
    delete_note,
    get_connection,
    init_db,
    list_chat_messages,
    list_notes,
    list_subject_questions,
    list_subjects,
    list_topics_for_subject,
    save_chat_message,
)
from pyqpilot.learn import (
    answer_question,
    find_related_questions,
    format_tutor_answer,
    ingest_note,
    validate_note_upload,
)
from pyqpilot.llm import OllamaError
from pyqpilot.predict import rank_topics
from pyqpilot.ui import apply_base_layout, friendly_ollama_error, render_sunset_stripe


def main() -> None:
    """Render the study tutor and notes management screen."""
    settings = load_settings()
    st.set_page_config(page_title="Learn — PYQPilot", page_icon="🎓", layout="wide")
    apply_base_layout()
    st.title("Study Tutor")
    st.caption("Answers are grounded in your uploaded notes; outside knowledge is labeled.")

    conn = get_connection(settings.db_path)
    init_db(conn)
    subjects = list_subjects(conn)
    if not subjects:
        st.info("No subjects found yet. Upload a paper on the Upload page first.")
        conn.close()
        render_sunset_stripe()
        return

    subject_map = {f"{s['code']} — {s['name']}": int(s["id"]) for s in subjects}
    c_subj, c_clear = st.columns([4, 1])
    selected_label = c_subj.selectbox("Subject", options=list(subject_map.keys()))
    subject_id = subject_map[selected_label]
    if c_clear.button("Clear Chat"):
        clear_chat_messages(conn, subject_id)
        st.rerun()

    depth = st.radio(
        "Answer Depth",
        options=["Quick", "Standard", "Deep"],
        index=1,
        horizontal=True,
    )

    topics = [dict(r) for r in list_topics_for_subject(conn, subject_id)]
    subject_questions = [dict(r) for r in list_subject_questions(conn, subject_id)]
    ranked = rank_topics(subject_questions, topics)
    quick_prompt: str | None = None
    if ranked:
        st.caption("Top Ranked Topics (click to study):")
        top_cols = st.columns(min(5, len(ranked)))
        for idx, item in enumerate(ranked[:5]):
            if top_cols[idx].button(str(item["topic_name"]), key=f"study_topic_{item['topic_id']}"):
                quick_prompt = f"Explain {item['topic_name']} for my exam."

    with st.expander("Upload & Manage Study Notes"):
        note_files = st.file_uploader(
            "Upload notes (.pdf, .txt, .md)",
            type=["pdf", "txt", "md"],
            accept_multiple_files=True,
        )
        if st.button("Index Uploaded Notes", disabled=not note_files):
            for uploaded in note_files:
                data = uploaded.getvalue()
                ok, err = validate_note_upload(uploaded.name, data)
                if not ok:
                    st.error(err)
                    continue
                note_id, chunk_count, created = ingest_note(conn, subject_id, uploaded.name, data)
                if created:
                    st.success(f"{uploaded.name}: indexed {chunk_count} chunks (note #{note_id}).")
                else:
                    st.info(f"{uploaded.name}: already indexed (note #{note_id}).")

        notes = list_notes(conn, subject_id)
        for row in notes:
            c1, c2 = st.columns([4, 1])
            c1.write(f"**{row['file_name']}** — {row['chunk_count']} chunks")
            if c2.button("Delete", key=f"del_note_{row['id']}"):
                delete_note(conn, int(row["id"]))
                st.rerun()

    history = list_chat_messages(conn, subject_id)
    for msg in history:
        with st.chat_message(str(msg["role"])):
            if msg.get("notice"):
                st.warning(str(msg["notice"]))
            st.markdown(str(msg["content"]))
            if msg.get("citations"):
                st.caption("Sources: " + ", ".join(msg["citations"]))  # type: ignore[arg-type]

    typed_prompt = st.chat_input("Ask a concept from your notes...")
    prompt = quick_prompt or typed_prompt
    if prompt:
        save_chat_message(conn, subject_id, "user", prompt)
        with st.chat_message("user"):
            st.write(prompt)
        with st.chat_message("assistant"):
            try:
                res = answer_question(
                    conn, subject_id, prompt, depth=depth.lower(), settings=settings
                )
            except (OllamaError, ValueError) as exc:
                st.error(friendly_ollama_error(exc))
                res = None

            if res is not None:
                formatted = format_tutor_answer(res)
                if res.get("notice"):
                    st.warning(res["notice"])
                st.markdown(formatted)
                if res.get("citation_labels"):
                    st.caption("Sources: " + ", ".join(res["citation_labels"]))
                related = find_related_questions(prompt, subject_questions)
                if related:
                    with st.expander("Related Past Paper Questions"):
                        for rq in related:
                            st.write(
                                f"- **{rq.get('year') or 'Unknown'} "
                                f"({rq.get('marks', 0)} marks):** "
                                f"{rq.get('question_text', '')}"
                            )
                save_chat_message(
                    conn,
                    subject_id,
                    "assistant",
                    formatted,
                    notice=str(res.get("notice", "")),
                    citations=list(res.get("citation_labels", [])),
                )

    conn.close()
    render_sunset_stripe()


if __name__ == "__main__":
    main()
