# PYQPilot

Local-first B.Tech CSE study agent for **Gurugram University (5th Sem: DAA, CN, FLA, SE, CC)**.
Reads previous year question papers and syllabi, ranks likely exam topics with evidence, builds mock papers, teaches from your notes, and quizzes weak areas — running 100% offline after setup.

## Stack

- **UI:** Streamlit
- **Storage & Search:** SQLite + FTS5
- **PDF & OCR:** `pypdf`, Tesseract OCR (`pytesseract` + `pdf2image` / `pypdfium2`)
- **Local LLM:** Ollama (`qwen2.5:7b` recommended for 6 GB VRAM)

## Honest Predictions

Predictions are probabilities backed by past-paper evidence, never guarantees. All syllabus topics are shown, and any tutor answer not grounded in your notes is clearly labeled.

## Quick Start (coming as Phase 1 progresses)

1. Install Python 3.11+ and Tesseract OCR.
2. Install [Ollama](https://ollama.com) and pull the model:
   ```powershell
   ollama pull qwen2.5:7b
   ```
3. Copy `.env.example` to `.env`, install `requirements.txt`, and run:
   ```powershell
   streamlit run app.py
   ```

## Scoring & Backtest Method

Topics are ranked using five normalized signals (0–1):

- **Frequency (`0.30`):** How often the topic appeared in past papers.
- **Recency (`0.25`):** Exponential decay (`0.7^age`) favoring recent years (missing years get neutral `0.5` weight).
- **Marks (`0.20`):** Total marks carried by the topic across past papers.
- **Gap (`0.15`):** Bounded overdue boost (`min(1.0, gap / 3.0)`) for recurring topics skipped in recent years.
- **Syllabus Weight (`0.10`):** Unit/topic weight from the syllabus.

The **Backtest** holds out the latest exam year, ranks topics using only earlier years, and compares Top-K hit rate against a plain frequency-count baseline.

## Mock Paper Flow

1. Configure or customize the exam pattern (sections, marks, attempt vs. pool count, internal OR choices) on **Mock Paper Builder**.
2. Topics are picked from the ranked predictions using round-robin unit balance without repeating topics.
3. Local Ollama generates each question in JSON format with validation, retries, per-slot timeout fallback, and paper-level caching.
4. Preview the paper, inspect topic selection reasons, regenerate any single question, manage saved mocks, or export to `.md`.

## Tutor Flow

1. Upload `.pdf`, `.txt`, or `.md` study notes on **Study Tutor** (`pages/5_Learn.py`); notes are chunked with page numbers and indexed in SQLite **FTS5**.
2. Ask any question or click a top-ranked topic pill, choose answer depth (`Quick`, `Standard`, `Deep`), and get an explanation plus a simple example.
3. Answers cite exact `file_name — p. N` sources, link related past-paper questions, and clearly label any answer not found in your uploaded notes.

## Quiz & Revision Flow

1. On **Quiz & Revision Planner** (`pages/6_Quiz.py`), pick a topic and generate a mixed MCQ + written quiz using local Ollama.
2. MCQs auto-grade immediately; written answers are graded by Ollama with a one-click manual override and feedback on wrong answers.
3. Quiz attempts compute per-topic mastery and flag weak topics; wrong answers raise a topic's priority when you build or update the daily revision plan toward your exam date.
4. Track your study streak, mastery bar chart, retry missed questions, reschedule overdue tasks, or reset subject progress anytime.




