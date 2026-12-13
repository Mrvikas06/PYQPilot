"""Mock paper generator, pattern editor, preview, and export."""

import pandas as pd
import streamlit as st

from pyqpilot.config import load_settings
from pyqpilot.db import (
    delete_mock,
    get_connection,
    get_mock,
    get_pattern,
    init_db,
    list_mocks,
    list_subject_questions,
    list_subjects,
    list_topics_for_subject,
    save_mock_paper,
    save_pattern,
)
from pyqpilot.mock import (
    PaperPattern,
    PaperSection,
    build_mock_paper,
    default_paper_pattern,
    export_mock_markdown,
    replace_mock_question,
)
from pyqpilot.predict import rank_topics
from pyqpilot.ui import apply_base_layout, render_sunset_stripe


def main() -> None:
    """Render the mock paper builder and pattern editor."""
    settings = load_settings()
    st.set_page_config(page_title="Mock Paper — PYQPilot", page_icon="📝", layout="wide")
    apply_base_layout()
    st.title("Mock Paper Builder")
    st.warning(
        "Practice only: questions are generated from topic likelihood scores and are not "
        "guaranteed to appear in the actual exam."
    )

    conn = get_connection(settings.db_path)
    init_db(conn)
    subjects = list_subjects(conn)
    if not subjects:
        st.info("No subjects found yet. Upload a paper on the Upload page first.")
        conn.close()
        render_sunset_stripe()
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

    topics = [dict(r) for r in list_topics_for_subject(conn, subject_id)]
    questions = [dict(r) for r in list_subject_questions(conn, subject_id)]
    ranked = rank_topics(questions, topics)

    default_title = f"{selected_label.split(' — ')[0]} Practice Paper"
    mock_title = st.text_input("Mock Paper Title", value=default_title)
    if st.button("Generate Mock Paper", type="primary"):
        with st.spinner("Generating mock paper with local Ollama..."):
            paper = build_mock_paper(
                pattern=pattern,
                ranked_topics=ranked,
                subject_name=selected_label,
                settings=settings,
            )
            mock_id = save_mock_paper(conn, subject_id, mock_title, paper)
            st.session_state["active_mock"] = paper
            st.session_state["active_mock_id"] = mock_id
        st.success(f"Generated and saved mock paper #{mock_id}.")

    active_paper = st.session_state.get("active_mock")
    if active_paper:
        for warn in active_paper.get("warnings", []):
            st.caption(f"⚠️ {warn}")
        st.subheader(
            f"{active_paper['subject_name']} — {active_paper['pattern_name']} "
            f"({active_paper['total_marks']} marks, {active_paper['duration_minutes']} mins)"
        )
        current_section = ""
        for q in active_paper.get("questions", []):
            if q["section_name"] != current_section:
                current_section = q["section_name"]
                st.markdown(f"### {current_section}")
            prefix = f"**[{q['choice_label']}]** " if q.get("choice_label") else ""
            st.markdown(
                f"**Q{q['question_number']}.** {prefix}{q['question_text']} "
                f"*({q['marks']} marks)*"
            )

        with st.expander("Why these topics were picked"):
            for q in active_paper.get("questions", []):
                st.write(
                    f"- **Q{q['question_number']}** → Unit {q.get('unit_number', '?')}: "
                    f"{q.get('topic_name', '')} "
                    f"(score: {q.get('score', 0):.2f}, past hits: {q.get('frequency', 0)})"
                )

        q_nums = [str(q["question_number"]) for q in active_paper.get("questions", [])]
        if q_nums:
            r_col1, r_col2 = st.columns([2, 1])
            target_q = r_col1.selectbox("Replace Question #", options=q_nums)
            if r_col2.button("Regenerate Selected Question"):
                st.session_state["active_mock"] = replace_mock_question(
                    active_paper,
                    target_q,
                    selected_label,
                    settings=settings,
                )
                st.rerun()

        st.download_button(
            "Download Mock Paper (.md)",
            data=export_mock_markdown(active_paper),
            file_name="mock_paper.md",
            mime="text/markdown",
        )

    st.subheader("Saved Mock Papers")
    past_mocks = list_mocks(conn, subject_id)
    if not past_mocks:
        st.info("No saved mock papers yet for this subject.")
    else:
        for row in past_mocks:
            c_info, c_load, c_del = st.columns([4, 1, 1])
            c_info.write(
                f"**#{row['id']} — {row['title']}** | {row['pattern_name']} "
                f"({row['total_marks']} marks) — {row['created_at']}"
            )
            if c_load.button("Load", key=f"load_mock_{row['id']}"):
                loaded = get_mock(conn, int(row["id"]))
                if loaded is not None:
                    st.session_state["active_mock"] = loaded
                    st.session_state["active_mock_id"] = int(row["id"])
                    st.rerun()
            if c_del.button("Delete", key=f"del_mock_{row['id']}"):
                delete_mock(conn, int(row["id"]))
                if st.session_state.get("active_mock_id") == int(row["id"]):
                    st.session_state.pop("active_mock", None)
                    st.session_state.pop("active_mock_id", None)
                st.rerun()

    conn.close()
    render_sunset_stripe()


if __name__ == "__main__":
    main()
