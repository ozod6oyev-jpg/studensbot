"""Ombor: chat sozlamalari, daftarlar va betlar ustidagi amallar.

Betlarni o'zgartiruvchi har amal bitta tranzaksiyada bajariladi va tarixga yoziladi:
bir xabar bir necha betga tushsa ham "orqaga qaytarish" uni butunlay qaytaradi,
xato bo'lsa esa daftar yarim yozilgan holda qolmaydi.
"""

from __future__ import annotations

import json
import secrets
import sqlite3
import string
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from daftar.engine.style import Paper
from daftar.store.db import connect
from daftar.store.models import (
    MAX_EDIT_HISTORY,
    SHEET_CHOICES,
    Edit,
    Notebook,
    Prefs,
    Side,
    SideChange,
    clean_title,
)

_ID_ALPHABET = string.ascii_lowercase + string.digits


def new_notebook_id() -> str:
    return "nb" + "".join(secrets.choice(_ID_ALPHABET) for _ in range(9))


class Store:
    def __init__(self, path: Path | str) -> None:
        self.conn = connect(path)

    def close(self) -> None:
        self.conn.close()

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            yield self.conn
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise

    # ------------------------------------------------------------------ chat

    def _ensure_chat(self, chat_id: int) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO chats (chat_id, updated_at) VALUES (?, ?)", (chat_id, time.time())
        )

    def prefs(self, chat_id: int) -> Prefs:
        row = self.conn.execute("SELECT prefs FROM chats WHERE chat_id = ?", (chat_id,)).fetchone()
        return Prefs.from_json(json.loads(row["prefs"]) if row else None)

    def save_prefs(self, chat_id: int, prefs: Prefs) -> None:
        self._ensure_chat(chat_id)
        self.conn.execute(
            "UPDATE chats SET prefs = ?, updated_at = ? WHERE chat_id = ?",
            (json.dumps(prefs.to_json()), time.time(), chat_id),
        )

    def state(self, chat_id: int) -> dict[str, Any]:
        """Chatning kichik ish holati (masalan, keyingi yozuv joyi)."""
        row = self.conn.execute("SELECT state FROM chats WHERE chat_id = ?", (chat_id,)).fetchone()
        return json.loads(row["state"]) if row else {}

    def save_state(self, chat_id: int, state: dict[str, Any]) -> None:
        self._ensure_chat(chat_id)
        self.conn.execute(
            "UPDATE chats SET state = ?, updated_at = ? WHERE chat_id = ?",
            (json.dumps(state, ensure_ascii=False), time.time(), chat_id),
        )

    def active_id(self, chat_id: int) -> str | None:
        row = self.conn.execute("SELECT active_notebook FROM chats WHERE chat_id = ?", (chat_id,)).fetchone()
        return row["active_notebook"] if row else None

    def set_active(self, chat_id: int, notebook_id: str | None) -> None:
        self._ensure_chat(chat_id)
        self.conn.execute(
            "UPDATE chats SET active_notebook = ?, updated_at = ? WHERE chat_id = ?",
            (notebook_id, time.time(), chat_id),
        )

    def active(self, chat_id: int) -> Notebook | None:
        notebook_id = self.active_id(chat_id)
        notebook = self.notebook(notebook_id) if notebook_id else None
        return notebook if notebook is not None and notebook.chat_id == chat_id else None

    # ------------------------------------------------------------------ daftarlar

    def _notebook(self, row: sqlite3.Row, used: int) -> Notebook:
        return Notebook(
            id=row["id"],
            chat_id=row["chat_id"],
            title=row["title"],
            sheets=row["sheets"],
            paper=Paper(row["paper"]),
            created_at=row["created_at"],
            used=used,
        )

    def notebooks(self, chat_id: int) -> list[Notebook]:
        rows = self.conn.execute(
            """SELECT n.*, (SELECT COUNT(*) FROM sides s WHERE s.notebook_id = n.id) AS used
               FROM notebooks n WHERE n.chat_id = ? ORDER BY n.created_at, n.rowid""",
            (chat_id,),
        ).fetchall()
        return [self._notebook(row, row["used"]) for row in rows]

    def notebook(self, notebook_id: str) -> Notebook | None:
        row = self.conn.execute("SELECT * FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
        if row is None:
            return None
        sides = [
            Side(r["idx"], r["text"], json.loads(r["style"]) if r["style"] else None, r["created_at"])
            for r in self.conn.execute(
                "SELECT * FROM sides WHERE notebook_id = ? ORDER BY idx", (notebook_id,)
            ).fetchall()
        ]
        notebook = self._notebook(row, len(sides))
        notebook.sides = sides
        return notebook

    def default_title(self, chat_id: int) -> str:
        taken = {n.title for n in self.notebooks(chat_id)}
        number = 1
        while f"{number}-daftar" in taken:
            number += 1
        return f"{number}-daftar"

    def free_title(self, chat_id: int, title: str) -> str:
        """Shu nomli daftar bor bo'lsa — «Fizika 2», «Fizika 3»…"""
        taken = {n.title for n in self.notebooks(chat_id)}
        number, free = 1, title
        while free in taken:
            number += 1
            free = f"{title} {number}"
        return free

    def create_notebook(
        self,
        chat_id: int,
        sheets: int,
        paper: Paper,
        title: str | None = None,
        *,
        notebook_id: str | None = None,
        created_at: float | None = None,
    ) -> Notebook:
        if sheets not in SHEET_CHOICES:
            raise ValueError(f"varaqlar soni {SHEET_CHOICES} dan biri bo'lishi kerak")
        title = clean_title(title or "") or self.default_title(chat_id)
        notebook = Notebook(
            id=notebook_id or new_notebook_id(),
            chat_id=chat_id,
            title=title,
            sheets=sheets,
            paper=Paper(paper),
            created_at=created_at if created_at is not None else time.time(),
        )
        with self.tx():
            self._ensure_chat(chat_id)
            self.conn.execute(
                "INSERT INTO notebooks (id, chat_id, title, sheets, paper, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (notebook.id, chat_id, title, sheets, notebook.paper.value, notebook.created_at),
            )
        return notebook

    def rename(self, notebook_id: str, title: str) -> bool:
        cleaned = clean_title(title)
        if cleaned is None:
            return False
        cursor = self.conn.execute("UPDATE notebooks SET title = ? WHERE id = ?", (cleaned, notebook_id))
        return cursor.rowcount == 1

    def set_paper(self, notebook_id: str, paper: Paper) -> bool:
        """Qog'oz turini almashtiradi — faqat bo'sh daftarda: yozilgan betlar boshqa qatorlarga ko'chmaydi."""
        cursor = self.conn.execute(
            "UPDATE notebooks SET paper = ? WHERE id = ? "
            "AND NOT EXISTS (SELECT 1 FROM sides WHERE notebook_id = notebooks.id)",
            (Paper(paper).value, notebook_id),
        )
        return cursor.rowcount == 1

    def delete(self, notebook_id: str) -> bool:
        with self.tx():
            self.conn.execute(
                "UPDATE chats SET active_notebook = NULL WHERE active_notebook = ?", (notebook_id,)
            )
            cursor = self.conn.execute("DELETE FROM notebooks WHERE id = ?", (notebook_id,))
        return cursor.rowcount == 1

    # ------------------------------------------------------------------ betlar

    def apply(self, notebook_id: str, changes: list[SideChange], label: str) -> bool:
        """Betlarni almashtiradi/qo'shadi va oldingi holatni tarixga yozadi.

        Yangi betlar faqat ketma-ket qo'shiladi (daftar oxiridan); sig'im oshsa — rad etiladi.
        """
        if not changes:
            return False
        with self.tx():
            row = self.conn.execute("SELECT sheets FROM notebooks WHERE id = ?", (notebook_id,)).fetchone()
            if row is None:
                return False
            existing = {
                r["idx"]: SideChange(r["idx"], r["text"], json.loads(r["style"]) if r["style"] else None)
                for r in self.conn.execute(
                    "SELECT idx, text, style FROM sides WHERE notebook_id = ?", (notebook_id,)
                ).fetchall()
            }
            count = len(existing)
            new_indices = sorted(c.idx for c in changes if c.idx not in existing)
            if new_indices and new_indices != list(range(count, count + len(new_indices))):
                raise ValueError("yangi betlar daftar oxiridan ketma-ket qo'shilishi kerak")
            if count + len(new_indices) > row["sheets"] * 2:
                return False

            now = time.time()
            before = [existing[c.idx] for c in changes if c.idx in existing]
            for change in changes:
                self.conn.execute(
                    """INSERT INTO sides (notebook_id, idx, text, style, created_at) VALUES (?, ?, ?, ?, ?)
                       ON CONFLICT (notebook_id, idx) DO UPDATE SET text = excluded.text, style = excluded.style""",
                    (
                        notebook_id,
                        change.idx,
                        change.text,
                        json.dumps(change.style) if change.style is not None else None,
                        now,
                    ),
                )
            self.conn.execute(
                "INSERT INTO edits (notebook_id, at, label, before, added_sides) VALUES (?, ?, ?, ?, ?)",
                (notebook_id, now, label, _dump_changes(before), len(new_indices)),
            )
            self.conn.execute(
                """DELETE FROM edits WHERE notebook_id = ? AND id NOT IN
                   (SELECT id FROM edits WHERE notebook_id = ? ORDER BY id DESC LIMIT ?)""",
                (notebook_id, notebook_id, MAX_EDIT_HISTORY),
            )
        return True

    def last_edit(self, notebook_id: str) -> Edit | None:
        row = self.conn.execute(
            "SELECT * FROM edits WHERE notebook_id = ? ORDER BY id DESC LIMIT 1", (notebook_id,)
        ).fetchone()
        return _edit(row) if row else None

    def undo(self, notebook_id: str) -> Edit | None:
        """Oxirgi amalni qaytaradi: o'zgargan betlar avvalgi holatiga, qo'shilgan betlar olib tashlanadi."""
        with self.tx():
            row = self.conn.execute(
                "SELECT * FROM edits WHERE notebook_id = ? ORDER BY id DESC LIMIT 1", (notebook_id,)
            ).fetchone()
            if row is None:
                return None
            edit = _edit(row)
            count = self.conn.execute(
                "SELECT COUNT(*) FROM sides WHERE notebook_id = ?", (notebook_id,)
            ).fetchone()[0]
            if edit.added_sides:
                self.conn.execute(
                    "DELETE FROM sides WHERE notebook_id = ? AND idx >= ?",
                    (notebook_id, count - edit.added_sides),
                )
            for change in edit.before:
                self.conn.execute(
                    "UPDATE sides SET text = ?, style = ? WHERE notebook_id = ? AND idx = ?",
                    (
                        change.text,
                        json.dumps(change.style) if change.style is not None else None,
                        notebook_id,
                        change.idx,
                    ),
                )
            self.conn.execute("DELETE FROM edits WHERE id = ?", (edit.id,))
        return edit

    def import_history(self, notebook_id: str, edits: list[Edit]) -> None:
        """Eski bazadan ko'chirilgan tahrir tarixi (eng eskisidan boshlab)."""
        with self.tx():
            for edit in edits[-MAX_EDIT_HISTORY:]:
                self.conn.execute(
                    "INSERT INTO edits (notebook_id, at, label, before, added_sides) VALUES (?, ?, ?, ?, ?)",
                    (notebook_id, edit.at, edit.label, _dump_changes(edit.before), edit.added_sides),
                )


def _dump_changes(changes: list[SideChange]) -> str:
    return json.dumps([{"idx": c.idx, "text": c.text, "style": c.style} for c in changes], ensure_ascii=False)


def _edit(row: sqlite3.Row) -> Edit:
    before = [SideChange(item["idx"], item["text"], item.get("style")) for item in json.loads(row["before"])]
    return Edit(row["id"], row["at"], row["label"], before, row["added_sides"])
