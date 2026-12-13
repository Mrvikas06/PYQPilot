"""Topic quizzes, grading, mastery tracking, and daily revision planner."""

import json
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from pyqpilot.config import load_settings
from pyqpilot.db import (
    get_connection,
    get_exam_date,
    init_db,
    list_attempts,
    list_revision_tasks,
    list_subject_questions,
    list_subjects,
    list_topics_for_subject,
    override_attempt_grade,
    reschedule_missed_tasks,
    reset_subject_progress,
    save_attempt,
    save_exam_date,
    save_revision_tasks,
    set_task_done,
)
from pyqpilot.llm import OllamaError
from pyqpilot.predict import rank_topics
from pyqpilot.quiz import (
    build_revision_plan,
    compute_study_streak,
    compute_topic_mastery,
    find_weak_topics,
    format_attempt_feedback,
    generate_topic_quiz,
    grade_choice_answer,
    grade_written_answer,
    is_past_exam_date,
    rank_revision_topics,
)
from pyqpilot.ui import apply_base_layout, render_sunset_stripe


def main() -> None:
    """Render the quiz and revision screen."""
    settings = load_settings()
    st.set_page_config(page_title="Quiz & Revision — PYQPilot", page_icon="✅", layout="wide")
    apply_base_layout()
    st.title("Quiz & Revision Planner")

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

    topics = [dict(r) for r in list_topics_for_subject(conn, subject_id)]
    if not topics:
        st.info("No syllabus topics found yet. Load a syllabus on the Predict page first.")
        conn.close()
        render_sunset_stripe()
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
                        f"Select answer for Q{idx}",
                        options=q["options"],
                        key=f"quiz_ans_{idx}",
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
    streak = compute_study_streak(attempts)
    m1, m2 = st.columns(2)
    m1.metric("Study Streak", f"{streak} day(s)")
    m2.metric("Quiz Attempts", str(len(attempts)))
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

    st.subheader("Daily Revision Plan")
    saved_exam = get_exam_date(conn, subject_id)
    default_exam = (
        date.fromisoformat(saved_exam) if saved_exam else date.today() + timedelta(days=14)
    )
    c_date, c_btn = st.columns([2, 1])
    exam_date = c_date.date_input("Exam Date", value=default_exam)
    if is_past_exam_date(exam_date):
        st.warning("Exam date is in the past — scheduling urgent review for today.")

    if c_btn.button("Build / Update Plan"):
        save_exam_date(conn, subject_id, exam_date.isoformat())
        subject_questions = [dict(r) for r in list_subject_questions(conn, subject_id)]
        ranked = rank_topics(subject_questions, topics)
        mastery = compute_topic_mastery(attempts, topics)
        rev_topics = rank_revision_topics(ranked, mastery)
        plan = build_revision_plan(rev_topics, exam_date=exam_date)
        save_revision_tasks(conn, subject_id, plan)
        st.success(f"Built {len(plan)} daily revision tasks.")

    tasks = list_revision_tasks(conn, subject_id)
    if tasks and st.button("Reschedule Missed Tasks to Today"):
        moved = reschedule_missed_tasks(conn, subject_id, date.today().isoformat())
        st.info(f"Rescheduled {moved} missed task(s) to today.")
        st.rerun()

    for task in tasks:
        checked = st.checkbox(
            f"**{task['task_date']}** — {task['topic_name']}",
            value=bool(task["done"]),
            key=f"task_done_{task['id']}",
        )
        if checked != bool(task["done"]):
            set_task_done(conn, int(task["id"]), checked)

    if attempts:
        st.subheader("Mastery Progress")
        mastery_map = compute_topic_mastery(attempts, topics)
        chart_df = pd.DataFrame(
            [
                {
                    "Topic": str(t["name"]),
                    "Mastery (%)": round(mastery_map.get(int(t["id"]), 0.0) * 100, 1),
                }
                for t in topics
            ]
        ).set_index("Topic")
        st.bar_chart(chart_df)

    with st.expander("Reset Subject Progress"):
        st.caption("Deletes quiz attempts, revision tasks, and exam date for this subject only.")
        confirmed = st.checkbox(
            "I understand this permanently deletes progress for this subject.",
            key=f"confirm_reset_{subject_id}",
        )
        if st.button(
            "Confirm Reset Progress",
            key=f"reset_prog_{subject_id}",
            disabled=not confirmed,
        ):
            reset_subject_progress(conn, subject_id)
            st.session_state.pop("active_quiz", None)
            st.session_state.pop("active_quiz_results", None)
            st.success("Subject progress reset.")
            st.rerun()

    conn.close()
    render_sunset_stripe()


if __name__ == "__main__":
    main()
