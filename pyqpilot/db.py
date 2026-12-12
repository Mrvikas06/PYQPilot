"""SQLite database connection and schema management for PYQPilot."""

import json
import sqlite3
from pathlib import Path

from pyqpilot.config import load_settings


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys and row access enabled."""
    target = db_path if db_path is not None else load_settings().db_path
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    # SQLite disables foreign key enforcement per connection by default.
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Create database tables if they do not exist."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL,
            name TEXT NOT NULL,
            university TEXT NOT NULL,
            semester INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (university, semester, code)
        );

        CREATE TABLE IF NOT EXISTS units (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            unit_number INTEGER NOT NULL,
            title TEXT NOT NULL,
            weight REAL NOT NULL DEFAULT 1.0,
            UNIQUE (subject_id, unit_number)
        );

        CREATE TABLE IF NOT EXISTS topics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            unit_id INTEGER NOT NULL REFERENCES units(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            syllabus_weight REAL NOT NULL DEFAULT 1.0,
            UNIQUE (unit_id, name)
        );

        CREATE TABLE IF NOT EXISTS papers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            year INTEGER,
            exam_session TEXT NOT NULL DEFAULT '',
            file_name TEXT NOT NULL,
            file_path TEXT NOT NULL,
            file_hash TEXT NOT NULL,
            raw_text TEXT NOT NULL DEFAULT '',
            ocr_used INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'uploaded',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (subject_id, file_hash)
        );

        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            paper_id INTEGER NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
            topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
            question_number TEXT NOT NULL DEFAULT '',
            question_text TEXT NOT NULL,
            marks REAL NOT NULL DEFAULT 0,
            year INTEGER,
            question_type TEXT NOT NULL DEFAULT 'unknown',
            is_reviewed INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS patterns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER NOT NULL UNIQUE REFERENCES subjects(id) ON DELETE CASCADE,
            pattern_json TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS mocks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            pattern_name TEXT NOT NULL,
            total_marks REAL NOT NULL,
            paper_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            file_name TEXT NOT NULL,
            file_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (subject_id, file_hash)
        );

        CREATE TABLE IF NOT EXISTS chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            page_number INTEGER NOT NULL DEFAULT 1,
            chunk_index INTEGER NOT NULL,
            content TEXT NOT NULL
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
            content,
            content='chunks',
            content_rowid='id'
        );

        CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
            INSERT INTO chunks_fts(rowid, content) VALUES (new.id, new.content);
        END;

        CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
            INSERT INTO chunks_fts(chunks_fts, rowid, content)
            VALUES ('delete', old.id, old.content);
        END;

        CREATE TRIGGER IF NOT EXISTS chunks_au AFTER UPDATE ON chunks BEGIN
            INSERT INTO chunks_fts(chunks_fts, rowid, content)
            VALUES ('delete', old.id, old.content);
            INSERT INTO chunks_fts(rowid, content) VALUES (new.id, new.content);
        END;

        CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            notice TEXT NOT NULL DEFAULT '',
            citations_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
            question_text TEXT NOT NULL,
            question_type TEXT NOT NULL,
            options_json TEXT NOT NULL DEFAULT '[]',
            correct_answer TEXT NOT NULL DEFAULT '',
            user_answer TEXT NOT NULL DEFAULT '',
            is_correct INTEGER NOT NULL DEFAULT 0,
            score REAL NOT NULL DEFAULT 0.0,
            explanation TEXT NOT NULL DEFAULT '',
            attempted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS exam_settings (
            subject_id INTEGER PRIMARY KEY REFERENCES subjects(id) ON DELETE CASCADE,
            exam_date TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS revision_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            topic_id INTEGER REFERENCES topics(id) ON DELETE SET NULL,
            topic_name TEXT NOT NULL,
            task_date TEXT NOT NULL,
            done INTEGER NOT NULL DEFAULT 0
        );

        CREATE INDEX IF NOT EXISTS idx_papers_subject ON papers(subject_id);
        CREATE INDEX IF NOT EXISTS idx_questions_paper ON questions(paper_id);
        CREATE INDEX IF NOT EXISTS idx_questions_topic ON questions(topic_id);
        CREATE INDEX IF NOT EXISTS idx_chunks_subject ON chunks(subject_id);
        CREATE INDEX IF NOT EXISTS idx_attempts_subject_topic ON attempts(subject_id, topic_id);
        CREATE INDEX IF NOT EXISTS idx_tasks_subject_date ON revision_tasks(subject_id, task_date);
        """
    )
    conn.commit()


