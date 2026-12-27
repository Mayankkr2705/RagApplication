"""SQLite database layer for users, documents, conversations, and messages."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from .config import settings


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ensure_parent_dir() -> None:
    settings.sqlite_path.parent.mkdir(parents=True, exist_ok=True)


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    _ensure_parent_dir()
    conn = sqlite3.connect(str(settings.sqlite_path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create tables if they do not exist."""
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                name TEXT NOT NULL,
                source_type TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                source_url TEXT,
                status TEXT NOT NULL,
                chunk_count INTEGER NOT NULL DEFAULT 0,
                error_message TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_documents_user_id ON documents(user_id);

            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_conversations_user_id ON conversations(user_id);

            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                sources_json TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_messages_conversation_id ON messages(conversation_id);
            """
        )


# ---- Users ----

def create_user(name: str, email: str, password_hash: str) -> dict[str, Any]:
    user_id = str(uuid.uuid4())
    created_at = _now_iso()
    normalized_email = email.strip().lower()
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO users (id, name, email, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, name.strip(), normalized_email, password_hash, created_at),
        )
    return {
        "id": user_id,
        "name": name.strip(),
        "email": normalized_email,
        "created_at": created_at,
    }


def get_user_by_email(email: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, name, email, password_hash, created_at FROM users WHERE email = ?",
            (email.strip().lower(),),
        ).fetchone()
    return dict(row) if row else None


def get_user_by_id(user_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    return dict(row) if row else None


# ---- Documents ----

def create_document(
    user_id: str,
    name: str,
    source_type: str,
    mime_type: str,
    source_url: str | None = None,
    status: str = "processing",
) -> dict[str, Any]:
    doc_id = str(uuid.uuid4())
    created_at = _now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO documents (id, user_id, name, source_type, mime_type, source_url, status, chunk_count, error_message, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 0, NULL, ?)
            """,
            (doc_id, user_id, name, source_type, mime_type, source_url, status, created_at),
        )
    return {
        "id": doc_id,
        "user_id": user_id,
        "name": name,
        "source_type": source_type,
        "mime_type": mime_type,
        "source_url": source_url,
        "status": status,
        "chunk_count": 0,
        "error_message": None,
        "created_at": created_at,
    }


def update_document_status(
    doc_id: str,
    status: str,
    chunk_count: int | None = None,
    name: str | None = None,
    error_message: str | None = None,
) -> None:
    updates = ["status = ?", "error_message = ?"]
    params: list[Any] = [status, error_message]
    if chunk_count is not None:
        updates.append("chunk_count = ?")
        params.append(chunk_count)
    if name is not None:
        updates.append("name = ?")
        params.append(name)
    params.append(doc_id)
    with get_conn() as conn:
        conn.execute(
            f"UPDATE documents SET {', '.join(updates)} WHERE id = ?",
            tuple(params),
        )


def list_documents(user_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, user_id, name, source_type, mime_type, source_url, status, chunk_count, error_message, created_at
            FROM documents
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_document(doc_id: str, user_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT id, user_id, name, source_type, mime_type, source_url, status, chunk_count, error_message, created_at
            FROM documents
            WHERE id = ? AND user_id = ?
            """,
            (doc_id, user_id),
        ).fetchone()
    return dict(row) if row else None


def delete_document(doc_id: str, user_id: str) -> bool:
    with get_conn() as conn:
        cursor = conn.execute(
            "DELETE FROM documents WHERE id = ? AND user_id = ?",
            (doc_id, user_id),
        )
    return cursor.rowcount > 0


# ---- Conversations & Messages ----

def create_conversation(user_id: str, title: str = "New Chat") -> dict[str, Any]:
    conv_id = str(uuid.uuid4())
    now = _now_iso()
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO conversations (id, user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (conv_id, user_id, title, now, now),
        )
    return {
        "id": conv_id,
        "user_id": user_id,
        "title": title,
        "created_at": now,
        "updated_at": now,
    }


def list_conversations(user_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, user_id, title, created_at, updated_at
            FROM conversations
            WHERE user_id = ?
            ORDER BY updated_at DESC
            """,
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_conversation(conv_id: str, user_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT id, user_id, title, created_at, updated_at
            FROM conversations
            WHERE id = ? AND user_id = ?
            """,
            (conv_id, user_id),
        ).fetchone()
    return dict(row) if row else None


def update_conversation_title(conv_id: str, title: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
            (title, _now_iso(), conv_id),
        )


def touch_conversation(conv_id: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (_now_iso(), conv_id),
        )


def delete_conversation(conv_id: str, user_id: str) -> bool:
    with get_conn() as conn:
        cursor = conn.execute(
            "DELETE FROM conversations WHERE id = ? AND user_id = ?",
            (conv_id, user_id),
        )
    return cursor.rowcount > 0


def add_message(
    conversation_id: str,
    role: str,
    content: str,
    sources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    msg_id = str(uuid.uuid4())
    created_at = _now_iso()
    sources_json = json.dumps(sources) if sources is not None else None
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO messages (id, conversation_id, role, content, sources_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (msg_id, conversation_id, role, content, sources_json, created_at),
        )
        conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (created_at, conversation_id),
        )
    return {
        "id": msg_id,
        "conversation_id": conversation_id,
        "role": role,
        "content": content,
        "sources": sources or [],
        "created_at": created_at,
    }


def list_messages(conversation_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, conversation_id, role, content, sources_json, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY created_at ASC
            """,
            (conversation_id,),
        ).fetchall()
    result: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        raw_sources = item.pop("sources_json", None)
        item["sources"] = json.loads(raw_sources) if raw_sources else []
        result.append(item)
    return result
