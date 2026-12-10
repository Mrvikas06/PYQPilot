"""Upload previous year question papers (PDF)."""

import streamlit as st

from pyqpilot.config import load_settings

DEFAULT_SUBJECTS = [
    ("CN", "Computer Networks"),
    ("DAA", "Design and Analysis of Algorithms"),
    ("FLA", "Formal Languages and Automata"),
    ("SE", "Software Engineering"),
    ("CC", "Cloud Computing"),
]


def main() -> None:
    """Render the paper upload screen."""
    settings = load_settings()
    st.set_page_config(page_title="Upload Papers — PYQPilot", page_icon="📄", layout="wide")
    st.title("Upload Question Papers")
    st.caption(f"{settings.university} — Semester {settings.semester}")

    subject_options = {f"{code} — {name}": (code, name) for code, name in DEFAULT_SUBJECTS}
    selected_label = st.selectbox("Subject", options=list(subject_options.keys()))
    col1, col2 = st.columns(2)
    with col1:
        year = st.number_input("Exam Year", min_value=2010, max_value=2030, value=2024, step=1)
    with col2:
        exam_session = st.text_input("Session (optional)", placeholder="e.g. Dec 2024")

    uploaded_files = st.file_uploader(
        "Choose PYQ PDF files",
        type=["pdf"],
        accept_multiple_files=True,
    )

    if st.button("Process Uploaded Papers", type="primary", disabled=not uploaded_files):
        _ = (selected_label, year, exam_session)
        st.info("Upload validation and PDF extraction will run here.")


if __name__ == "__main__":
    main()
