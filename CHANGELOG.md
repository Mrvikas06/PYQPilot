# Changelog

## v1.0.0

First complete local-first release of **PYQPilot** for Gurugram University B.Tech CSE (5th Sem):

- **Phase 1 — Setup & Ingest:** SQLite schema, PDF validation & upload, `pypdf` text extraction, Tesseract OCR fallback, local Ollama client (cached, timeout handling), question splitting/tagging/validation, and review screen.
- **Phase 2 — Scoring & Backtest:** Syllabus parser, topic matching, duplicate finder, 5-signal scoring (frequency, recency, marks, gap, syllabus weight), evidence view, skipped-topic display, thin-data warning, and holdout backtest vs. frequency baseline.
- **Phase 3 — Mock Paper:** Editable exam pattern, unit-balanced topic selection without repeats, section/OR-choice generation with validation/retry/fallback/caching, single-question replacement, saved mocks history, and Markdown export.
- **Phase 4 — Tutor:** Notes upload, chunking with page numbers, SQLite FTS5 search, cited explanations + simple examples, depth selector, persistent chat history, outside-knowledge warnings, and related past-paper questions.
- **Phase 5 — Quiz & Revision:** Mixed MCQ + written quizzes, auto-grading with manual override, wrong-answer feedback, mastery scores, weak topics, retry missed questions, exam-date daily revision plan, task rescheduling, streak counter, progress chart, and subject reset.
- **Phase 6 — Polish:** Home dashboard, dark theme, mobile spacing, loading/empty/error states, subject switcher, confirmed deletion, upload limit, filename sanitization, logging redaction, SQLite backup/restore, query indexes, sample CN data, end-to-end test, pinned requirements, and setup/usage guides.
