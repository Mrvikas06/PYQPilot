"""PYQPilot Streamlit home dashboard and entrypoint."""

import streamlit as st

from pyqpilot.config import load_settings
from pyqpilot.db import get_connection, init_db, list_subjects
from pyqpilot.llm import check_ollama_health
from pyqpilot.ui import apply_base_layout


def _count_rows(conn: object, table: str) -> int:
    row = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()  # type: ignore[attr-defined]
    return int(row[0]) if row else 0


def main() -> None:
    """Render the PYQPilot home dashboard."""
    settings = load_settings()
    st.set_page_config(page_title="PYQPilot", page_icon="📘", layout="wide")
    apply_base_layout()
    st.title("PYQPilot")
    st.caption(
        f"Local-first B.Tech CSE study agent — {settings.university} "
        f"(Semester {settings.semester}) | Offline after setup"
    )

    ollama_ok, ollama_msg = check_ollama_health(settings)
    if ollama_ok:
        st.success(f"Model Status: {ollama_msg}")
    else:
        st.warning(f"Model Status: {ollama_msg}")

    conn = get_connection(settings.db_path)
    init_db(conn)
    subjects = list_subjects(conn)

    if subjects:
        subject_map = {f"{s['code']} — {s['name']}": int(s["id"]) for s in subjects}
        selected = st.sidebar.selectbox("Active Subject", options=list(subject_map.keys()))
        st.session_state["active_subject_id"] = subject_map[selected]
        st.sidebar.caption(f"Selected: {selected}")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Subjects", str(len(subjects)))
    c2.metric("Papers", str(_count_rows(conn, "papers")))
    c3.metric("Questions", str(_count_rows(conn, "questions")))
    c4.metric("Notes", str(_count_rows(conn, "notes")))

    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Syllabus Topics", str(_count_rows(conn, "topics")))
    c6.metric("Mock Papers", str(_count_rows(conn, "mocks")))
    c7.metric("Quiz Attempts", str(_count_rows(conn, "attempts")))
    c8.metric("Revision Tasks", str(_count_rows(conn, "revision_tasks")))

    st.subheader("Workflow")
    st.markdown(
        """
1. **Upload** previous year PDFs (text or scanned via Tesseract OCR).
2. **Review** extracted questions and fix topic matches.
3. **Predict** likely topics with evidence and holdout backtest.
4. **Mock Paper** generator matching your exam pattern and marks.
5. **Learn** from your uploaded notes with page citations (FTS5).
6. **Quiz** yourself and auto-update your daily revision plan.
        """.strip()
    )
    conn.close()


if __name__ == "__main__":
    main()
