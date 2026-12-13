"""Upload and extract previous year question papers (PDF)."""

import streamlit as st

from pyqpilot.config import load_settings
from pyqpilot.db import (
    ensure_subject,
    get_connection,
    init_db,
    insert_questions,
    list_papers,
    update_paper_text,
)
from pyqpilot.ingest import (
    read_paper_text,
    save_uploaded_paper,
    split_paper_questions,
    tag_question_details,
    validate_extracted_questions,
    validate_pdf_upload,
)
from pyqpilot.llm import OllamaError, check_ollama_health
from pyqpilot.ui import (
    apply_base_layout,
    friendly_ollama_error,
    render_sunset_stripe,
    show_empty_state,
)

DEFAULT_SUBJECTS = [
    ("CN", "Computer Networks"),
    ("DAA", "Design and Analysis of Algorithms"),
    ("FLA", "Formal Languages and Automata"),
    ("SE", "Software Engineering"),
    ("CC", "Cloud Computing"),
]


def main() -> None:
    """Render the paper upload and extraction screen."""
    settings = load_settings()
    st.set_page_config(page_title="Upload Papers — PYQPilot", page_icon="📄", layout="wide")
    apply_base_layout()
    st.title("Upload Question Papers")
    st.caption(f"{settings.university} — Semester {settings.semester}")

    ollama_ok, ollama_msg = check_ollama_health(settings)
    if ollama_ok:
        st.success(ollama_msg)
    else:
        st.warning(ollama_msg)

    conn = get_connection(settings.db_path)
    init_db(conn)

    subject_options = {f"{code} — {name}": (code, name) for code, name in DEFAULT_SUBJECTS}
    selected_label = st.selectbox("Subject", options=list(subject_options.keys()))
    code, name = subject_options[selected_label]

    col1, col2 = st.columns(2)
    with col1:
        year = st.number_input("Exam Year", min_value=2010, max_value=2030, value=2024, step=1)
    with col2:
        exam_session = st.text_input("Session (optional)", placeholder="e.g. Dec 2024")

    uploaded_files = st.file_uploader(
        "Choose PYQ PDF files (max 25 MB each)",
        type=["pdf"],
        accept_multiple_files=True,
        help="Upload digital or scanned question paper PDFs.",
    )

    if st.button("Process Uploaded Papers", type="primary", disabled=not uploaded_files):
        subject_id = ensure_subject(conn, code, name, settings.university, settings.semester)
        for uploaded in uploaded_files:
            data = uploaded.getvalue()
            ok, err = validate_pdf_upload(uploaded.name, data)
            if not ok:
                st.error(err)
                continue

            paper_id, saved_path, created = save_uploaded_paper(
                conn=conn,
                data_dir=settings.data_dir,
                subject_id=subject_id,
                subject_code=code,
                filename=uploaded.name,
                data=data,
                year=int(year),
                exam_session=exam_session,
            )
            if not created:
                st.info(f"{uploaded.name}: already uploaded (paper #{paper_id}).")
                continue

            try:
                with st.spinner(f"Reading and splitting {uploaded.name}..."):
                    raw_text, ocr_used = read_paper_text(saved_path)
                    update_paper_text(conn, paper_id, raw_text, ocr_used, status="extracted")
                    split_qs = split_paper_questions(raw_text, settings=settings)
                    tagged_qs = tag_question_details(split_qs, paper_year=int(year))
                    checked_qs = validate_extracted_questions(tagged_qs)
                    count = insert_questions(conn, paper_id, checked_qs, reviewed=False)
                mode = "OCR" if ocr_used else "PDF text"
                st.success(f"{uploaded.name}: extracted {count} questions via {mode}.")
            except (OllamaError, RuntimeError) as exc:
                st.error(f"{uploaded.name}: {friendly_ollama_error(exc)}")

    st.subheader("Uploaded Papers")
    papers = list_papers(conn)
    if papers:
        st.dataframe([dict(row) for row in papers], use_container_width=True)
    else:
        show_empty_state(
            "No papers uploaded yet",
            "Select a subject above and upload 3–5 past PDF papers to get started.",
        )
    conn.close()
    render_sunset_stripe()


if __name__ == "__main__":
    main()
