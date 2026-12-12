"""Topic quizzes, grading, mastery tracking, and daily revision planner."""

import json

import streamlit as st

from pyqpilot.config import load_settings
from pyqpilot.db import (
    get_connection,
    init_db,
    list_attempts,
    list_subjects,
    list_topics_for_subject,
    override_attempt_grade,
    save_attempt,
)
from pyqpilot.llm import OllamaError
from pyqpilot.quiz import (
    find_weak_topics,
    format_attempt_feedback,
    generate_topic_quiz,
    grade_choice_answer,
    grade_written_answer,
)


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
                topic_meta = st.session_state.get("active_quiz_topic") or selected_topic
                results = []
                for q, ans in zip(active_quiz, answers, strict=False):
                    if q["question_type"] == "mcq":
                        res = grade_choice_answer(str(q.get("correct_answer", "")), ans)
                    else:
                        res = grade_written_answer(
                            str(q.get("question_text", "")),
                            str(q.get("correct_answer", "")),
                            ans,
                            settings=settings,
                        )
                    fb = format_attempt_feedback(q, res)
                    attempt_id = save_attempt(
                        conn,
                        subject_id,
                        int(topic_meta["id"]),
                        q,
                        ans,
                        bool(res["is_correct"]),
                        float(res["score"]),
                        fb,
                    )
                    results.append(
                        {
                            "attempt_id": attempt_id,
                            "question": q["question_text"],
                            "is_correct": bool(res["is_correct"]),
                            "score": float(res["score"]),
                            "feedback": fb,
                        }
                    )
                st.session_state["active_quiz_results"] = results

    quiz_results = st.session_state.get("active_quiz_results")
    if quiz_results:
        st.subheader("Quiz Results")
        for idx, res in enumerate(quiz_results, start=1):
            badge = "✅ Correct" if res["is_correct"] else "❌ Needs review"
            st.markdown(f"**Q{idx}: {badge} ({res['score']:.0%})** — {res['feedback']}")
            if not res["is_correct"] and st.button(
                f"Override Q{idx} as Correct", key=f"ovr_{res['attempt_id']}"
            ):
                override_attempt_grade(conn, int(res["attempt_id"]), is_correct=True, score=1.0)
                res["is_correct"] = True
                res["score"] = 1.0
                st.rerun()

    attempts = [dict(r) for r in list_attempts(conn, subject_id)]
    weak = find_weak_topics(attempts, topics)
    st.subheader("Weak Topics")
    if not weak:
        st.info("No weak topics flagged yet. Take a quiz above to track mastery.")
    else:
        for item in weak:
            st.warning(
                f"Unit {item['unit_number']}: **{item['topic_name']}** — "
                f"Mastery: {item['mastery']:.0%}"
            )

    missed = [a for a in attempts if not a.get("is_correct")]
    if missed and st.button(f"Retry Missed Questions ({len(missed)})"):
        retry_items = [
            {
                "question_text": str(m["question_text"]),
                "question_type": str(m["question_type"]),
                "options": json.loads(str(m.get("options_json") or "[]")),
                "correct_answer": str(m.get("correct_answer", "")),
                "explanation": str(m.get("explanation", "")),
            }
            for m in missed[:5]
        ]
        st.session_state["active_quiz"] = retry_items
        st.session_state.pop("active_quiz_results", None)
        st.rerun()

    conn.close()


if __name__ == "__main__":
    main()
