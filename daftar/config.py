"""Ishga tushirish sozlamalari — muhit o'zgaruvchilari (`.env` fayli ham o'qiladi).

TELEGRAM_BOT_TOKEN   bot tokeni (majburiy)
ALLOWED_CHAT_IDS     oq ro'yxat: "111,222". Bo'sh — hech kimga javob yo'q; "*" — hammaga ochiq
DAFTAR_DATA_DIR      ma'lumotlar papkasi (standart: loyihadagi data/)
TELEGRAM_API_BASE    boshqa Bot API serveri (ixtiyoriy)
MINI_APP_URL         Studio Mini App manzili (HTTPS, ixtiyoriy)
GEMINI_API_KEY       Gemini AI API kaliti (topshiriq tahlili uchun, ixtiyoriy)
GEMINI_MODEL         Gemini modeli (standart: gemini-2.5-flash)
MOODLE_DEFAULT_URL   Moodle manzili (standart: https://masofaviy.tstu.uz)
MOODLE_SECRET_KEY    Moodle parollarini saqlash uchun kalit (ixtiyoriy)
MOODLE_SYNC_MINUTES  Avtonom tekshiruv oralig'i daqiqalarda (standart: 60; 0 — o'chiq)
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from daftar import ROOT


@dataclass(frozen=True)
class Access:
    """Kim botdan foydalana oladi. Yopiq holat standart: ro'yxat bo'sh bo'lsa — hech kim."""

    ids: frozenset[int] = frozenset()
    open_to_all: bool = False

    @classmethod
    def parse(cls, raw: str) -> Access:
        parts = [p for p in re.split(r"[\s,;]+", raw.strip()) if p]
        ids = frozenset(int(p) for p in parts if re.fullmatch(r"-?\d+", p))
        return cls(ids=ids, open_to_all="*" in parts)

    def allows(self, *chat_ids: int | None) -> bool:
        """Hamma berilgan ID (chat va yuboruvchi) ro'yxatda bo'lishi shart."""
        if self.open_to_all:
            return True
        return bool(chat_ids) and all(cid is not None and cid in self.ids for cid in chat_ids)

    def describe(self) -> str:
        if self.open_to_all:
            return "🔓 Bot hamma uchun ochiq (ALLOWED_CHAT_IDS=*)."
        if not self.ids:
            return "🔒 ALLOWED_CHAT_IDS bo'sh — bot hech kimga javob bermaydi."
        return f"🔒 Yopiq bot: faqat {', '.join(map(str, sorted(self.ids)))} ga javob beradi."


@dataclass(frozen=True)
class Config:
    token: str
    access: Access
    data_dir: Path
    api_base: str | None = None
    mini_app_url: str | None = None
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    moodle_default_url: str = "https://masofaviy.tstu.uz"
    moodle_secret_key: str = ""
    moodle_sync_minutes: int = 60
    extra: dict[str, str] = field(default_factory=dict)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "daftar.sqlite3"

    @property
    def moodle_files_dir(self) -> Path:
        return self.data_dir / "moodle"


def read_env_file(path: Path) -> dict[str, str]:
    """`KEY=qiymat` qatorlari; izoh (#) va bo'sh qatorlar o'tkazib yuboriladi."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text("utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def load(env: dict[str, str] | None = None, env_file: Path | None = None) -> Config:
    """Sozlamalarni o'qiydi: avval `.env` fayli, ustidan haqiqiy muhit o'zgaruvchilari."""
    values = read_env_file(env_file if env_file is not None else ROOT / ".env")
    values.update(env if env is not None else os.environ)
    token = values.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN berilmagan (.env yoki muhit o'zgaruvchisi).")
    data_dir = Path(values.get("DAFTAR_DATA_DIR") or ROOT / "data")
    mini_app = (values.get("MINI_APP_URL") or "").strip().rstrip("/") or None
    if mini_app and not mini_app.startswith("https://"):
        mini_app = None
    try:
        sync_minutes = max(0, int((values.get("MOODLE_SYNC_MINUTES") or "60").strip()))
    except ValueError:
        sync_minutes = 60
    moodle_url = (values.get("MOODLE_DEFAULT_URL") or "https://masofaviy.tstu.uz").strip().rstrip("/")
    return Config(
        token=token,
        access=Access.parse(values.get("ALLOWED_CHAT_IDS", "")),
        data_dir=data_dir,
        api_base=(values.get("TELEGRAM_API_BASE") or "").strip().rstrip("/") or None,
        mini_app_url=mini_app,
        gemini_api_key=(values.get("GEMINI_API_KEY") or "").strip() or None,
        gemini_model=(values.get("GEMINI_MODEL") or "gemini-2.5-flash").strip() or "gemini-2.5-flash",
        moodle_default_url=moodle_url or "https://masofaviy.tstu.uz",
        moodle_secret_key=(values.get("MOODLE_SECRET_KEY") or "").strip(),
        moodle_sync_minutes=sync_minutes,
    )
