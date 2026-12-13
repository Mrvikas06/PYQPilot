<div align="center">

<img src="web/favicon.svg" alt="PYQPilot logo" width="64" height="64" />

# PYQPilot

**Local-first AI exam study companion for every student — every school, board, class, semester, and subject.**

Read previous year question papers, rank likely topics with evidence, generate mock exams, learn from your own notes with page citations, and quiz weak areas — **100% offline after setup**.

![CI](https://github.com/Mrvikas06/PYQPilot/actions/workflows/ci.yml/badge.svg)
![Release](https://img.shields.io/badge/release-v1.0.0-FA500F?style=flat-square)
![Python](https://img.shields.io/badge/python-3.11%2B-1A1816?style=flat-square)
![Offline](https://img.shields.io/badge/LLM-Ollama%20Local-F77F00?style=flat-square)
![Search](https://img.shields.io/badge/search-SQLite%20FTS5-FFD93D?style=flat-square&labelColor=1A1816)

</div>

---

## Screenshots

### Home Hero & Six-Step Study Loop
![PYQPilot Home Hero](docs/screenshots/home-hero.jpg)

### Universal Subject Setup & Workspace Overview
![PYQPilot Workspace Overview](docs/screenshots/workspace-overview.png)

---

## Why PYQPilot?

- **Built for everyone:** Works for school boards (CBSE, ICSE, State), colleges, and universities across any class, semester, or subject — add your own school/college, class/sem, code, and subject name in seconds.
- **No cloud, no API keys, no subscriptions:** Uses **Ollama** running a small open-weight model locally on your machine.
- **Honest by design:** Topic predictions are evidence-backed probabilities, never guarantees. Every syllabus topic is shown (including unseen ones), and any tutor answer not grounded in your uploaded notes is clearly flagged.
- **Fast local web UI:** Clean editorial Starlette + Uvicorn + vanilla HTML/CSS/JS frontend with instant tab switching and zero build step.

---

## Features (Six-Step Study Loop)

| Step | Tab | What It Does |
|---|---|---|
| **1** | **Upload** | Validates and saves PDFs (up to 25 MB, SHA-256 deduplicated). Extracts digital text via `pypdf` and automatically runs **Tesseract OCR** for scanned pages. |
| **2** | **Review** | Edit split questions, marks, exam year, question type, and syllabus topic matches before scoring. |
| **3** | **Predict** | Parses syllabi (`.txt`, `.md`, `.pdf`), auto-matches questions, flags unmatched/skipped topics, warns on thin data, and runs a **holdout backtest** against a plain frequency baseline. |
| **4** | **Mock Paper** | Editable exam pattern (sections, marks, attempt vs. pool count, OR choices), unit-balanced topic picking without repeats, JSON validation with retries/fallback, single-question regeneration, and `.md` export. |
| **5** | **Learn** | Indexes your `.pdf`/`.txt`/`.md` notes in **SQLite FTS5** with page numbers. Answers include simple examples, exact `file — p. N` citations, related past-paper questions, answer depth (`Quick` / `Standard` / `Deep`), and outside-knowledge labels. |
| **6** | **Quiz & Plan** | Generates mixed MCQ + written quizzes, auto-grades with manual override, computes per-topic mastery, flags weak topics, lets you retry missed questions, and builds a daily revision plan toward your exam date. |

---

## Tech Stack

- **Web App:** Starlette + Uvicorn + clean HTML/CSS/JS (`server.py`, `web/`)
- **Storage & Search:** SQLite (WAL mode, FK indexes) + **FTS5** full-text search
- **PDF & OCR:** `pypdf`, `pypdfium2`, `pytesseract` (Tesseract OCR)
- **Local LLM:** **Ollama** (e.g. `qwen2.5:7b` for 6 GB VRAM / 32 GB RAM) — all calls centralized in `pyqpilot/llm.py` with file caching and timeout handling
- **Quality:** Type hints, `ruff`, `pytest` (45 tests with mocked model), GitHub Actions CI

---

## Quick Start (Fresh Clone)

### 1. Clone & install dependencies

```powershell
git clone https://github.com/Mrvikas06/PYQPilot.git
cd PYQPilot
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Install local offline tools

- **Ollama:** Download from [ollama.com](https://ollama.com) and pull a model (swap anytime in `.env`):
  ```powershell
  ollama pull qwen2.5:7b
  ```
- **Tesseract OCR** *(only needed for scanned PDFs)*: install Tesseract and ensure `tesseract` is on your `PATH`.

### 3. Configure `.env`

```powershell
Copy-Item .env.example .env
```

### 4. Start the local web app

```powershell
.\.venv\Scripts\uvicorn.exe server:app --host 127.0.0.1 --port 8000
```

Open **`http://127.0.0.1:8000`** in your browser. Click **Add Subject** to set up your own school/college, class/semester, and subject — or click **Load Demo Subject** to explore immediately.

*(A legacy Streamlit interface is also kept in `app.py` and `pages/` if you prefer running `streamlit run app.py`.)*

---

## Scoring & Backtest Method

Each syllabus topic is ranked using five normalized signals (`0–1`):

| Signal | Weight | Meaning |
|---|---:|---|
| **Frequency** | `0.30` | How often the topic appeared in past papers |
| **Recency** | `0.25` | Exponential decay (`0.7^age`) favoring recent years (`0.5` neutral for missing years) |
| **Marks** | `0.20` | Total marks carried across past papers |
| **Gap** | `0.15` | Bounded overdue boost (`min(1.0, gap / 3.0)`) for recurring skipped topics |
| **Syllabus Weight** | `0.10` | Unit/topic weight from the syllabus |

The **Backtest** holds out the latest exam year, ranks topics using only earlier years, and compares Top-K hit rate against a plain frequency-count baseline.

---

## Project Structure

```text
PYQPilot/
├── server.py              # Local Starlette/Uvicorn REST API + static server
├── web/                   # Editorial sunset SPA (index.html, styles.css, app.js, favicon.svg)
├── pyqpilot/
│   ├── config.py          # .env configuration loader
│   ├── db.py              # SQLite schema, FTS5 index, triggers & queries
│   ├── llm.py             # Cached Ollama client with fast TCP health probe & timeouts
│   ├── ingest.py          # PDF validation, pypdf extraction, OCR, splitting & tagging
│   ├── predict.py         # Syllabus parser, matching, duplicates, scoring & backtest
│   ├── mock.py            # Exam patterns, unit balancing, generation, validation & export
│   ├── learn.py           # Note chunking, FTS5 search, cited tutor & related questions
│   ├── quiz.py            # Quiz generation, grading, mastery, streak & revision planner
│   ├── backup.py          # Consistent SQLite backup & integrity-checked restore
│   ├── logging_config.py  # Local logging with private-content redaction
│   ├── sample.py          # Optional demo subject loader
│   └── ui.py              # Shared theme/error helpers
├── tests/                 # 45 pytest unit & end-to-end tests (mocked LLM/OCR)
├── docs/screenshots/      # Real app screenshots
└── .github/workflows/     # GitHub Actions CI (ruff + pytest)
```

---

## Backup, Restore & Privacy

All uploaded PDFs, notes, SQLite databases, logs, and LLM caches stay locally inside gitignored `data/` and `.env`.

- **Backup:** Click **Backup Database** on the Home tab, or run:
  ```powershell
  .\.venv\Scripts\python.exe -c "from pathlib import Path; from pyqpilot.backup import create_backup; create_backup(Path('data/pyqpilot.db'), Path('data/backup.db'))"
  ```
- **Restore (with integrity check):**
  ```powershell
  .\.venv\Scripts\python.exe -c "from pathlib import Path; from pyqpilot.backup import restore_backup; restore_backup(Path('data/backup.db'), Path('data/pyqpilot.db'))"
  ```

---

## Tests & Lint

```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\pytest.exe
```

---

## Honesty Principles

- Predictions are **probabilities backed by past-paper evidence**, never guarantees.
- **All syllabus topics** remain visible — including topics with zero past appearances.
- Tutor answers **cite exact note files and page numbers**, and flag any content not found in your uploaded notes.
