"""Varaq geometriyasi va qog'ozni chizish (chiziqlar, kataklar, qizil chegara).

Hammasi vektor chiziladi — PNG ham, PDF ham bir xil kod bilan.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import skia

from daftar.engine.style import PAGE_SIZES, RULE_COUNT, RULE_TOP, NotebookStyle, PageFormat, Paper

PAPER_RGB = (255, 255, 255)


@dataclass(frozen=True)
class Geometry:
    """Bitta varaq formatining o'lchamlari (hammasi varaq pikselida)."""

    width: int
    height: int
    rule_top: float
    """Birinchi chiziqning y koordinatasi."""
    line_gap: float
    margin_left: int
    """Qizil chegaraning chetdan masofasi."""
    first_baseline: float
    text_left: float
    """Old tomonda matn boshlanadigan x (buklama yonidan)."""
    verso_text_left: float
    """Orqa tomonda matn boshlanadigan x (chegaradan keyin)."""
    text_width: float
    lines_per_page: int

    def baseline(self, line_index: int) -> float:
        return self.first_baseline + line_index * self.line_gap

    def text_left_for(self, verso: bool) -> float:
        return self.verso_text_left if verso else self.text_left


@dataclass(frozen=True)
class Ruling:
    """Betga bosilgan chiziqlar (varaq pikselida)."""

    rows: tuple[float, ...] = ()
    columns: tuple[float, ...] = ()
    margin: float | None = None
    """Qizil chegaraning x koordinatasi."""


def geometry(style: NotebookStyle) -> Geometry:
    width, height = PAGE_SIZES.get(style.page_format, PAGE_SIZES[PageFormat.A4])
    k = width / 1240
    rule_top = round(92 * k)
    margin_left = round(style.margin_left * k)
    edge_gap = round(56 * k)
    margin_gap = round(20 * k)
    bottom_margin = round(72 * k)

    # Qizil chegara doim tashqi chetda: ochiq daftarda chap betda chapda, o'ng betda o'ngda.
    text_left = edge_gap
    text_right = width - margin_left - margin_gap
    verso_text_left = margin_left + margin_gap
    verso_text_right = width - edge_gap
    if style.paper == Paper.GRID:
        # Kataklar buklamadan uzilmay o'tadi: orqa betning to'ri old betnikini davom ettiradi.
        cell = style.grid_cell
        beyond_fold = width - (cell - text_left % cell)
        verso_text_left += (beyond_fold - verso_text_left + 4) % cell - 4
        verso_text_right = max(verso_text_right, verso_text_left + text_right - text_left)
    # Ikkala tomonda matn kengligi teng — qatorlarga bo'linish bir xil qoladi.
    text_width = max(80.0, min(text_right - text_left, verso_text_right - verso_text_left))

    gap = style.row_gap
    if style.school_ruled:
        # Yozuv eng birinchi chiziqdan boshlanadi: tepasida keng hoshiya bor.
        rule_top, first_rule, rows = RULE_TOP, RULE_TOP, RULE_COUNT
    else:
        first_rule = rule_top + gap
        rows = max(1, math.floor(max(gap, height - rule_top - bottom_margin) / gap))
    return Geometry(
        width=width,
        height=height,
        rule_top=rule_top,
        line_gap=gap,
        margin_left=margin_left,
        first_baseline=first_rule - round(3 * k),
        text_left=text_left,
        verso_text_left=verso_text_left,
        text_width=text_width,
        lines_per_page=rows,
    )


def ruling(geo: Geometry, style: NotebookStyle, verso: bool) -> Ruling:
    """Chiziqlar qayerdan o'tadi — bet ham, uning ostidagi varaqlarning cheti ham shundan chiziladi."""
    rows: list[float] = []
    columns: list[float] = []
    if style.school_ruled:
        rows = [geo.rule_top + i * geo.line_gap for i in range(geo.lines_per_page)]
    elif style.paper == Paper.LINED:
        rows = _series(geo.rule_top % geo.line_gap, geo.line_gap, geo.height)
    elif style.paper == Paper.GRID:
        # To'r matn boshiga va birinchi asosiy chiziqqa bog'lanadi: raqamlar kataklarga tushadi.
        cell = style.grid_cell
        columns = _series(geo.text_left_for(verso) % cell, cell, geo.width)
        rows = _series(geo.first_baseline % cell, cell, geo.height)
    margin = None
    if style.margin_line and style.paper != Paper.PLAIN:
        margin = float(geo.margin_left if verso else geo.width - 1 - geo.margin_left)
    return Ruling(tuple(rows), tuple(columns), margin)


def _series(start: float, step: float, end: float) -> list[float]:
    return [start + i * step for i in range(max(0, math.ceil((end - start) / step)))]


def _color(rgb: tuple[int, int, int], alpha: float) -> int:
    return skia.Color(rgb[0], rgb[1], rgb[2], max(0, min(255, round(alpha * 255))))


def paint_paper(canvas: skia.Canvas, geo: Geometry, style: NotebookStyle, verso: bool) -> None:
    """Qog'oz: oq fon, yo'l-yo'l chiziqlar yoki kataklar, qizil chegara."""
    tones = style.tones
    canvas.clear(skia.Color(*tones.paper))
    paint = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style)

    lines = ruling(geo, style, verso)
    if style.paper == Paper.LINED:
        paint.setColor(_color(tones.rule, 0.7 * tones.strength))
        paint.setStrokeWidth(1.9)
    else:
        paint.setColor(_color(tones.grid, 0.42 * tones.strength))
        paint.setStrokeWidth(1.0)
    for x in lines.columns:
        canvas.drawLine(x, 0, x, geo.height, paint)
    for y in lines.rows:
        canvas.drawLine(0, y, geo.width, y, paint)
    if lines.margin is not None:
        paint.setColor(_color(tones.margin, 0.62))
        paint.setStrokeWidth(1.6)
        canvas.drawLine(lines.margin, 0, lines.margin, geo.height, paint)
