"""Qo'lyozma shriftlari: kutubxona ro'yxati, yuklash, shakllantirish (HarfBuzz) va belgi konturlari (Skia).

HarfBuzz so'zni shriftning o'z qoidalari bilan shakllantiradi: kerning, ligaturalar
va kontekstli muqobillar (`calt`) — yozma shriftlarda harflar to'g'ri ulanadi.
Skia esa belgi raqamidan (glyph id) vektor konturni beradi.
"""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass
from functools import cache, cached_property, lru_cache
from pathlib import Path

import skia
import uharfbuzz as hb

from daftar import FONT_DIR
from daftar.engine.hand import Outlines, read_outlines, reshaped
from daftar.engine.style import PersonalStyle

_DATA = Path(__file__).with_name("data") / "fonts.json"


@dataclass(frozen=True)
class FontEntry:
    id: str
    label: str
    family: str
    file: str
    category: str
    cyrillic: bool
    latin: bool
    math_score: int
    size_scale: float
    """x-balandligi kichik shriftlar kattaroq chiziladi (hamma shrift bir xil ko'rinsin)."""
    ink_density: float
    """"n" harfi yuzasi (em²): 0.028 dan kichik bo'lsa shtrix juda ingichka."""
    license: str
    nib: float = 0.0
    """Shtrix qalinligi (em); 0 — o'lchanmagan. Qo'shimcha belgilar va kasr chizig'i shunga moslanadi."""


CATEGORIES: dict[str, tuple[str, str]] = {
    "ozbek": ("O'zbek qo'l yozuvi", "Maktab husnixati va o'quvchi yozuvi — oʻ, gʻ bilan"),
    "erkin": ("Erkin qo'lyozma", "Tez, bemalol yozilgan — kundalik daftar uslubi"),
    "ozoda": ("Ozoda yozuv", "Tekis va o'qishga qulay — nazorat ishi, diktant"),
    "bosma": ("Bosma (pechat) uslub", "Harflar alohida-alohida — kichik sinflar uchun"),
    "kursiv": ("Kitobiy kursiv", "Qiyalik bilan bog'langan chiroyli yozuv"),
    "brus": ("Mo'yqalam va bo'r", "Qalin, ta'sirchan shtrixlar — sarlavha va e'lon"),
    "bolalar": ("Bolalar yozuvi", "Yumaloq, quvnoq harflar — boshlang'ich sinf"),
}


def _load_library() -> tuple[str, dict[str, FontEntry]]:
    raw = json.loads(_DATA.read_text("utf-8"))
    entries = {
        item["id"]: FontEntry(
            id=item["id"],
            label=item["label"],
            family=item["family"],
            file=item["file"],
            category=item["category"],
            cyrillic=item["cyrillic"],
            latin=item["latin"],
            math_score=item["mathScore"],
            size_scale=item["sizeScale"],
            ink_density=item["inkDensity"],
            license=item["license"],
            nib=item.get("nib", 0.0),
        )
        for item in raw["fonts"]
    }
    return raw["fallback"], entries


FALLBACK_FONT_ID, LIBRARY = _load_library()

GREEK_FONT_ID = "mansalva"
"""Yunon harflari (α, β, π, Δ…) to'liq bor qo'lyozma shrift — formulalarda zaxira sifatida."""


PRINT_FONT_ID = "husnixat"
"""Bosma bosh harflari bor shrift: ulangan yozuvda ham A, B, AB, ABC kabi nomlar bosmada yoziladi."""
_PRINT_BASE = 0xE000


def print_form(ch: str) -> str:
    """Lotin bosh harfining bosma shakli (`PRINT_FONT_ID` shriftidagi maxsus kod)."""
    return chr(_PRINT_BASE + ord(ch)) if "A" <= ch <= "Z" else ch


def is_print_form(ch: str) -> bool:
    return _PRINT_BASE + ord("A") <= ord(ch) <= _PRINT_BASE + ord("Z")


def is_greek(ch: str) -> bool:
    return "\u0370" <= ch <= "\u03ff"


@dataclass(frozen=True)
class ShapedGlyph:
    gid: int
    x: float
    """So'z boshidan siljish (em)."""
    y: float
    """Asosiy chiziqdan siljish (em, yuqoriga musbat — HarfBuzz qoidasi)."""
    advance: float
    """Keyingi belgigacha masofa (em)."""
    cluster: int
    """Matndagi belgi tartib raqami (qaysi harfdan kelib chiqqani)."""


