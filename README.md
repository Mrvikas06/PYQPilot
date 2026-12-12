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

## Setup Guide (Fresh Clone)

1. **Clone & create virtual environment**
   ```powershell
   git clone https://github.com/Mrvikas06/PYQPilot.git
   cd PYQPilot
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
2. **Install local tools (offline after setup)**
   - [Ollama](https://ollama.com): pull the model (`qwen2.5:7b` recommended for 6 GB VRAM):
     ```powershell
     ollama pull qwen2.5:7b
     ```
   - **Tesseract OCR** (only needed for scanned PDFs): install and add `tesseract` to `PATH`.
3. **Configure `.env`**
   ```powershell
   Copy-Item .env.example .env
   ```
4. **Launch PYQPilot**
   ```powershell
   .\.venv\Scripts\streamlit.exe run app.py
   ```
5. **(Optional) Load demo CN data**
   ```powershell
   .\.venv\Scripts\python.exe -c "from pyqpilot.db import get_connection, init_db; from pyqpilot.sample import seed_sample_cn_data; c = get_connection(); init_db(c); seed_sample_cn_data(c); c.close()"
   ```

## Tests & Lint

```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\pytest.exe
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

## Usage Guide & Backups

- **Recommended study loop:** Upload 3–5 PYQs → Review & fix topic matches → Check Predict + Backtest → Generate a 75-mark Mock Paper → Learn weak concepts from your notes → Quiz daily toward your exam date.
- **Database backup:**
  ```powershell
  .\.venv\Scripts\python.exe -c "from pathlib import Path; from pyqpilot.backup import create_backup; create_backup(Path('data/pyqpilot.db'), Path('data/backup.db'))"
  ```
- **Database restore:**
  ```powershell
  .\.venv\Scripts\python.exe -c "from pathlib import Path; from pyqpilot.backup import restore_backup; restore_backup(Path('data/backup.db'), Path('data/pyqpilot.db'))"
  ```
- **Privacy:** All PDFs, notes, SQLite databases, logs, and Ollama caches stay inside gitignored `data/` and `.env`.





