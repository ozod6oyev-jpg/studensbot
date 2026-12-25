"""Varaq geometriyasi va qog'ozni chizish (chiziqlar, kataklar, qizil chegara).

Hammasi vektor chiziladi — PNG ham, PDF ham bir xil kod bilan.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import skia

from daftar.engine.style import PAGE_SIZES, NotebookStyle, PageFormat, Paper

PAPER_RGB = (255, 255, 255)


@dataclass(frozen=True)
class Geometry:
    """Bitta varaq formatining o'lchamlari (hammasi varaq pikselida)."""

    width: int
    height: int
    rule_top: int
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
    # Ikkala tomonda matn kengligi teng — qatorlarga bo'linish bir xil qoladi.
    text_width = max(80.0, min(text_right - text_left, verso_text_right - verso_text_left))

    usable = max(style.line_gap, height - rule_top - bottom_margin)
    return Geometry(
        width=width,
        height=height,
        rule_top=rule_top,
        line_gap=style.line_gap,
        margin_left=margin_left,
        first_baseline=rule_top + style.line_gap - round(3 * k),
        text_left=text_left,
        verso_text_left=verso_text_left,
        text_width=text_width,
        lines_per_page=max(1, math.floor(usable / style.line_gap)),
    )


def _color(rgb: tuple[int, int, int], alpha: float) -> int:
    return skia.Color(rgb[0], rgb[1], rgb[2], max(0, min(255, round(alpha * 255))))


def paint_paper(canvas: skia.Canvas, geo: Geometry, style: NotebookStyle, verso: bool) -> None:
    """Qog'oz: oq fon, yo'l-yo'l chiziqlar yoki kataklar, qizil chegara."""
    tones = style.tones
    canvas.clear(skia.Color(*tones.paper))
    paint = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style)

    if style.paper == Paper.LINED:
        paint.setColor(_color(tones.rule, 0.7 * tones.strength))
        paint.setStrokeWidth(1.9)
        y = geo.rule_top % geo.line_gap
        while y < geo.height:
            canvas.drawLine(0, y, geo.width, y, paint)
            y += geo.line_gap

    elif style.paper == Paper.GRID:
        cell = style.grid_cell
        paint.setColor(_color(tones.grid, 0.42 * tones.strength))
        paint.setStrokeWidth(1.0)
        # To'r matn boshiga va birinchi asosiy chiziqqa bog'lanadi: raqamlar kataklarga tushadi.
        x0 = geo.text_left_for(verso) % cell
        y0 = geo.first_baseline % cell
        x = x0
        while x < geo.width:
            canvas.drawLine(x, 0, x, geo.height, paint)
            x += cell
        y = y0
        while y < geo.height:
            canvas.drawLine(0, y, geo.width, y, paint)
            y += cell

    if style.margin_line and style.paper != Paper.PLAIN:
        x = geo.margin_left if verso else geo.width - 1 - geo.margin_left
        paint.setColor(_color(tones.margin, 0.62))
        paint.setStrokeWidth(1.6)
        canvas.drawLine(x, 0, x, geo.height, paint)
