"""Mock paper generator, pattern editor, preview, and export."""

import pandas as pd
import streamlit as st

from pyqpilot.config import load_settings
from pyqpilot.db import get_connection, get_pattern, init_db, list_subjects, save_pattern
from pyqpilot.mock import PaperPattern, PaperSection, default_paper_pattern


def main() -> None:
    """Render the mock paper builder and pattern editor."""
    settings = load_settings()
    st.set_page_config(page_title="Mock Paper — PYQPilot", page_icon="📝", layout="wide")
    st.title("Mock Paper Builder")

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

    saved = get_pattern(conn, subject_id)
    pattern = PaperPattern.from_dict(saved) if saved else default_paper_pattern()

    with st.expander("Exam Pattern Settings"):
        c1, c2, c3 = st.columns(3)
        pat_name = c1.text_input("Pattern Name", value=pattern.name)
        total_marks = c2.number_input(
            "Total Marks", min_value=10.0, max_value=200.0, value=float(pattern.total_marks)
        )
        duration = c3.number_input(
            "Duration (mins)", min_value=30, max_value=360, value=int(pattern.duration_minutes)
        )

        sec_df = pd.DataFrame(
            [
                {
                    "name": s.name,
                    "question_type": s.question_type,
                    "attempt_count": s.attempt_count,
                    "pool_count": s.pool_count,
                    "marks_each": s.marks_each,
                    "has_internal_choice": s.has_internal_choice,
                }
                for s in pattern.sections
            ]
        )
        edited_df = st.data_editor(sec_df, num_rows="dynamic", use_container_width=True)

        if st.button("Save Pattern"):
            new_sections = [
                PaperSection(
                    name=str(row["name"]),
                    question_type=str(row["question_type"]),
                    attempt_count=int(row["attempt_count"]),
                    pool_count=int(row["pool_count"]),
                    marks_each=float(row["marks_each"]),
                    has_internal_choice=bool(row["has_internal_choice"]),
                )
                for row in edited_df.to_dict(orient="records")
                if str(row.get("name", "")).strip()
            ]
            new_pattern = PaperPattern(
                name=pat_name,
                total_marks=float(total_marks),
                duration_minutes=int(duration),
                sections=new_sections,
            )
            ok, err = new_pattern.validate()
            if not ok:
                st.error(err)
            else:
                save_pattern(conn, subject_id, new_pattern.to_dict())
                st.success(f"Saved pattern '{new_pattern.name}' ({new_pattern.total_marks} marks).")

    conn.close()


if __name__ == "__main__":
    main()