class Font:
    """Bitta yuklangan shrift: shakllantirish va konturlar keshlanadi."""

    def __init__(self, font_id: str, data: bytes, erode: float = 0.0) -> None:
        self.id = font_id
        self.data = data
        self.erode = erode
        """Shtrixni har tomondan shuncha (em) ingichkalashtirish — qalin shriftni boshqalarga moslash."""
        self.entry = LIBRARY.get(font_id)
        self._hb_face = hb.Face(hb.Blob(data))
        self._hb_font = hb.Font(self._hb_face)
        self.upem = self._hb_face.upem
        typeface = skia.Typeface.MakeFromData(skia.Data.MakeWithCopy(data))
        if typeface is None:
            raise ValueError(f"{font_id}: shrift fayli o'qilmadi")
        self.typeface = typeface
        self._sized: dict[float, skia.Font] = {}
        self._blobs: dict[tuple[int, float], skia.TextBlob] = {}
        self._sk_font = skia.Font(typeface, float(self.upem))
        self._sk_font.setHinting(skia.FontHinting.kNone)
        self._sk_font.setSubpixel(True)
        self._sk_font.setLinearMetrics(True)
        self._paths: dict[int, skia.Path | None] = {}
        self._codepoints: set[int] = set(self._hb_face.unicodes)

    def __repr__(self) -> str:
        return f"Font({self.id!r})"

    @property
    def size_scale(self) -> float:
        return self.entry.size_scale if self.entry else 1.0

    @property
    def nib(self) -> float:
        return self.entry.nib if self.entry else 0.0

    @property
    def thin(self) -> bool:
        """Juda ingichka shtrixli shrift — chizishda biroz qalinlashtiriladi."""
        return (self.entry.ink_density if self.entry else 0.1) < 0.028

    @cached_property
    def letters(self) -> frozenset[int]:
        """Harf va raqam belgilari (ligatura va kontekstli muqobillari bilan) — tinish belgilari va amallarsiz."""
        nominal = {code: self._hb_font.get_nominal_glyph(code) for code in self._codepoints}
        signs = {
            gid for code, gid in nominal.items() if not (chr(code).isalnum() or is_print_form(chr(code)))
        }
        return frozenset(set(range(self._hb_face.glyph_count)) - signs)

    def has(self, ch: str) -> bool:
        return ord(ch) in self._codepoints

    def shape(self, text: str, literal: bool = False) -> list[ShapedGlyph]:
        """Matnni shakllantiradi: kerning, ligatura va kontekstli muqobillar qo'llanadi.

        `literal` — apostrof harfga qo'shilmaydi (inglizcha «dog's», «o'clock»)."""
        buffer = hb.Buffer()
        buffer.add_str(text)
        buffer.guess_segment_properties()
        features = {"kern": True, "liga": True, "calt": True}
        if literal:
            features["ccmp"] = False
        hb.shape(self._hb_font, buffer, features)
        scale = 1.0 / self.upem
        glyphs: list[ShapedGlyph] = []
        cursor = 0.0
        for info, pos in zip(buffer.glyph_infos, buffer.glyph_positions, strict=True):
            at = info.cluster
            if glyphs and text[at] in "'’" and at and text[at - 1].isupper():
                # Bosh harfning yuqori ilmog'i apostrofni yopib qo'ymasin («I'm»).
                before = glyphs[-1]
                hook = before.x * self.upem + self._bounds(before.gid).right() + 0.03 * self.upem
                gap = max(0.0, hook - cursor - self._bounds(info.codepoint).left())
            else:
                gap = 0.0
            glyphs.append(
                ShapedGlyph(
                    gid=info.codepoint,
                    x=(cursor + gap + pos.x_offset) * scale,
                    y=pos.y_offset * scale,
                    advance=(gap + pos.x_advance) * scale,
                    cluster=info.cluster,
                )
            )
            cursor += gap + pos.x_advance
        return glyphs

    def _bounds(self, gid: int) -> skia.Rect:
        """Belgi chegarasi (shrift birligida)."""
        return self._sk_font.getBounds([gid])[0]

    def advance(self, text: str) -> float:
        """Matn kengligi (em)."""
        return sum(glyph.advance for glyph in self.shape(text))

    def blob(self, gid: int, size: float) -> skia.TextBlob:
        """Bitta belgi matn sifatida (PDF da shrift bir marta joylanadi, belgi — havola)."""
        size = round(size, 2)
        key = (gid, size)
        blob = self._blobs.get(key)
        if blob is None:
            font = self._sized.get(size)
            if font is None:
                font = skia.Font(self.typeface, size)
                font.setHinting(skia.FontHinting.kNone)
                font.setSubpixel(True)
                font.setLinearMetrics(True)
                font.setEdging(skia.Font.Edging.kAntiAlias)
                self._sized[size] = font
            blob = skia.TextBlob.MakeFromText(struct.pack("<H", gid), font, skia.TextEncoding.kGlyphID)
            self._blobs[key] = blob
        return blob

    def path(self, gid: int) -> skia.Path | None:
        """Belgi konturi em birligida: asosiy chiziq y=0, y pastga musbat (Skia qoidasi)."""
        if gid in self._paths:
            return self._paths[gid]
        raw = self._sk_font.getPath(gid)
        result: skia.Path | None = None
        if raw is not None and not raw.isEmpty():
            result = skia.Path(raw)
            result.transform(skia.Matrix.Scale(1.0 / self.upem, 1.0 / self.upem))
            if self.erode > 0:
                result = _eroded(result, self.erode)
        self._paths[gid] = result
        return result


