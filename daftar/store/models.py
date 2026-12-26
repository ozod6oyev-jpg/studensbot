"""Saqlanadigan ma'lumotlar: chat sozlamalari, daftar, bet va tahrir amali."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field, fields
from typing import Any

from daftar.engine.fonts import LIBRARY
from daftar.engine.style import INKS, RANGES, Paper
from daftar.photo.look import LIGHTS

SHEET_CHOICES = (12, 36, 48, 96)
TITLE_MAX = 40
MAX_EDIT_HISTORY = 10
"""Har daftar uchun nechta amalni orqaga qaytarish mumkin."""


def _clamp(value: Any, key: str, default: float) -> float:
    low, high = RANGES[key]
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return min(high, max(low, number))


@dataclass
class Prefs:
    """Chatning yozuv sozlamalari (yangi yozuvlar shu bilan yoziladi)."""

    ink: str = "blue"
    font: str = "husnixat"
    english_font: str = "architectsdaughter"
    """Ingliz tili daftarining shrifti: harflari ulanmagan, bosmaga yaqin."""
    font_size: float = 34.0
    line_gap: float = 56.0
    margin_left: float = 120.0
    wobble: float = 0.55
    math: bool = True
    seed: int = 7
    send_as: str = "photo"
    """photo — rasm (siqilgan), file — fayl (asl sifat)."""
    drawing: str = "pencil"
    """Jadval va shakllar: pencil | pen."""
    view: str = "photo"
    """photo — ochiq daftar surati, scan — tekis toza varaq."""
    light: str = "auto"

    def to_json(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_json(cls, raw: dict[str, Any] | None) -> Prefs:
        """Noto'g'ri yoki eskirgan qiymatlar standart qiymat bilan almashtiriladi."""
        raw = raw or {}
        base = cls()
        return cls(
            ink=raw.get("ink") if raw.get("ink") in INKS else base.ink,
            font=raw.get("font") if raw.get("font") in LIBRARY else base.font,
            english_font=raw.get("english_font") if raw.get("english_font") in LIBRARY else base.english_font,
            font_size=_clamp(raw.get("font_size", base.font_size), "font_size", base.font_size),
            line_gap=_clamp(raw.get("line_gap", base.line_gap), "line_gap", base.line_gap),
            margin_left=_clamp(raw.get("margin_left", base.margin_left), "margin_left", base.margin_left),
            wobble=_clamp(raw.get("wobble", base.wobble), "wobble", base.wobble),
            math=bool(raw.get("math", base.math)),
            seed=int(raw.get("seed", base.seed)) & 0x7FFFFFFF,
            send_as=raw.get("send_as") if raw.get("send_as") in ("photo", "file") else base.send_as,
            drawing=raw.get("drawing") if raw.get("drawing") in ("pencil", "pen") else base.drawing,
            view=raw.get("view") if raw.get("view") in ("photo", "scan") else base.view,
            light=raw.get("light") if raw.get("light") in LIGHTS else base.light,
        )


SIDE_STYLE_KEYS = (
    "ink", "font", "english_font", "font_size", "line_gap", "margin_left", "wobble", "math", "seed", "drawing",
)  # fmt: skip
"""Bet yozilgan paytdagi uslubdan saqlanadigan qismi (qog'oz — daftarniki, tomon — bet raqamidan)."""


def side_style(prefs: Prefs) -> dict[str, Any]:
    data = prefs.to_json()
    return {key: data[key] for key in SIDE_STYLE_KEYS}


@dataclass
class Side:
    idx: int
    """0 dan: juft — old tomon (ochiq daftarda o'ng bet), toq — orqa tomon (chap bet)."""
    text: str
    style: dict[str, Any] | None
    """Bet yozilgan paytdagi uslub: keyin sozlama o'zgarsa ham bet aynan shunday chiziladi."""
    created_at: float

    @property
    def empty(self) -> bool:
        return not self.text.strip()


@dataclass
class Notebook:
    id: str
    chat_id: int
    title: str
    sheets: int
    paper: Paper
    created_at: float
    sides: list[Side] = field(default_factory=list)
    used: int = 0
    """Band betlar soni (ro'yxatda betlar yuklanmaganda ham ma'lum)."""

    @property
    def capacity(self) -> int:
        return self.sheets * 2


@dataclass
class SideChange:
    idx: int
    text: str
    style: dict[str, Any] | None


@dataclass
class Edit:
    """Tahrir amali: o'zgargan betlarning OLDINGI holati (orqaga qaytarish uchun)."""

    id: int
    at: float
    label: str
    before: list[SideChange]
    added_sides: int


def clean_title(value: str) -> str | None:
    title = re.sub(r"\s+", " ", value).strip()[:TITLE_MAX].strip()
    return title or None


def known_fields(cls: type, raw: dict[str, Any]) -> dict[str, Any]:
    names = {f.name for f in fields(cls)}
    return {k: v for k, v in raw.items() if k in names}


@dataclass
class MoodleProfile:
    """Foydalanuvchining Moodle profili (har bir Telegram chat uchun alohida)."""

    chat_id: int
    base_url: str
    username: str
    secret: str = ""
    """Shifrlangan/kodlangan parol (chatga hech qachon qaytarilmaydi)."""
    ws_token: str = ""
    subject_filter: str = "matematika"
    enabled: bool = True
    last_sync_at: float | None = None
    last_error: str | None = None
    updated_at: float = 0.0
    full_name: str = ""


@dataclass
class MoodleCourse:
    """Moodle kursi va unga bog'langan alohida 96 varaqli daftar."""

    chat_id: int
    moodle_course_id: int
    fullname: str
    shortname: str = ""
    url: str = ""
    notebook_id: str | None = None
    updated_at: float = 0.0


@dataclass
class MoodleAttachment:
    name: str
    url: str
    local_path: str | None = None
    mime_type: str = ""


@dataclass
class MoodleItem:
    """Kurs ichidagi topshiriq (assign), test (quiz) yoki resurs (resource)."""

    chat_id: int
    moodle_item_id: int
    moodle_course_id: int
    kind: str
    title: str
    url: str = ""
    description: str = ""
    opens_at: str | None = None
    closes_at: str | None = None
    status: str = "new"
    """Chatdagi holat: new (hali ochilmagan) | notified"""
    attachments: list[MoodleAttachment] = field(default_factory=list)
    ai_summary: str | None = None
    updated_at: float = 0.0
    site_status: str = ""
    """Saytdagi holat (`daftar.moodle.status`); bo'sh — hali yuklanmagan."""
    site_grade: str = ""
