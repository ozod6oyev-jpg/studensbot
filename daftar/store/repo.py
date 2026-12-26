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
    MoodleAttachment,
    MoodleCourse,
    MoodleItem,
    MoodleProfile,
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

    # — a'zolar: bot egasi profil biriktirgan odamlar (ALLOWED_CHAT_IDS dan tashqari) —

    def set_site_status(self, chat_id: int, moodle_item_id: int, site_status: str, grade: str = "") -> None:
        self.conn.execute(
            "UPDATE moodle_items SET site_status = ?, site_grade = ? WHERE chat_id = ? AND moodle_item_id = ?",
            (site_status, grade, chat_id, moodle_item_id),
        )

    def was_reminded(self, chat_id: int, moodle_item_id: int, closes: str, hours: int) -> bool:
        """Shu muddat uchun `hours` soatlik (yoki undan ham yaqinroq) eslatma yuborilganmi?"""
        row = self.conn.execute(
            "SELECT hours FROM moodle_reminders WHERE chat_id = ? AND moodle_item_id = ? AND closes = ?",
            (chat_id, moodle_item_id, closes),
        ).fetchone()
        return row is not None and row["hours"] <= hours

    def mark_reminded(self, chat_id: int, moodle_item_id: int, closes: str, hours: int) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO moodle_reminders (chat_id, moodle_item_id, closes, hours) VALUES (?, ?, ?, ?)",
            (chat_id, moodle_item_id, closes, hours),
        )

    def was_sent(self, chat_id: int, key: str) -> bool:
        query = "SELECT 1 FROM sent_once WHERE chat_id = ? AND key = ?"
        return self.conn.execute(query, (chat_id, key)).fetchone() is not None

    def mark_sent(self, chat_id: int, key: str) -> None:
        self.conn.execute("INSERT OR IGNORE INTO sent_once (chat_id, key) VALUES (?, ?)", (chat_id, key))

    def mark_synced(self, chat_id: int, username: str, at: float | None, error: str | None) -> None:
        """Faqat sinxronlash natijasini yozadi: shu orada o'zgargan filtr yoki o'chirilgan profil tiklanib qolmaydi."""
        self.conn.execute(
            """UPDATE moodle_profiles SET last_sync_at = COALESCE(?, last_sync_at), last_error = ?
               WHERE chat_id = ? AND username = ?""",
            (at, error, chat_id, username),
        )

    def is_course_notebook(self, notebook_id: str) -> bool:
        """Daftar Moodle faniga biriktirilganmi?"""
        query = "SELECT 1 FROM moodle_courses WHERE notebook_id = ?"
        return self.conn.execute(query, (notebook_id,)).fetchone() is not None

    def is_member(self, tg_id: int) -> bool:
        return self.conn.execute("SELECT 1 FROM members WHERE tg_id = ?", (tg_id,)).fetchone() is not None

    def members(self) -> list[int]:
        return [row["tg_id"] for row in self.conn.execute("SELECT tg_id FROM members ORDER BY added_at")]

    def add_member(self, tg_id: int, added_by: int) -> None:
        self.conn.execute(
            "INSERT INTO members (tg_id, added_by, added_at) VALUES (?, ?, ?) ON CONFLICT(tg_id) DO NOTHING",
            (tg_id, added_by, time.time()),
        )

    def remove_member(self, tg_id: int) -> None:
        self.conn.execute("DELETE FROM members WHERE tg_id = ?", (tg_id,))


def _dump_changes(changes: list[SideChange]) -> str:
    return json.dumps([{"idx": c.idx, "text": c.text, "style": c.style} for c in changes], ensure_ascii=False)


def _edit(row: sqlite3.Row) -> Edit:
    before = [SideChange(item["idx"], item["text"], item.get("style")) for item in json.loads(row["before"])]
    return Edit(row["id"], row["at"], row["label"], before, row["added_sides"])


def _moodle_profile(row: sqlite3.Row) -> MoodleProfile:
    return MoodleProfile(
        chat_id=row["chat_id"],
        base_url=row["base_url"],
        username=row["username"],
        secret=row["secret"],
        ws_token=row["ws_token"],
        subject_filter=row["subject_filter"],
        enabled=bool(row["enabled"]),
        last_sync_at=row["last_sync_at"],
        last_error=row["last_error"],
        updated_at=row["updated_at"],
        full_name=row["full_name"],
    )


def _moodle_course(row: sqlite3.Row) -> MoodleCourse:
    return MoodleCourse(
        chat_id=row["chat_id"],
        moodle_course_id=row["moodle_course_id"],
        fullname=row["fullname"],
        shortname=row["shortname"],
        url=row["url"],
        notebook_id=row["notebook_id"],
        updated_at=row["updated_at"],
    )


