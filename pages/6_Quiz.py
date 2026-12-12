"""Topic quizzes, grading, mastery tracking, and daily revision planner."""

import streamlit as st

from pyqpilot.config import load_settings
from pyqpilot.db import get_connection, init_db, list_subjects, list_topics_for_subject
from pyqpilot.llm import OllamaError
from pyqpilot.quiz import generate_topic_quiz


def main() -> None:
    """Render the quiz and revision screen."""
    settings = load_settings()
    st.set_page_config(page_title="Quiz & Revision — PYQPilot", page_icon="✅", layout="wide")
    st.title("Quiz & Revision Planner")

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

    topics = [dict(r) for r in list_topics_for_subject(conn, subject_id)]
    if not topics:
        st.info("No syllabus topics found yet. Load a syllabus on the Predict page first.")
        conn.close()
        return

    topic_map = {f"Unit {t['unit_number']}: {t['name']}": t for t in topics}
    c1, c2 = st.columns([3, 1])
    selected_topic_label = c1.selectbox("Topic", options=list(topic_map.keys()))
    selected_topic = topic_map[selected_topic_label]
    q_count = c2.slider("Questions", min_value=2, max_value=8, value=4)

    if st.button("Generate Quiz", type="primary"):
        try:
            with st.spinner("Generating quiz with local Ollama..."):
                quiz = generate_topic_quiz(
                    str(selected_topic["name"]),
                    count=q_count,
                    settings=settings,
                )
            st.session_state["active_quiz"] = quiz
            st.session_state["active_quiz_topic"] = selected_topic
            st.session_state.pop("active_quiz_results", None)
        except (OllamaError, ValueError) as exc:
            st.error(f"Could not generate quiz ({exc}). Make sure Ollama is running locally.")

    active_quiz = st.session_state.get("active_quiz")
    if active_quiz:
        with st.form("quiz_form"):
            answers: list[str] = []
            for idx, q in enumerate(active_quiz, start=1):
                st.markdown(f"**Q{idx}. {q['question_text']}**")
                if q["question_type"] == "mcq" and q.get("options"):
                    ans = st.radio(
                        f"Choose answer for Q{idx}",
                        options=q["options"],
                        key=f"quiz_ans_{idx}",
                        label_visibility="collapsed",
                    )
                else:
                    ans = st.text_area(
                        f"Write answer for Q{idx}",
                        key=f"quiz_ans_{idx}",
                        height=80,
                    )
                answers.append(str(ans or ""))
            submitted = st.form_submit_button("Submit Answers", type="primary")
            if submitted:
                st.session_state["active_quiz_answers"] = answers
                st.info("Answers captured — grading will run here.")

    conn.close()


if __name__ == "__main__":
    main()