def _eroded(path: skia.Path, amount: float) -> skia.Path:
    """Konturni ichkariga `amount` (em) ga toraytiradi: chegara chizig'i shakldan ayiriladi."""
    outline = skia.Path()
    stroke = skia.Paint(Style=skia.Paint.kStroke_Style, StrokeWidth=amount * 2)
    stroke.setStrokeJoin(skia.Paint.kRound_Join)
    if not stroke.getFillPath(path, outline):
        return path
    thinner = skia.Op(path, outline, skia.PathOp.kDifference_PathOp)
    return thinner if thinner is not None and not thinner.isEmpty() else path


def font_path(entry: FontEntry) -> Path:
    return FONT_DIR / entry.file


@cache
def load_font(font_id: str) -> Font:
    """Kutubxonadagi shriftni yuklaydi (natija keshlanadi)."""
    entry = LIBRARY.get(font_id)
    if entry is None:
        raise KeyError(f"Shrift topilmadi: {font_id}")
    return Font(font_id, font_path(entry).read_bytes())


@cache
def _outlines(font_id: str) -> Outlines | None:
    return read_outlines(load_font(font_id).data)


@lru_cache(64)
def hand_font(font_id: str, hand: PersonalStyle | None) -> Font:
    """Shu qo'lda yozilgan shrift: harflar o'sha, shakli va qalinligi ozgina o'zgacha."""
    font = load_font(font_id)
    outlines = _outlines(font_id) if hand is not None and hand.forms else None
    if hand is None or outlines is None:
        return font
    x_height = -font.path(font.shape("x")[0].gid).computeTightBounds().top() if font.has("x") else 0.45
    return Font(font_id, reshaped(outlines, hand, font.letters, x_height, font.nib or 0.05))


@cache
def greek_font() -> Font:
    """Formulalardagi yunon harflari uchun zaxira shrift (qalin shtrixi boshqalarga moslab ingichkalashtirilgan)."""
    entry = LIBRARY[GREEK_FONT_ID]
    return Font(GREEK_FONT_ID, font_path(entry).read_bytes(), erode=0.022)


def resolve_font(font_id: str, hand: PersonalStyle | None = None) -> tuple[Font, Font | None, list[str]]:
    """Asosiy shrift va zaxira shrift (yetishmagan belgilar uchun) + ogohlantirishlar."""
    warnings: list[str] = []
    try:
        primary = load_font(font_id)
    except (KeyError, OSError, ValueError):
        primary = load_font(FALLBACK_FONT_ID)
        warnings.append(f'"{font_id}" shrifti topilmadi — {FALLBACK_FONT_ID} ishlatildi.')
    secondary = None if primary.id == FALLBACK_FONT_ID else load_font(FALLBACK_FONT_ID)
    if hand is not None:
        primary = hand_font(primary.id, hand)
        secondary = secondary and hand_font(secondary.id, hand)
    return primary, secondary, warnings
