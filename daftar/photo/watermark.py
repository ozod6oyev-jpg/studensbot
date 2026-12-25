"""Telefon kamerasi suratning pastki chap burchagiga qo'yadigan yozuv (logotipsiz)."""

from __future__ import annotations

import skia

from daftar import ROOT

SECOND_LINE = {
    "redmi": "AI TRIPLE CAMERA",
    "poco": "AI TRIPLE CAMERA",
    "honor": "AI CAMERA",
    "realme": "AI Camera",
    "tecno": "AI CAMERA",
}


def _font(size: float, bold: bool = False) -> skia.Font:
    style = skia.FontStyle.Bold() if bold else skia.FontStyle.Normal()
    face = skia.Typeface("DejaVu Sans Condensed", style)
    if "DejaVu" not in face.getFamilyName():
        face = skia.Typeface.MakeFromFile(str(ROOT / "assets" / "fonts" / "marmelad.ttf")) or face
    font = skia.Font(face, size)
    font.setSubpixel(True)
    return font


def draw_watermark(canvas: skia.Canvas, width: int, height: int, brand: str, model: str) -> None:
    unit = min(width, height) / 100
    x, bottom = 3.4 * unit, height - 3.6 * unit
    shadow = skia.Paint(AntiAlias=True, Color=skia.Color(0, 0, 0, 70))
    shadow.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 0.35 * unit))
    white = skia.Paint(AntiAlias=True, Color=skia.Color(255, 255, 255, 238))

    def write(text: str, left: float, y: float, font: skia.Font) -> None:
        canvas.drawString(text, left, y, font, shadow)
        canvas.drawString(text, left, y, font, white)

    if brand == "galaxy":
        write(model, x, bottom, _font(2.9 * unit, bold=True))
        return
    if brand in ("redmi", "poco"):
        # Ikki halqa — kamera belgisi.
        ring = skia.Paint(white)
        ring.setStyle(skia.Paint.kStroke_Style)
        ring.setStrokeWidth(0.32 * unit)
        for cx in (1.5, 4.6):
            canvas.drawCircle(x + cx * unit, bottom - 1.75 * unit, 1.3 * unit, ring)
        x += 7.4 * unit
    title = model if brand in ("realme",) else f"SHOT ON {model}"
    write(title, x, bottom - 2.3 * unit, _font(2.1 * unit, bold=True))
    write(SECOND_LINE[brand], x, bottom, _font(1.75 * unit))
