"""SQLite bazasi: sxema va uning versiyalari.

Har o'zgarish `MIGRATIONS` ro'yxatiga yangi qadam bo'lib qo'shiladi; baza ochilganda
`PRAGMA user_version` dan keyingi qadamlar avtomatik bajariladi. Mavjud qadamlar
hech qachon o'zgartirilmaydi.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

MIGRATIONS: list[str] = [
    # 1 — chatlar, daftarlar, betlar, tahrir tarixi
    """
    CREATE TABLE chats (
        chat_id         INTEGER PRIMARY KEY,
        prefs           TEXT NOT NULL DEFAULT '{}',
        active_notebook TEXT,
        state           TEXT NOT NULL DEFAULT '{}',
        updated_at      REAL NOT NULL
    );
    CREATE TABLE notebooks (
        id          TEXT PRIMARY KEY,
        chat_id     INTEGER NOT NULL,
        title       TEXT NOT NULL,
        sheets      INTEGER NOT NULL,
        paper       TEXT NOT NULL,
        created_at  REAL NOT NULL
    );
    CREATE INDEX notebooks_by_chat ON notebooks (chat_id, created_at);
    CREATE TABLE sides (
        notebook_id TEXT NOT NULL REFERENCES notebooks (id) ON DELETE CASCADE,
        idx         INTEGER NOT NULL,
        text        TEXT NOT NULL,
        style       TEXT,
        created_at  REAL NOT NULL,
        PRIMARY KEY (notebook_id, idx)
    );
    CREATE TABLE edits (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        notebook_id TEXT NOT NULL REFERENCES notebooks (id) ON DELETE CASCADE,
        at          REAL NOT NULL,
        label       TEXT NOT NULL,
        before      TEXT NOT NULL,
        added_sides INTEGER NOT NULL
    );
    CREATE INDEX edits_by_notebook ON edits (notebook_id, id);
    """,
]


def connect(path: Path | str) -> sqlite3.Connection:
    """Bazani ochadi (kerak bo'lsa yaratadi) va sxemani oxirgi versiyaga keltiradi."""
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    migrate(conn)
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
        conn.execute("BEGIN")
        try:
            for statement in script.split(";"):
                if statement.strip():
                    conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {number}")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