def ensure_subject(
    conn: sqlite3.Connection,
    code: str,
    name: str,
    university: str,
    semester: int,
) -> int:
    """Insert a subject if missing and return its id."""
    clean_code = code.strip().upper()
    conn.execute(
        """
        INSERT OR IGNORE INTO subjects (code, name, university, semester)
        VALUES (?, ?, ?, ?)
        """,
        (clean_code, name.strip(), university.strip(), semester),
    )
    conn.commit()
    row = conn.execute(
        """
        SELECT id FROM subjects
        WHERE university = ? AND semester = ? AND code = ?
        """,
        (university.strip(), semester, clean_code),
    ).fetchone()
    assert row is not None
    return int(row["id"])


def list_subjects(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Return all subjects ordered by code."""
    return conn.execute(
        "SELECT id, code, name, university, semester FROM subjects ORDER BY code"
    ).fetchall()


def insert_paper(
    conn: sqlite3.Connection,
    subject_id: int,
    file_name: str,
    file_path: str,
    file_hash: str,
    year: int | None = None,
    exam_session: str = "",
) -> tuple[int, bool]:
    """Insert a paper if its hash is new for the subject; return (paper_id, created)."""
    existing = conn.execute(
        "SELECT id FROM papers WHERE subject_id = ? AND file_hash = ?",
        (subject_id, file_hash),
    ).fetchone()
    if existing is not None:
        return int(existing["id"]), False

    cur = conn.execute(
        """
        INSERT INTO papers (subject_id, year, exam_session, file_name, file_path, file_hash)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (subject_id, year, exam_session.strip(), file_name, file_path, file_hash),
    )
    conn.commit()
    assert cur.lastrowid is not None
    return int(cur.lastrowid), True


def list_papers(conn: sqlite3.Connection, subject_id: int | None = None) -> list[sqlite3.Row]:
    """Return uploaded papers, optionally filtered by subject_id."""
    if subject_id is not None:
        return conn.execute(
            """
            SELECT id, subject_id, year, exam_session, file_name, status, ocr_used, created_at
            FROM papers
            WHERE subject_id = ?
            ORDER BY COALESCE(year, 0) DESC, id DESC
            """,
            (subject_id,),
        ).fetchall()
    return conn.execute(
        """
        SELECT id, subject_id, year, exam_session, file_name, status, ocr_used, created_at
        FROM papers
        ORDER BY COALESCE(year, 0) DESC, id DESC
        """
    ).fetchall()


def update_paper_text(
    conn: sqlite3.Connection,
    paper_id: int,
    raw_text: str,
    ocr_used: bool,
    status: str = "extracted",
) -> None:
    """Persist extracted paper text and processing status."""
    conn.execute(
        """
        UPDATE papers
        SET raw_text = ?, ocr_used = ?, status = ?
        WHERE id = ?
        """,
        (raw_text, int(ocr_used), status, paper_id),
    )
    conn.commit()


