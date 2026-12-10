"""Review and edit extracted questions before final save."""

import pandas as pd
import streamlit as st

from pyqpilot.config import load_settings
from pyqpilot.db import (
    get_connection,
    init_db,
    list_papers,
    list_questions_for_paper,
    replace_reviewed_questions,
)
from pyqpilot.ingest import validate_extracted_questions


def main() -> None:
    """Render the question review screen."""
    settings = load_settings()
    st.set_page_config(page_title="Review Questions — PYQPilot", page_icon="✏️", layout="wide")
    st.title("Review Extracted Questions")

    conn = get_connection(settings.db_path)
    init_db(conn)
    papers = list_papers(conn)

    if not papers:
        st.info("No papers found. Upload a PDF on the Upload page first.")
        conn.close()
        return

    paper_map = {
        f"#{row['id']} — {row['file_name']} ({row['year'] or 'Unknown'}) [{row['status']}]": int(
            row["id"]
        )
        for row in papers
    }
    selected = st.selectbox("Select Paper", options=list(paper_map.keys()))
    paper_id = paper_map[selected]

    rows = [dict(r) for r in list_questions_for_paper(conn, paper_id)]
    if not rows:
        st.warning("No questions extracted for this paper yet.")
        conn.close()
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

    conn.close()


if __name__ == "__main__":
    main()
