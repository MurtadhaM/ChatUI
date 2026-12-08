"""SQLite persistence for indexed files, chunks, conversations and messages."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from ..config import settings

_write_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT UNIQUE NOT NULL,
    source_type TEXT NOT NULL DEFAULT 'local',
    name TEXT NOT NULL,
    ext TEXT NOT NULL DEFAULT '',
    size INTEGER NOT NULL DEFAULT 0,
    mtime REAL NOT NULL DEFAULT 0,
    sha256 TEXT,
    status TEXT NOT NULL DEFAULT 'queued',
    error TEXT,
    chunks INTEGER NOT NULL DEFAULT 0,
    remote_site TEXT,
    remote_drive TEXT,
    remote_item TEXT,
    last_indexed TEXT
);
CREATE INDEX IF NOT EXISTS idx_files_source ON files(source_type);
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL DEFAULT 0,
    section TEXT,
    text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chunks_file ON chunks(file_id);
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL DEFAULT 'New chat',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    sources_json TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def conn() -> Iterator[sqlite3.Connection]:
    path = settings.db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(path), timeout=30)
    c.row_factory = sqlite3.Row
    try:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def init_db() -> None:
    with _write_lock, conn() as c:
        c.executescript(SCHEMA)


# ---------------------------------------------------------------- files -----
_ALLOWED_FILE_COLS = {
    "source_type", "name", "ext", "size", "mtime", "sha256", "status",
    "error", "chunks", "remote_site", "remote_drive", "remote_item",
    "last_indexed",
}


def upsert_file(path: str, **fields: Any) -> int:
    bad = set(fields) - _ALLOWED_FILE_COLS
    if bad:
        raise ValueError(f"Unknown file columns: {bad}")
    with _write_lock, conn() as c:
        row = c.execute("SELECT id FROM files WHERE path=?", (path,)).fetchone()
        if row:
            fid = int(row["id"])
            if fields:
                sets = ", ".join(f"{k}=?" for k in fields)
                c.execute(f"UPDATE files SET {sets} WHERE id=?", (*fields.values(), fid))
            return fid
        cols = ["path", *fields.keys()]
        c.execute(
            f"INSERT INTO files ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",
            (path, *fields.values()),
        )
        return int(c.execute("SELECT last_insert_rowid()").fetchone()[0])


def replace_chunks(file_id: int, chunks: list[dict]) -> None:
    with _write_lock, conn() as c:
        c.execute("DELETE FROM chunks WHERE file_id=?", (file_id,))
        c.executemany(
            "INSERT INTO chunks (file_id, ordinal, section, text) VALUES (?,?,?,?)",
            [(file_id, i, ch.get("section"), ch["text"]) for i, ch in enumerate(chunks)],
        )
        c.execute(
            "UPDATE files SET chunks=?, status='indexed', error=NULL, last_indexed=? WHERE id=?",
            (len(chunks), now_iso(), file_id),
        )


def mark_file_error(file_id: int, message: str) -> None:
    with _write_lock, conn() as c:
        c.execute(
            "UPDATE files SET status='error', error=? WHERE id=?",
            (message[:500], file_id),
        )


def delete_file(path: str) -> None:
    with _write_lock, conn() as c:
        c.execute("DELETE FROM files WHERE path=?", (path,))


def get_file_by_path(path: str) -> sqlite3.Row | None:
    with conn() as c:
        return c.execute("SELECT * FROM files WHERE path=?", (path,)).fetchone()


def get_file_by_id(file_id: int) -> sqlite3.Row | None:
    with conn() as c:
        return c.execute("SELECT * FROM files WHERE id=?", (file_id,)).fetchone()


def list_files() -> list[sqlite3.Row]:
    with conn() as c:
        return c.execute(
            "SELECT * FROM files ORDER BY source_type, name COLLATE NOCASE"
        ).fetchall()


def all_chunks() -> list[sqlite3.Row]:
    with conn() as c:
        return c.execute(
            "SELECT ch.id, ch.file_id, ch.ordinal, ch.section, ch.text, "
            "f.name, f.path, f.source_type, f.ext "
            "FROM chunks ch JOIN files f ON f.id = ch.file_id "
            "WHERE f.status = 'indexed'"
        ).fetchall()


def knowledge_stats() -> dict:
    with conn() as c:
        files = c.execute("SELECT COUNT(*) FROM files").fetchone()[0]
        indexed = c.execute(
            "SELECT COUNT(*) FROM files WHERE status='indexed'"
        ).fetchone()[0]
        errors = c.execute(
            "SELECT COUNT(*) FROM files WHERE status='error'"
        ).fetchone()[0]
        chunks = c.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    return {"files": files, "indexed": indexed, "errors": errors, "chunks": chunks}


# --------------------------------------------------------- conversations ----
def create_conversation(title: str = "New chat") -> int:
    with _write_lock, conn() as c:
        cur = c.execute(
            "INSERT INTO conversations (title, created_at) VALUES (?, ?)",
            (title or "New chat", now_iso()),
        )
        return int(cur.lastrowid)


def list_conversations() -> list[sqlite3.Row]:
    with conn() as c:
        return c.execute(
            "SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) "
            "AS message_count FROM conversations c ORDER BY c.id DESC LIMIT 200"
        ).fetchall()


def rename_conversation(conversation_id: int, title: str) -> None:
    with _write_lock, conn() as c:
        c.execute(
            "UPDATE conversations SET title=? WHERE id=?", (title, conversation_id)
        )


def get_conversation(conversation_id: int) -> sqlite3.Row | None:
    with conn() as c:
        return c.execute(
            "SELECT * FROM conversations WHERE id=?", (conversation_id,)
        ).fetchone()


def delete_conversation(conversation_id: int) -> None:
    with _write_lock, conn() as c:
        c.execute("DELETE FROM messages WHERE conversation_id=?", (conversation_id,))
        c.execute("DELETE FROM conversations WHERE id=?", (conversation_id,))


# -------------------------------------------------------------- messages ----
def add_message(
    conversation_id: int,
    role: str,
    content: str,
    sources: list[dict] | None = None,
) -> int:
    with _write_lock, conn() as c:
        cur = c.execute(
            "INSERT INTO messages (conversation_id, role, content, sources_json, created_at) "
            "VALUES (?,?,?,?,?)",
            (
                conversation_id,
                role,
                content,
                json.dumps(sources) if sources else None,
                now_iso(),
            ),
        )
        return int(cur.lastrowid)


def get_messages(conversation_id: int) -> list[dict]:
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM messages WHERE conversation_id=? ORDER BY id",
            (conversation_id,),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d.pop("conversation_id", None)
        if d.get("sources_json"):
            try:
                d["sources"] = json.loads(d.pop("sources_json"))
            except json.JSONDecodeError:
                d["sources"] = []
        else:
            d.pop("sources_json", None)
            d["sources"] = []
        out.append(d)
    return out