def insert_questions(
    conn: sqlite3.Connection,
    paper_id: int,
    questions: list[dict[str, object]],
    reviewed: bool = False,
) -> int:
    """Insert extracted questions for a paper and return count inserted."""
    rows = [
        (
            paper_id,
            str(q.get("question_number", "")),
            str(q.get("question_text", "")),
            float(q.get("marks", 0) or 0),
            q.get("year"),
            str(q.get("question_type", "unknown")),
            int(reviewed),
        )
        for q in questions
    ]
    conn.executemany(
        """
        INSERT INTO questions (
            paper_id, question_number, question_text, marks, year, question_type, is_reviewed
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()
    return len(rows)


def list_questions_for_paper(conn: sqlite3.Connection, paper_id: int) -> list[sqlite3.Row]:
    """Return all questions belonging to a paper."""
    return conn.execute(
        """
        SELECT id, question_number, question_text, marks, year, question_type, is_reviewed
        FROM questions
        WHERE paper_id = ?
        ORDER BY id
        """,
        (paper_id,),
    ).fetchall()


def replace_reviewed_questions(
    conn: sqlite3.Connection,
    paper_id: int,
    questions: list[dict[str, object]],
) -> int:
    """Replace a paper's questions with reviewed rows and mark paper reviewed."""
    conn.execute("DELETE FROM questions WHERE paper_id = ?", (paper_id,))
    count = insert_questions(conn, paper_id, questions, reviewed=True)
    conn.execute("UPDATE papers SET status = 'reviewed' WHERE id = ?", (paper_id,))
    conn.commit()
    return count


def save_syllabus_units(
    conn: sqlite3.Connection,
    subject_id: int,
    units: list[dict[str, object]],
) -> int:
    """Save parsed syllabus units and topics for a subject; return topic count."""
    topic_count = 0
    for unit in units:
        unit_number = int(unit["unit_number"])
        title = str(unit["title"]).strip()
        weight = float(unit.get("weight", 1.0) or 1.0)
        conn.execute(
            """
            INSERT INTO units (subject_id, unit_number, title, weight)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(subject_id, unit_number)
            DO UPDATE SET title = excluded.title, weight = excluded.weight
            """,
            (subject_id, unit_number, title, weight),
        )
        unit_row = conn.execute(
            "SELECT id FROM units WHERE subject_id = ? AND unit_number = ?",
            (subject_id, unit_number),
        ).fetchone()
        assert unit_row is not None
        unit_id = int(unit_row["id"])

        for topic_name in unit.get("topics", []):  # type: ignore[union-attr]
            clean_topic = str(topic_name).strip()
            if not clean_topic:
                continue
            conn.execute(
                """
                INSERT OR IGNORE INTO topics (unit_id, name, syllabus_weight)
                VALUES (?, ?, ?)
                """,
                (unit_id, clean_topic, weight),
            )
            topic_count += 1
    conn.commit()
    return topic_count


def list_topics_for_subject(conn: sqlite3.Connection, subject_id: int) -> list[sqlite3.Row]:
    """Return all syllabus topics with unit metadata for a subject."""
    return conn.execute(
        """
        SELECT
            t.id,
            t.name,
            t.syllabus_weight,
            u.id AS unit_id,
            u.unit_number,
            u.title AS unit_title
        FROM topics t
        JOIN units u ON u.id = t.unit_id
        WHERE u.subject_id = ?
        ORDER BY u.unit_number, t.id
        """,
        (subject_id,),
    ).fetchall()


def list_subject_questions(conn: sqlite3.Connection, subject_id: int) -> list[sqlite3.Row]:
    """Return all questions for a subject with paper year and topic name."""
    return conn.execute(
        """
        SELECT
            q.id,
            q.paper_id,
            q.topic_id,
            q.question_number,
            q.question_text,
            q.marks,
            COALESCE(q.year, p.year) AS year,
            q.question_type,
            q.is_reviewed,
            p.file_name,
            t.name AS topic_name,
            u.unit_number,
            u.title AS unit_title
        FROM questions q
        JOIN papers p ON p.id = q.paper_id
        LEFT JOIN topics t ON t.id = q.topic_id
        LEFT JOIN units u ON u.id = t.unit_id
        WHERE p.subject_id = ?
        ORDER BY COALESCE(q.year, p.year, 0) DESC, q.id
        """,
        (subject_id,),
    ).fetchall()


def update_question_topic(
    conn: sqlite3.Connection,
    question_id: int,
    topic_id: int | None,
) -> None:
    """Assign or clear a topic_id on a question."""
    conn.execute("UPDATE questions SET topic_id = ? WHERE id = ?", (topic_id, question_id))
    conn.commit()


def save_pattern(
    conn: sqlite3.Connection, subject_id: int, pattern_data: dict[str, object]
) -> None:
    """Save or update the exam pattern JSON for a subject."""
    payload = json.dumps(pattern_data)
    conn.execute(
        """
        INSERT INTO patterns (subject_id, pattern_json)
        VALUES (?, ?)
        ON CONFLICT(subject_id)
        DO UPDATE SET pattern_json = excluded.pattern_json, updated_at = CURRENT_TIMESTAMP
        """,
        (subject_id, payload),
    )
    conn.commit()


def get_pattern(conn: sqlite3.Connection, subject_id: int) -> dict[str, object] | None:
    """Load the saved exam pattern JSON for a subject, or None."""
    row = conn.execute(
        "SELECT pattern_json FROM patterns WHERE subject_id = ?",
        (subject_id,),
    ).fetchone()
    if row is None:
        return None
    return dict(json.loads(str(row["pattern_json"])))


def save_mock_paper(
    conn: sqlite3.Connection,
    subject_id: int,
    title: str,
    paper_data: dict[str, object],
) -> int:
    """Persist a generated mock paper JSON and return its id."""
    cur = conn.execute(
        """
        INSERT INTO mocks (subject_id, title, pattern_name, total_marks, paper_json)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            subject_id,
            title.strip() or "Mock Paper",
            str(paper_data.get("pattern_name", "")),
            float(paper_data.get("total_marks", 0) or 0),
            json.dumps(paper_data, ensure_ascii=False),
        ),
    )
    conn.commit()
    assert cur.lastrowid is not None
    return int(cur.lastrowid)


def list_mocks(conn: sqlite3.Connection, subject_id: int) -> list[sqlite3.Row]:
    """Return saved mock papers for a subject newest-first."""
    return conn.execute(
        """
        SELECT id, title, pattern_name, total_marks, created_at
        FROM mocks
        WHERE subject_id = ?
        ORDER BY id DESC
        """,
        (subject_id,),
    ).fetchall()


def get_mock(conn: sqlite3.Connection, mock_id: int) -> dict[str, object] | None:
    """Load a saved mock paper payload by id."""
    row = conn.execute("SELECT paper_json FROM mocks WHERE id = ?", (mock_id,)).fetchone()
    if row is None:
        return None
    return dict(json.loads(str(row["paper_json"])))


def delete_mock(conn: sqlite3.Connection, mock_id: int) -> None:
    """Delete a saved mock paper by id."""
    conn.execute("DELETE FROM mocks WHERE id = ?", (mock_id,))
    conn.commit()


def save_note_with_chunks(
    conn: sqlite3.Connection,
    subject_id: int,
    file_name: str,
    file_hash: str,
    chunks: list[dict[str, object]],
) -> tuple[int, bool]:
    """Insert a note and its chunks (triggers keep FTS5 index synced)."""
    existing = conn.execute(
        "SELECT id FROM notes WHERE subject_id = ? AND file_hash = ?",
        (subject_id, file_hash),
    ).fetchone()
    if existing is not None:
        return int(existing["id"]), False

    cur = conn.execute(
        "INSERT INTO notes (subject_id, file_name, file_hash) VALUES (?, ?, ?)",
        (subject_id, file_name, file_hash),
    )
    assert cur.lastrowid is not None
    note_id = int(cur.lastrowid)

    rows = [
        (
            note_id,
            subject_id,
            int(c.get("page_number", 1) or 1),
            int(c.get("chunk_index", 0) or 0),
            str(c.get("content", "")),
        )
        for c in chunks
    ]
    conn.executemany(
        """
        INSERT INTO chunks (note_id, subject_id, page_number, chunk_index, content)
        VALUES (?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()
    return note_id, True


def list_notes(conn: sqlite3.Connection, subject_id: int) -> list[sqlite3.Row]:
    """Return uploaded notes for a subject."""
    return conn.execute(
        """
        SELECT n.id, n.file_name, n.created_at, COUNT(c.id) AS chunk_count
        FROM notes n
        LEFT JOIN chunks c ON c.note_id = n.id
        WHERE n.subject_id = ?
        GROUP BY n.id
        ORDER BY n.id DESC
        """,
        (subject_id,),
    ).fetchall()


def search_chunks_fts(
    conn: sqlite3.Connection,
    subject_id: int,
    fts_query: str,
    limit: int = 5,
) -> list[sqlite3.Row]:
    """Search indexed note chunks using SQLite FTS5 BM25 ranking."""
    return conn.execute(
        """
        SELECT
            c.id,
            c.note_id,
            c.page_number,
            c.content,
            n.file_name,
            bm25(chunks_fts) AS rank
        FROM chunks_fts
        JOIN chunks c ON c.id = chunks_fts.rowid
        JOIN notes n ON n.id = c.note_id
        WHERE chunks_fts MATCH ? AND c.subject_id = ?
        ORDER BY rank
        LIMIT ?
        """,
        (fts_query, subject_id, limit),
    ).fetchall()


def delete_note(conn: sqlite3.Connection, note_id: int) -> None:
    """Delete a note and cascade-remove its chunks and FTS5 entries."""
    conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    conn.commit()


def save_chat_message(
    conn: sqlite3.Connection,
    subject_id: int,
    role: str,
    content: str,
    notice: str = "",
    citations: list[str] | None = None,
) -> None:
    """Persist one tutor chat message in SQLite."""
    conn.execute(
        """
        INSERT INTO chat_messages (subject_id, role, content, notice, citations_json)
        VALUES (?, ?, ?, ?, ?)
        """,
        (subject_id, role, content, notice, json.dumps(citations or [])),
    )
    conn.commit()


def list_chat_messages(conn: sqlite3.Connection, subject_id: int) -> list[dict[str, object]]:
    """Load saved tutor chat messages for a subject in chronological order."""
    rows = conn.execute(
        """
        SELECT role, content, notice, citations_json
        FROM chat_messages
        WHERE subject_id = ?
        ORDER BY id
        """,
        (subject_id,),
    ).fetchall()
    return [
        {
            "role": row["role"],
            "content": row["content"],
            "notice": row["notice"],
            "citations": json.loads(str(row["citations_json"])),
        }
        for row in rows
    ]


def clear_chat_messages(conn: sqlite3.Connection, subject_id: int) -> None:
    """Delete saved tutor chat messages for a subject."""
    conn.execute("DELETE FROM chat_messages WHERE subject_id = ?", (subject_id,))
    conn.commit()


def override_attempt_grade(
    conn: sqlite3.Connection,
    attempt_id: int,
    is_correct: bool,
    score: float | None = None,
) -> None:
    """Manually override an auto-graded quiz attempt."""
    final_score = float(score) if score is not None else (1.0 if is_correct else 0.0)
    conn.execute(
        "UPDATE attempts SET is_correct = ?, score = ? WHERE id = ?",
        (int(is_correct), max(0.0, min(1.0, final_score)), attempt_id),
    )
    conn.commit()


def save_attempt(
    conn: sqlite3.Connection,
    subject_id: int,
    topic_id: int | None,
    question: dict[str, object],
    user_answer: str,
    is_correct: bool,
    score: float,
    explanation: str = "",
) -> int:
    """Save a graded quiz attempt and return its id."""
    cur = conn.execute(
        """
        INSERT INTO attempts (
            subject_id, topic_id, question_text, question_type, options_json,
            correct_answer, user_answer, is_correct, score, explanation
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            subject_id,
            topic_id,
            str(question.get("question_text", "")),
            str(question.get("question_type", "written")),
            json.dumps(question.get("options", [])),
            str(question.get("correct_answer", "")),
            user_answer,
            int(is_correct),
            float(score),
            explanation,
        ),
    )
    conn.commit()
    assert cur.lastrowid is not None
    return int(cur.lastrowid)


def list_attempts(conn: sqlite3.Connection, subject_id: int) -> list[sqlite3.Row]:
    """Return quiz attempts for a subject newest-first."""
    return conn.execute(
        """
        SELECT
            a.id,
            a.topic_id,
            t.name AS topic_name,
            a.question_text,
            a.question_type,
            a.options_json,
            a.correct_answer,
            a.user_answer,
            a.is_correct,
            a.score,
            a.explanation,
            a.attempted_at
        FROM attempts a
        LEFT JOIN topics t ON t.id = a.topic_id
        WHERE a.subject_id = ?
        ORDER BY a.id DESC
        """,
        (subject_id,),
    ).fetchall()


def save_exam_date(conn: sqlite3.Connection, subject_id: int, exam_date_iso: str) -> None:
    """Save or update the target exam date (YYYY-MM-DD) for a subject."""
    conn.execute(
        """
        INSERT INTO exam_settings (subject_id, exam_date)
        VALUES (?, ?)
        ON CONFLICT(subject_id) DO UPDATE SET exam_date = excluded.exam_date
        """,
        (subject_id, exam_date_iso),
    )
    conn.commit()


def get_exam_date(conn: sqlite3.Connection, subject_id: int) -> str | None:
    """Return the saved exam date (YYYY-MM-DD) for a subject, or None."""
    row = conn.execute(
        "SELECT exam_date FROM exam_settings WHERE subject_id = ?",
        (subject_id,),
    ).fetchone()
    return str(row["exam_date"]) if row is not None else None


def save_revision_tasks(
    conn: sqlite3.Connection,
    subject_id: int,
    tasks: list[dict[str, object]],
) -> None:
    """Replace pending revision tasks for a subject with a freshly built plan."""
    conn.execute("DELETE FROM revision_tasks WHERE subject_id = ?", (subject_id,))
    rows = [
        (
            subject_id,
            t.get("topic_id"),
            str(t.get("topic_name", "")),
            str(t.get("task_date", "")),
            int(bool(t.get("done", False))),
        )
        for t in tasks
    ]
    conn.executemany(
        """
        INSERT INTO revision_tasks (subject_id, topic_id, topic_name, task_date, done)
        VALUES (?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()


def list_revision_tasks(conn: sqlite3.Connection, subject_id: int) -> list[sqlite3.Row]:
    """Return revision tasks for a subject ordered by date."""
    return conn.execute(
        """
        SELECT id, topic_id, topic_name, task_date, done
        FROM revision_tasks
        WHERE subject_id = ?
        ORDER BY task_date, id
        """,
        (subject_id,),
    ).fetchall()


def set_task_done(conn: sqlite3.Connection, task_id: int, done: bool) -> None:
    """Toggle completion status on a revision task."""
    conn.execute("UPDATE revision_tasks SET done = ? WHERE id = ?", (int(done), task_id))
    conn.commit()


def reschedule_missed_tasks(conn: sqlite3.Connection, subject_id: int, today_iso: str) -> int:
    """Move overdue incomplete revision tasks to today_iso and return updated count."""
    cur = conn.execute(
        """
        UPDATE revision_tasks
        SET task_date = ?
        WHERE subject_id = ? AND done = 0 AND task_date < ?
        """,
        (today_iso, subject_id, today_iso),
    )
    conn.commit()
    return cur.rowcount


def reset_subject_progress(conn: sqlite3.Connection, subject_id: int) -> None:
    """Clear quiz attempts, revision tasks, and exam date for a subject."""
    conn.execute("DELETE FROM attempts WHERE subject_id = ?", (subject_id,))
    conn.execute("DELETE FROM revision_tasks WHERE subject_id = ?", (subject_id,))
    conn.execute("DELETE FROM exam_settings WHERE subject_id = ?", (subject_id,))
    conn.commit()
