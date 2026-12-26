"""Varaq uslubi: qog'oz, siyoh, shrift, geometriya va ularning tayyor qiymatlari.

Hamma o'lchamlar "varaq pikseli"da: A4 kengligi 1240 px = 210 mm (~5,9 px/mm).
Render paytida `scale` bilan kattalashtirish mumkin — joylashuv o'zgarmaydi.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import StrEnum


class Paper(StrEnum):
    LINED = "lined"
    """Yo'l-yo'l (chiziqli) daftar."""
    GRID = "grid"
    """Katak daftar."""
    PLAIN = "plain"
    """Chiziqsiz oq varaq."""


class Side(StrEnum):
    RECTO = "recto"
    """Old tomon — ochiq daftarda o'ng bet, qizil chegara o'ngda (tashqi chetda)."""
    VERSO = "verso"
    """Orqa tomon — ochiq daftarda chap bet, qizil chegara chapda (tashqi chetda)."""


class PageFormat(StrEnum):
    NOTEBOOK = "notebook"
    A4 = "a4"
    A5 = "a5"
    SQUARE = "square"
    STRIP = "strip"
    """Kichik namuna varaqasi (shrift galereyasi uchun)."""


@dataclass(frozen=True)
class Ink:
    id: str
    label: str
    hex: str

    @property
    def rgb(self) -> tuple[int, int, int]:
        value = int(self.hex.lstrip("#"), 16)
        return (value >> 16) & 255, (value >> 8) & 255, value & 255


INKS: dict[str, Ink] = {
    ink.id: ink
    for ink in (
        Ink("blue", "Ko'k ruchka", "#1B3E8F"),
        Ink("black", "Qora ruchka", "#1F1F26"),
        Ink("graphite", "Qalam", "#4B4B55"),
        Ink("green", "Yashil", "#1F6B4A"),
        Ink("red", "Qizil", "#B3253B"),
        Ink("purple", "Siyohrang", "#5B3A8E"),
        Ink("orange", "To'q sariq", "#C2571A"),
        Ink("pink", "Pushti", "#C2185B"),
        Ink("teal", "Havorang", "#0E7490"),
        Ink("brown", "Jigarrang", "#6B4226"),
    )
}

PAGE_SIZES: dict[PageFormat, tuple[int, int]] = {
    PageFormat.NOTEBOOK: (1004, 1211),  # maktab daftari, 170×205 mm
    PageFormat.A4: (1240, 1754),
    PageFormat.A5: (874, 1240),
    PageFormat.SQUARE: (1240, 1240),
    PageFormat.STRIP: (900, 240),
}

MM = PAGE_SIZES[PageFormat.NOTEBOOK][0] / 170
"""Maktab daftari betida 1 mm necha piksel."""
RULE_COUNT = 23
RULE_PITCH = 8 * MM
RULE_TOP = 16 * MM
"""Yo'l-yo'l maktab daftari (GOST 12063-89, 1-tur): 23 chiziq, orasi 8 mm, birinchisi
yuqoridan 16 mm da; pastda 13 mm qoladi (16 + 22·8 + 13 = 205 mm)."""

RANGES = {
    "font_size": (26.0, 52.0),
    "line_gap": (40.0, 80.0),
    "margin_left": (60.0, 180.0),
    "wobble": (0.0, 1.0),
}
"""Sozlanadigan qiymatlar oralig'i (bot va Mini App bir xil chegaradan foydalanadi)."""


@dataclass(frozen=True)
class PersonalStyle:
    """Yozuvchining qo'li: shrift o'sha, yozilishi o'ziga xos (qarang: `hand.py`)."""

    slant: float = 0.0
    """Qiyalik, gradus: musbat — o'ngga."""
    stretch: float = 1.0
    """Harf kengligi ko'paytiruvchisi."""
    weight: float = 1.0
    """Shtrix qalinligi ko'paytiruvchisi."""
    tracking: float = 1.0
    """Harflar orasidagi masofa ko'paytiruvchisi."""
    drift: float = 0.0
    """Qator asosining beqarorligi (px, 0–8)."""
    tint: tuple[int, int, int] = (0, 0, 0)
    """Siyoh rangining tayyor rangdan farqi — har ruchkaning siyohi sal boshqacha."""
    forms: tuple[int, int] | None = None
    """Harflar shakli shu urug'lardan (kishiniki, daftarniki); None — shriftdagidek."""


@dataclass(frozen=True)
class PaperTones:
    """Qog'oz va chiziqlar rangi — har daftarda o'zgacha bo'lishi mumkin."""

    paper: tuple[int, int, int] = (255, 255, 255)
    rule: tuple[int, int, int] = (152, 170, 200)
    grid: tuple[int, int, int] = (156, 180, 204)
    margin: tuple[int, int, int] = (214, 85, 106)
    strength: float = 1.0
    """Chiziqlar quyuqligi ko'paytiruvchisi."""


def _byte(value: int) -> int:
    return min(255, max(0, value))


@dataclass(frozen=True)
class NotebookStyle:
    paper: Paper = Paper.LINED
    ink: str = "blue"
    font: str = "caveat"
    font_size: float = 34.0
    line_gap: float = 56.0
    margin_left: float = 120.0
    margin_line: bool = True
    wobble: float = 0.55
    """Qo'lyozma "jonliligi": 0 — tekis, 1 — juda erkin."""
    seed: int = 7
    math: bool = True
    page_format: PageFormat = PageFormat.NOTEBOOK
    start_side: Side = Side.RECTO
    personal: PersonalStyle | None = field(default=None)
    drawing: str = "pencil"
    """Jadval va shakllar: pencil — oddiy qalamda, pen — yozuv ruchkasida."""
    tones: PaperTones = PaperTones()
    natural: bool = True
    """Chatda oddiy yozilgan matematika ham formula: `1/2`, `x >= 5`, `lim x->0` (`$...$` siz)."""
    lone_names: bool = True
    """Matndagi yakka bosh harf — nuqta nomi («A nuqta»). Ingliz tilida bu «I» yoki «A» so'zi."""

    def with_(self, **changes: object) -> NotebookStyle:
        return replace(self, **changes)  # type: ignore[arg-type]

    @property
    def ink_rgb(self) -> tuple[int, int, int]:
        rgb = (INKS.get(self.ink) or INKS["blue"]).rgb
        r, g, b = self.personal.tint if self.personal else (0, 0, 0)
        return _byte(rgb[0] + r), _byte(rgb[1] + g), _byte(rgb[2] + b)

    @property
    def page_size(self) -> tuple[int, int]:
        return PAGE_SIZES.get(self.page_format, PAGE_SIZES[PageFormat.A4])

    @property
    def school_ruled(self) -> bool:
        """Chiziqlari bosmaxonada chizilgan yo'l-yo'l daftar beti: oraliq sozlamaga bog'liq emas."""
        return self.paper == Paper.LINED and self.page_format == PageFormat.NOTEBOOK

    @property
    def row_gap(self) -> float:
        """Yozuv qatorlari orasidagi haqiqiy masofa (px)."""
        return RULE_PITCH if self.school_ruled else self.line_gap

    @property
    def grid_cell(self) -> float:
        """Katak o'lchami: qator oralig'ining yarmi — har yozuv qatori ikki katak."""
        return max(10.0, self.line_gap / 2)


def format_for_paper(paper: Paper) -> PageFormat:
    """Yo'l-yo'l va katak — daftar beti, toza qog'oz — A4."""
    return PageFormat.A4 if paper == Paper.PLAIN else PageFormat.NOTEBOOK
