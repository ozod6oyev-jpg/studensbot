"""Shriftlar ko'rgazmasi: bir sahifadagi shriftlar namunasi bitta rasmda (tanlash uchun)."""

from __future__ import annotations

import skia

from daftar.engine import NotebookStyle, PageFormat, Paper, render_notebook
from daftar.engine.fonts import CATEGORIES, LIBRARY

PAGE_SIZE = 8
SAMPLE = "Salom, daftar! Oʻzbekiston 2026"
ENGLISH_FONTS = (
    "architectsdaughter", "patrickhand", "indieflower", "caveat",
    "nothingyoucoulddo", "gloriahallelujah", "kalam", "neucha",
)  # fmt: skip
"""Ingliz tili daftari uchun: harflari ulanmagan, bosmaga yaqin qo'l yozuvlari."""
ENGLISH_SAMPLE = "I've been learning English for 11 years."
_SAMPLE_SIZE = 40.0
_LABEL = 40
_ROW = 84
"""Namuna qatori: asosiy chiziqdan 62 px yuqori va 22 px past."""
_WIDTH = 900
_LEFT = 25


def font_pages() -> list[list[str]]:
    ids = list(LIBRARY)
    return [ids[i : i + PAGE_SIZE] for i in range(0, len(ids), PAGE_SIZE)]


def gallery_png(page: int, ink: str = "blue") -> bytes:
    """`page`-sahifadagi shriftlar: raqam, nom va shu shriftda yozilgan namuna qatori."""
    return _samples(font_pages()[page], page * PAGE_SIZE, SAMPLE, ink)


def english_gallery_png(ink: str = "blue") -> bytes:
    return _samples(list(ENGLISH_FONTS), 0, ENGLISH_SAMPLE, ink)


def _samples(ids: list[str], first: int, sample: str, ink: str) -> bytes:
    height = len(ids) * (_ROW + _LABEL)
    surface = skia.Surface(_WIDTH, height)
    canvas = surface.getCanvas()
    canvas.clear(skia.ColorWHITE)
    label_font = skia.Font(skia.Typeface("DejaVu Sans"), 22)
    label_paint = skia.Paint(AntiAlias=True, Color=skia.Color(60, 64, 80))
    for i, font_id in enumerate(ids):
        top = i * (_ROW + _LABEL)
        entry = LIBRARY[font_id]
        category = CATEGORIES.get(entry.category, (entry.category, ""))[0]
        canvas.drawString(
            f"{first + i + 1}. {entry.family} — {category}", 16, top + 32, label_font, label_paint
        )
        style = NotebookStyle(
            paper=Paper.LINED,
            page_format=PageFormat.STRIP,
            font=font_id,
            ink=ink,
            margin_line=False,
            font_size=_SAMPLE_SIZE,
        )
        result = render_notebook(sample, style)
        baseline = result.layout.geometry.first_baseline
        canvas.drawImageRect(
            result.pages[0].image,
            skia.Rect.MakeXYWH(_LEFT, baseline - 62, _WIDTH - _LEFT, _ROW),
            skia.Rect.MakeXYWH(16, top + _LABEL, _WIDTH - _LEFT, _ROW),
            skia.SamplingOptions(skia.FilterMode.kLinear),
        )
    return bytes(surface.makeImageSnapshot().encodeToData(skia.EncodedImageFormat.kPNG, 100))
