from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.config import settings


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    target = db_path or settings.db_path
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def db_session(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    with db_session(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS articles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'General',
                folder TEXT NOT NULL DEFAULT 'General',
                content_text TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                lastmod TEXT NOT NULL DEFAULT '',
                source_type TEXT NOT NULL DEFAULT 'help_center',
                status TEXT NOT NULL DEFAULT 'active',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS article_images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
                image_url TEXT NOT NULL,
                alt_text TEXT NOT NULL DEFAULT '',
                vision_description TEXT NOT NULL DEFAULT '',
                processed_at TEXT NOT NULL,
                UNIQUE(article_id, image_url)
            );

            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
                chunk_index INTEGER NOT NULL,
                heading TEXT NOT NULL DEFAULT '',
                text TEXT NOT NULL,
                token_freq_json TEXT NOT NULL DEFAULT '{}'
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                title,
                category,
                folder,
                heading,
                text,
                tokenize='porter unicode61'
            );

            CREATE TABLE IF NOT EXISTS crawl_state (
                url TEXT PRIMARY KEY,
                lastmod TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                attempts INTEGER NOT NULL DEFAULT 0,
                last_error TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sync_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                added_count INTEGER NOT NULL DEFAULT 0,
                updated_count INTEGER NOT NULL DEFAULT 0,
                removed_count INTEGER NOT NULL DEFAULT 0,
                details_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS expert_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                context TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'open',
                expert_answer TEXT NOT NULL DEFAULT '',
                expert_name TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                answered_at TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS qa_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                confidence REAL NOT NULL,
                grounded INTEGER NOT NULL,
                citations_json TEXT NOT NULL DEFAULT '[]',
                model_used TEXT NOT NULL,
                cost_usd REAL NOT NULL DEFAULT 0.0,
                latency_ms INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS soul_config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )

        # Seed default Brain & Soul configuration if empty
        defaults = {
            "company_name": "Brilliant Directories Consultancy",
            "persona": (
                "You are an expert AI Tech Consultant. Answer clearly, concisely, and "
                "honestly using only verified knowledge base articles, screenshot "
                "descriptions, custom documents, and expert-verified answers. Always cite "
                "your sources. If you are not sure, admit it and escalate to a human expert."
            ),
            "escalation_threshold": "0.42",
        }
        now = utc_now()
        for k, v in defaults.items():
            conn.execute(
                "INSERT OR IGNORE INTO soul_config (key, value, updated_at) VALUES (?, ?, ?)",
                (k, v, now),
            )


def get_soul_config(conn: sqlite3.Connection) -> dict[str, str]:
    rows = conn.execute("SELECT key, value FROM soul_config").fetchall()
    return {row["key"]: row["value"] for row in rows}


def upsert_soul_config(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        """
        INSERT INTO soul_config (key, value, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
        """,
        (key, value, utc_now()),
    )


def log_qa(
    conn: sqlite3.Connection,
    question: str,
    answer: str,
    confidence: float,
    grounded: bool,
    citations: list[dict[str, Any]],
    model_used: str,
    cost_usd: float,
    latency_ms: int,
) -> None:
    conn.execute(
        """
        INSERT INTO qa_logs (
            question, answer, confidence, grounded, citations_json,
            model_used, cost_usd, latency_ms, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            question,
            answer,
            confidence,
            1 if grounded else 0,
            json.dumps(citations),
            model_used,
            cost_usd,
            latency_ms,
            utc_now(),
        ),
    )