def _moodle_item(row: sqlite3.Row) -> MoodleItem:
    raw_att = json.loads(row["attachments"] or "[]")
    attachments = [
        MoodleAttachment(
            name=item.get("name", "fayl"),
            url=item.get("url", ""),
            local_path=item.get("local_path"),
            mime_type=item.get("mime_type", ""),
        )
        for item in raw_att
    ]
    return MoodleItem(
        chat_id=row["chat_id"],
        moodle_item_id=row["moodle_item_id"],
        moodle_course_id=row["moodle_course_id"],
        kind=row["kind"],
        title=row["title"],
        url=row["url"],
        description=row["description"],
        opens_at=row["opens_at"],
        closes_at=row["closes_at"],
        status=row["status"],
        attachments=attachments,
        ai_summary=row["ai_summary"],
        updated_at=row["updated_at"],
        site_status=row["site_status"],
        site_grade=row["site_grade"],
    )


def _attach_moodle_methods() -> None:
    def moodle_profile(self: Store, chat_id: int) -> MoodleProfile | None:
        row = self.conn.execute("SELECT * FROM moodle_profiles WHERE chat_id = ?", (chat_id,)).fetchone()
        return _moodle_profile(row) if row else None

    def moodle_profiles_enabled(self: Store) -> list[MoodleProfile]:
        rows = self.conn.execute("SELECT * FROM moodle_profiles WHERE enabled = 1").fetchall()
        return [_moodle_profile(r) for r in rows]

    def save_moodle_profile(self: Store, profile: MoodleProfile) -> None:
        now = time.time()
        self.conn.execute(
            """INSERT INTO moodle_profiles
                   (chat_id, base_url, username, secret, ws_token, subject_filter,
                    enabled, last_sync_at, last_error, updated_at, full_name)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(chat_id) DO UPDATE SET
                   base_url = excluded.base_url,
                   username = excluded.username,
                   secret = excluded.secret,
                   ws_token = excluded.ws_token,
                   subject_filter = excluded.subject_filter,
                   enabled = excluded.enabled,
                   last_sync_at = excluded.last_sync_at,
                   last_error = excluded.last_error,
                   updated_at = excluded.updated_at,
                   full_name = excluded.full_name""",
            (
                profile.chat_id,
                profile.base_url.rstrip("/"),
                profile.username,
                profile.secret,
                profile.ws_token,
                profile.subject_filter,
                int(profile.enabled),
                profile.last_sync_at,
                profile.last_error,
                now,
                profile.full_name,
            ),
        )

    def delete_moodle_profile(self: Store, chat_id: int) -> None:
        with self.tx():
            self.conn.execute("DELETE FROM moodle_items WHERE chat_id = ?", (chat_id,))
            self.conn.execute("DELETE FROM moodle_courses WHERE chat_id = ?", (chat_id,))
            self.conn.execute("DELETE FROM moodle_profiles WHERE chat_id = ?", (chat_id,))

    def upsert_moodle_course(self: Store, course: MoodleCourse) -> MoodleCourse:
        now = time.time()
        existing = self.conn.execute(
            "SELECT * FROM moodle_courses WHERE chat_id = ? AND moodle_course_id = ?",
            (course.chat_id, course.moodle_course_id),
        ).fetchone()
        notebook_id = course.notebook_id or (existing["notebook_id"] if existing else None)
        self.conn.execute(
            """INSERT INTO moodle_courses
                   (chat_id, moodle_course_id, fullname, shortname, url, notebook_id, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(chat_id, moodle_course_id) DO UPDATE SET
                   fullname = excluded.fullname,
                   shortname = excluded.shortname,
                   url = excluded.url,
                   notebook_id = excluded.notebook_id,
                   updated_at = excluded.updated_at""",
            (
                course.chat_id,
                course.moodle_course_id,
                course.fullname,
                course.shortname,
                course.url,
                notebook_id,
                now,
            ),
        )
        row = self.conn.execute(
            "SELECT * FROM moodle_courses WHERE chat_id = ? AND moodle_course_id = ?",
            (course.chat_id, course.moodle_course_id),
        ).fetchone()
        return _moodle_course(row)

    def moodle_courses(self: Store, chat_id: int) -> list[MoodleCourse]:
        rows = self.conn.execute(
            "SELECT * FROM moodle_courses WHERE chat_id = ? ORDER BY fullname",
            (chat_id,),
        ).fetchall()
        return [_moodle_course(r) for r in rows]

    def moodle_course(self: Store, chat_id: int, moodle_course_id: int) -> MoodleCourse | None:
        row = self.conn.execute(
            "SELECT * FROM moodle_courses WHERE chat_id = ? AND moodle_course_id = ?",
            (chat_id, moodle_course_id),
        ).fetchone()
        return _moodle_course(row) if row else None

    def link_course_notebook(self: Store, chat_id: int, moodle_course_id: int, notebook_id: str) -> None:
        self.conn.execute(
            "UPDATE moodle_courses SET notebook_id = ?, updated_at = ? WHERE chat_id = ? AND moodle_course_id = ?",
            (notebook_id, time.time(), chat_id, moodle_course_id),
        )

    def upsert_moodle_item(self: Store, item: MoodleItem) -> tuple[MoodleItem, bool]:
        """Topshiriqni saqlaydi/yangilaydi. Qaytaradi: (item, yangi_edi_mi)."""
        now = time.time()
        existing = self.conn.execute(
            "SELECT * FROM moodle_items WHERE chat_id = ? AND moodle_item_id = ?",
            (item.chat_id, item.moodle_item_id),
        ).fetchone()
        is_new = existing is None
        status = item.status if is_new else existing["status"]
        ai_summary = item.ai_summary if item.ai_summary is not None else (existing["ai_summary"] if existing else None)
        attachments_json = json.dumps(
            [
                {
                    "name": a.name,
                    "url": a.url,
                    "local_path": a.local_path,
                    "mime_type": a.mime_type,
                }
                for a in item.attachments
            ],
            ensure_ascii=False,
        )
        self.conn.execute(
            """INSERT INTO moodle_items
                   (chat_id, moodle_item_id, moodle_course_id, kind, title, url, description,
                    opens_at, closes_at, status, attachments, ai_summary, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(chat_id, moodle_item_id) DO UPDATE SET
                   moodle_course_id = excluded.moodle_course_id,
                   kind = excluded.kind,
                   title = excluded.title,
                   url = excluded.url,
                   description = CASE WHEN excluded.description != '' THEN excluded.description
                                      ELSE moodle_items.description END,
                   opens_at = COALESCE(excluded.opens_at, moodle_items.opens_at),
                   closes_at = COALESCE(excluded.closes_at, moodle_items.closes_at),
                   attachments = CASE WHEN excluded.attachments != '[]' THEN excluded.attachments
                                      ELSE moodle_items.attachments END,
                   ai_summary = COALESCE(excluded.ai_summary, moodle_items.ai_summary),
                   updated_at = excluded.updated_at""",
            (
                item.chat_id,
                item.moodle_item_id,
                item.moodle_course_id,
                item.kind,
                item.title,
                item.url,
                item.description,
                item.opens_at,
                item.closes_at,
                status,
                attachments_json,
                ai_summary,
                now,
            ),
        )
        row = self.conn.execute(
            "SELECT * FROM moodle_items WHERE chat_id = ? AND moodle_item_id = ?",
            (item.chat_id, item.moodle_item_id),
        ).fetchone()
        return _moodle_item(row), is_new

    def moodle_items(
        self: Store, chat_id: int, moodle_course_id: int | None = None
    ) -> list[MoodleItem]:
        if moodle_course_id is None:
            rows = self.conn.execute(
                "SELECT * FROM moodle_items WHERE chat_id = ? ORDER BY updated_at DESC",
                (chat_id,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM moodle_items WHERE chat_id = ? AND moodle_course_id = ? ORDER BY moodle_item_id",
                (chat_id, moodle_course_id),
            ).fetchall()
        return [_moodle_item(r) for r in rows]

    def moodle_item(self: Store, chat_id: int, moodle_item_id: int) -> MoodleItem | None:
        row = self.conn.execute(
            "SELECT * FROM moodle_items WHERE chat_id = ? AND moodle_item_id = ?",
            (chat_id, moodle_item_id),
        ).fetchone()
        return _moodle_item(row) if row else None

    def set_moodle_item_status(self: Store, chat_id: int, moodle_item_id: int, status: str) -> None:
        self.conn.execute(
            "UPDATE moodle_items SET status = ?, updated_at = ? WHERE chat_id = ? AND moodle_item_id = ?",
            (status, time.time(), chat_id, moodle_item_id),
        )

    def set_moodle_item_summary(self: Store, chat_id: int, moodle_item_id: int, summary: str) -> None:
        self.conn.execute(
            "UPDATE moodle_items SET ai_summary = ?, updated_at = ? WHERE chat_id = ? AND moodle_item_id = ?",
            (summary, time.time(), chat_id, moodle_item_id),
        )

    Store.moodle_profile = moodle_profile  # type: ignore[attr-defined]
    Store.moodle_profiles_enabled = moodle_profiles_enabled  # type: ignore[attr-defined]
    Store.save_moodle_profile = save_moodle_profile  # type: ignore[attr-defined]
    Store.delete_moodle_profile = delete_moodle_profile  # type: ignore[attr-defined]
    Store.upsert_moodle_course = upsert_moodle_course  # type: ignore[attr-defined]
    Store.moodle_courses = moodle_courses  # type: ignore[attr-defined]
    Store.moodle_course = moodle_course  # type: ignore[attr-defined]
    Store.link_course_notebook = link_course_notebook  # type: ignore[attr-defined]
    Store.upsert_moodle_item = upsert_moodle_item  # type: ignore[attr-defined]
    Store.moodle_items = moodle_items  # type: ignore[attr-defined]
    Store.moodle_item = moodle_item  # type: ignore[attr-defined]
    Store.set_moodle_item_status = set_moodle_item_status  # type: ignore[attr-defined]
    Store.set_moodle_item_summary = set_moodle_item_summary  # type: ignore[attr-defined]


_attach_moodle_methods()
