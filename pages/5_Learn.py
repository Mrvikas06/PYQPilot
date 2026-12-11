"""Notes upload, FTS5 search, and cited local-Ollama study tutor."""

import streamlit as st

from pyqpilot.config import load_settings
from pyqpilot.db import delete_note, get_connection, init_db, list_notes, list_subjects
from pyqpilot.learn import answer_question, format_tutor_answer, ingest_note, validate_note_upload


def main() -> None:
    """Render the study tutor and notes management screen."""
    settings = load_settings()
    st.set_page_config(page_title="Learn — PYQPilot", page_icon="🎓", layout="wide")
    st.title("Study Tutor")
    st.caption("Answers are grounded in your uploaded notes; outside knowledge is labeled.")

    conn = get_connection(settings.db_path)
    init_db(conn)
    subjects = list_subjects(conn)
    if not subjects:
        st.info("No subjects found yet. Upload a paper on the Upload page first.")
        conn.close()
        return

    subject_map = {f"{s['code']} — {s['name']}": int(s["id"]) for s in subjects}
    selected_label = st.selectbox("Subject", options=list(subject_map.keys()))
    subject_id = subject_map[selected_label]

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

    history_key = f"chat_history_{subject_id}"
    if history_key not in st.session_state:
        st.session_state[history_key] = []

    for msg in st.session_state[history_key]:
        with st.chat_message(msg["role"]):
            if msg.get("notice"):
                st.warning(msg["notice"])
            st.markdown(msg["content"])
            if msg.get("citations"):
                st.caption("Sources: " + ", ".join(msg["citations"]))

    prompt = st.chat_input("Ask a concept from your notes...")
    if prompt:
        st.session_state[history_key].append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.write(prompt)
        with st.chat_message("assistant"):
            res = answer_question(conn, subject_id, prompt, settings=settings)
            formatted = format_tutor_answer(res)
            if res.get("notice"):
                st.warning(res["notice"])
            st.markdown(formatted)
            if res.get("citation_labels"):
                st.caption("Sources: " + ", ".join(res["citation_labels"]))
            st.session_state[history_key].append(
                {
                    "role": "assistant",
                    "content": formatted,
                    "notice": res.get("notice", ""),
                    "citations": res.get("citation_labels", []),
                }
            )

    conn.close()


if __name__ == "__main__":
    main()
