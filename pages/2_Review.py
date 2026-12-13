"""Review and edit extracted questions before final save."""

import pandas as pd
import streamlit as st

from pyqpilot.config import load_settings
from pyqpilot.db import (
    get_connection,
    init_db,
    list_papers,
    list_questions_for_paper,
    list_topics_for_subject,
    replace_reviewed_questions,
    update_question_topic,
)
from pyqpilot.ingest import validate_extracted_questions
from pyqpilot.ui import apply_base_layout, render_sunset_stripe


def main() -> None:
    """Render the question review screen."""
    settings = load_settings()
    st.set_page_config(page_title="Review Questions — PYQPilot", page_icon="✏️", layout="wide")
    apply_base_layout()
    st.title("Review Extracted Questions")

    conn = get_connection(settings.db_path)
    init_db(conn)
    papers = list_papers(conn)

    if not papers:
        st.info("No papers found. Upload a PDF on the Upload page first.")
        conn.close()
        render_sunset_stripe()
        return

    paper_map = {
        f"#{row['id']} — {row['file_name']} ({row['year'] or 'Unknown'}) [{row['status']}]": row
        for row in papers
    }
    selected = st.selectbox("Select Paper", options=list(paper_map.keys()))
    selected_paper = paper_map[selected]
    paper_id = int(selected_paper["id"])
    subject_id = int(selected_paper["subject_id"])

    rows = [dict(r) for r in list_questions_for_paper(conn, paper_id)]
    if not rows:
        st.warning("No questions extracted for this paper yet.")
        conn.close()
        render_sunset_stripe()
        return

    df = pd.DataFrame(rows)[
        ["question_number", "question_text", "marks", "year", "question_type"]
    ]
    edited_df = st.data_editor(
        df,
        num_rows="dynamic",
        use_container_width=True,
        column_config={
            "question_number": st.column_config.TextColumn("No.", width="small"),
            "question_text": st.column_config.TextColumn("Question", width="large"),
            "marks": st.column_config.NumberColumn("Marks", min_value=0, max_value=100),
            "year": st.column_config.NumberColumn("Year", min_value=2000, max_value=2035),
            "question_type": st.column_config.SelectboxColumn(
                "Type", options=["short", "long", "mcq", "numerical", "unknown"]
            ),
        },
        key=f"editor_{paper_id}",
    )

    if st.button("Save Reviewed Questions", type="primary"):
        records = edited_df.fillna("").to_dict(orient="records")
        for rec in records:
            if rec.get("year") == "":
                rec["year"] = None
            elif rec.get("year") is not None:
                rec["year"] = int(rec["year"])
        cleaned = validate_extracted_questions(records)
        saved_count = replace_reviewed_questions(conn, paper_id, cleaned)
        st.success(f"Saved {saved_count} reviewed questions for paper #{paper_id}.")

    topics = list_topics_for_subject(conn, subject_id)
    if topics:
        st.subheader("Topic Matches")
        topic_options: dict[str, int | None] = {"(Unmatched)": None}
        for t in topics:
            topic_options[f"Unit {t['unit_number']}: {t['name']}"] = int(t["id"])
        id_to_label = {val: key for key, val in topic_options.items()}

        refreshed = conn.execute(
            "SELECT id, question_number, question_text, topic_id FROM questions WHERE paper_id = ?",
            (paper_id,),
        ).fetchall()
        for q_row in refreshed:
            current_label = id_to_label.get(q_row["topic_id"], "(Unmatched)")
            prefix = "⚠️ " if q_row["topic_id"] is None else ""
            chosen = st.selectbox(
                f"{prefix}Q{q_row['question_number']}: {str(q_row['question_text'])[:90]}",
                options=list(topic_options.keys()),
                index=list(topic_options.keys()).index(current_label),
                key=f"topic_q_{q_row['id']}",
            )
            new_topic_id = topic_options[chosen]
            if new_topic_id != q_row["topic_id"]:
                update_question_topic(conn, int(q_row["id"]), new_topic_id)

    conn.close()
    render_sunset_stripe()


if __name__ == "__main__":
    main()
