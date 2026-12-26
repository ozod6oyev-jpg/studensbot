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
    # 2 — Moodle profillari, kurslar (har biriga 96 varaqli daftar), topshiriqlar va testlar
    """
    CREATE TABLE moodle_profiles (
        chat_id         INTEGER PRIMARY KEY,
        base_url        TEXT NOT NULL,
        username        TEXT NOT NULL,
        secret          TEXT NOT NULL DEFAULT '',
        ws_token        TEXT NOT NULL DEFAULT '',
        subject_filter  TEXT NOT NULL DEFAULT 'matematika',
        enabled         INTEGER NOT NULL DEFAULT 1,
        last_sync_at    REAL,
        last_error      TEXT,
        updated_at      REAL NOT NULL
    );
    CREATE TABLE moodle_courses (
        chat_id          INTEGER NOT NULL,
        moodle_course_id INTEGER NOT NULL,
        fullname         TEXT NOT NULL,
        shortname        TEXT NOT NULL DEFAULT '',
        url              TEXT NOT NULL DEFAULT '',
        notebook_id      TEXT REFERENCES notebooks (id) ON DELETE SET NULL,
        updated_at       REAL NOT NULL,
        PRIMARY KEY (chat_id, moodle_course_id)
    );
    CREATE INDEX moodle_courses_by_chat ON moodle_courses (chat_id, fullname);
    CREATE TABLE moodle_items (
        chat_id          INTEGER NOT NULL,
        moodle_item_id   INTEGER NOT NULL,
        moodle_course_id INTEGER NOT NULL,
        kind             TEXT NOT NULL,
        title            TEXT NOT NULL,
        url              TEXT NOT NULL DEFAULT '',
        description      TEXT NOT NULL DEFAULT '',
        opens_at         TEXT,
        closes_at        TEXT,
        status           TEXT NOT NULL DEFAULT 'new',
        attachments      TEXT NOT NULL DEFAULT '[]',
        ai_summary       TEXT,
        updated_at       REAL NOT NULL,
        PRIMARY KEY (chat_id, moodle_item_id)
    );
    CREATE INDEX moodle_items_by_course ON moodle_items (chat_id, moodle_course_id, kind);
    CREATE INDEX moodle_items_by_status ON moodle_items (chat_id, status);
    """,
    # 3 — bot egasi Moodle profilini boshqa odamning Telegram ID siga biriktiradi
    """
    ALTER TABLE moodle_profiles ADD COLUMN full_name TEXT NOT NULL DEFAULT '';
    CREATE TABLE members (
        tg_id     INTEGER PRIMARY KEY,
        added_by  INTEGER NOT NULL,
        added_at  REAL NOT NULL
    );
    """,
    # 4 — sahifadan noto'g'ri o'qilgan sanalar («course index», «s: Tuesday, ...») tozalanadi; saytdagi holat
    """
    UPDATE moodle_items SET opens_at = NULL WHERE opens_at NOT GLOB '*[0-9][0-9][0-9][0-9]*';
    UPDATE moodle_items SET closes_at = NULL WHERE closes_at NOT GLOB '*[0-9][0-9][0-9][0-9]*';
    UPDATE moodle_items SET opens_at = substr(opens_at, 4) WHERE opens_at LIKE 's: %';
    UPDATE moodle_items SET closes_at = substr(closes_at, 4) WHERE closes_at LIKE 's: %';
    ALTER TABLE moodle_items ADD COLUMN site_status TEXT NOT NULL DEFAULT '';
    ALTER TABLE moodle_items ADD COLUMN site_grade TEXT NOT NULL DEFAULT '';
    """,
    # 5 — yuborilgan muddat eslatmalari (muddat uzaytirilsa, yangi muddat uchun qayta eslatiladi)
    """
    CREATE TABLE moodle_reminders (
        chat_id         INTEGER NOT NULL,
        moodle_item_id  INTEGER NOT NULL,
        closes          TEXT NOT NULL,
        hours           INTEGER NOT NULL,
        PRIMARY KEY (chat_id, moodle_item_id, closes)
    );
    """,
    # 6 — bir martalik xabarlar (masalan, `new-year-2027`): qayta ishga tushganda takrorlanmaydi
    """
    CREATE TABLE sent_once (
        chat_id  INTEGER NOT NULL,
        key      TEXT NOT NULL,
        PRIMARY KEY (chat_id, key)
    );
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
