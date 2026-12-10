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
