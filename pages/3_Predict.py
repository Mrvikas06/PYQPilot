"""Predict likely exam topics with past-paper evidence and backtest."""

import pandas as pd
import streamlit as st

from pyqpilot.config import load_settings
from pyqpilot.db import (
    get_connection,
    init_db,
    list_papers,
    list_subject_questions,
    list_subjects,
    list_topics_for_subject,
    save_syllabus_units,
)
from pyqpilot.predict import (
    check_data_sufficiency,
    load_syllabus_text,
    match_subject_questions,
    parse_syllabus,
    rank_topics,
    run_backtest,
)
from pyqpilot.ui import apply_base_layout, render_sunset_stripe


def main() -> None:
    """Render the topic prediction and syllabus screen."""
    settings = load_settings()
    st.set_page_config(page_title="Predict Topics — PYQPilot", page_icon="📊", layout="wide")
    apply_base_layout()
    st.title("Topic Predictions")
    st.caption(
        "Predictions are probabilities backed by past-paper evidence, never guarantees. "
        "All syllabus topics are shown."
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

    with st.expander("Load or Update Syllabus"):
        syllabus_file = st.file_uploader(
            "Upload syllabus (.txt, .md, .pdf)", type=["txt", "md", "pdf"]
        )
        pasted_syllabus = st.text_area("Or paste syllabus text", height=140)
        if st.button("Save Syllabus & Match Questions"):
            raw_text = (
                load_syllabus_text(syllabus_file.name, syllabus_file.getvalue())
                if syllabus_file is not None
                else pasted_syllabus.strip()
            )
            if not raw_text:
                st.warning("Please upload a syllabus file or paste syllabus text.")
            else:
                units = parse_syllabus(raw_text)
                saved_topics = save_syllabus_units(conn, subject_id, units)
                matched = match_subject_questions(conn, subject_id)
                st.success(f"Saved {saved_topics} topics and matched {matched} questions.")

    topics = [dict(r) for r in list_topics_for_subject(conn, subject_id)]
    questions = [dict(r) for r in list_subject_questions(conn, subject_id)]
    papers = list_papers(conn, subject_id)

    for msg in check_data_sufficiency(questions, paper_count=len(papers)):
        st.warning(msg)

    if not topics:
        st.info("Load a syllabus above to see ranked topics.")
        conn.close()
        render_sunset_stripe()
        return

    ranked = rank_topics(questions, topics)
    unit_numbers = sorted({int(r["unit_number"]) for r in ranked})
    unit_choices = ["All Units"] + [f"Unit {num}" for num in unit_numbers]
    selected_unit = st.selectbox("Filter by Unit", options=unit_choices)
    if selected_unit != "All Units":
        target_unit = int(selected_unit.replace("Unit ", ""))
        visible_ranked = [r for r in ranked if int(r["unit_number"]) == target_unit]
    else:
        visible_ranked = ranked

    st.subheader("Ranked Topics")
    table_rows = [
        {
            "Unit": f"Unit {r['unit_number']}",
            "Topic": r["topic_name"],
            "Score": r["score"],
            "Appearances": r["frequency"],
            "Recency": r["recency_score"],
            "Marks": r["marks_score"],
            "Gap": r["gap_score"],
            "Syllabus": r["syllabus_score"],
        }
        for r in visible_ranked
    ]
    st.dataframe(pd.DataFrame(table_rows), use_container_width=True)

    st.subheader("Topic Evidence")
    for item in visible_ranked:
        if not item["evidence"]:
            continue
        label = (
            f"Unit {item['unit_number']}: {item['topic_name']} "
            f"(Score: {item['score']:.2f}, Hits: {item['frequency']})"
        )
        with st.expander(label):
            for q in item["evidence"]:
                year_label = q.get("year") or "Unknown"
                marks_label = q.get("marks") or 0
                st.markdown(
                    f"- **{year_label} | {marks_label} marks | Q{q.get('question_number', '')}:** "
                    f"{q.get('question_text', '')}"
                )

    skipped = [item for item in visible_ranked if item["frequency"] == 0]
    if skipped:
        with st.expander(f"Skipped / Unseen Syllabus Topics ({len(skipped)})"):
            for item in skipped:
                st.write(f"- Unit {item['unit_number']}: {item['topic_name']}")

    st.subheader("Backtest on Hidden Latest Paper")
    top_k = st.slider("Top-K Topics Evaluated", min_value=1, max_value=15, value=5)
    bt = run_backtest(questions, topics, top_k=top_k)
    if bt["actual_count"] == 0:
        st.info("Need at least 2 distinct exam years with matched topics to run backtest.")
    else:
        c1, c2, c3 = st.columns(3)
        c1.metric("Hidden Year", str(bt["latest_year"]))
        c2.metric(
            "PYQPilot Hit Rate",
            f"{bt['model_hit_rate'] * 100:.0f}%",
            delta=f"{bt['model_hits']}/{min(top_k, bt['actual_count'])} hits",
        )
        c3.metric(
            "Frequency Baseline",
            f"{bt['baseline_hit_rate'] * 100:.0f}%",
            delta=f"{bt['baseline_hits']}/{min(top_k, bt['actual_count'])} hits",
        )
        if bt["beats_baseline"]:
            st.success("PYQPilot ranking beat the plain frequency baseline on the hidden paper.")
        else:
            st.info("PYQPilot matched or trailed the plain frequency baseline on this dataset.")

    conn.close()
    render_sunset_stripe()


if __name__ == "__main__":
    main()
