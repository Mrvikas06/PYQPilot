"""Sample Gurugram University 5th-sem CN data loader for quick demos."""

import sqlite3

from pyqpilot.db import (
    ensure_subject,
    insert_paper,
    insert_questions,
    save_syllabus_units,
)
from pyqpilot.learn import ingest_note
from pyqpilot.predict import match_subject_questions

SAMPLE_SYLLABUS = [
    {
        "unit_number": 1,
        "title": "Physical Layer & Architecture",
        "weight": 1.0,
        "topics": ["OSI Reference Model", "TCP/IP Suite", "Transmission Media"],
    },
    {
        "unit_number": 2,
        "title": "Data Link Layer",
        "weight": 1.0,
        "topics": ["Error Detection CRC", "Sliding Window Protocol", "CSMA/CD"],
    },
    {
        "unit_number": 3,
        "title": "Network Layer",
        "weight": 1.0,
        "topics": ["IPv4 Subnetting", "OSPF Routing", "Distance Vector Routing"],
    },
    {
        "unit_number": 4,
        "title": "Transport & Application Layer",
        "weight": 1.0,
        "topics": ["TCP Congestion Control", "UDP Protocol", "DNS and HTTP"],
    },
]


def seed_sample_cn_data(conn: sqlite3.Connection) -> int:
    """Insert demo CN syllabus, 3 past papers, questions, and a sample note."""
    sid = ensure_subject(conn, "CN", "Computer Networks", "Gurugram University", 5)
    save_syllabus_units(conn, sid, SAMPLE_SYLLABUS)

    papers = [
        (
            2022,
            "sample_cn_2022.pdf",
            "hash_cn_2022",
            [
                ("1", "Explain OSI Reference Model layers.", 15, "long"),
                ("2", "Describe Sliding Window Protocol.", 15, "long"),
                ("3", "Write short note on UDP Protocol.", 3, "short"),
            ],
        ),
        (
            2023,
            "sample_cn_2023.pdf",
            "hash_cn_2023",
            [
                ("1", "Explain TCP Congestion Control slow start.", 15, "long"),
                ("2", "Solve IPv4 Subnetting problem.", 15, "numerical"),
                ("3", "Define Error Detection CRC.", 3, "short"),
            ],
        ),
        (
            2024,
            "sample_cn_2024.pdf",
            "hash_cn_2024",
            [
                ("1", "Explain TCP Congestion Control AIMD.", 15, "long"),
                ("2", "Explain OSPF Routing with Dijkstra.", 15, "long"),
                ("3", "Compare DNS and HTTP.", 3, "short"),
            ],
        ),
    ]

    for year, fname, fhash, qs in papers:
        pid, created = insert_paper(conn, sid, fname, f"sample/{fname}", fhash, year=year)
        if created:
            insert_questions(
                conn,
                pid,
                [
                    {
                        "question_number": num,
                        "question_text": text,
                        "marks": marks,
                        "year": year,
                        "question_type": qtype,
                    }
                    for num, text, marks, qtype in qs
                ],
                reviewed=True,
            )

    match_subject_questions(conn, sid)
    ingest_note(
        conn,
        sid,
        "cn_quick_notes.md",
        (
            b"TCP Congestion Control uses Slow Start and Congestion Avoidance (AIMD).\n"
            b"OSI Reference Model has 7 layers from Physical to Application.\n"
            b"OSPF Routing uses Dijkstra shortest path first algorithm."
        ),
    )
    return sid
