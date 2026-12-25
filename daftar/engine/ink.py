"""Qalam: belgilarni varaqqa "qo'lda yozilgandek" chizadi.

Tebranish uch darajada qo'llanadi — haqiqiy qo'l yozuvidagidek:
  * qator  — asosiy chiziqdan siljish, ozgina qiyalik va sekin to'lqin;
  * so'z   — so'z butunicha ozgina buriladi/kattalashadi (harflar ulanishi buzilmaydi);
  * harf   — har harfning kichik siljishi va bosim (siyoh quyuqligi) farqi.
Yozma (ulangan) shriftlarda harf darajasidagi tebranish kamaytiriladi, aks holda
harflar orasidagi ulanish uziladi.

Siyoh `kDarken` rejimida chiziladi: ustma-ust tushgan shtrixlar qorayib ketmaydi,
qog'oz chizig'i esa siyoh ostidan tabiiy ko'rinadi.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import skia

from daftar.engine.fonts import Font
from daftar.engine.rng import Rng
from daftar.engine.style import INKS, NotebookStyle
from daftar.engine.symbols import SYMBOLS, Stroke

CONNECTED_CATEGORIES = frozenset({"kursiv", "ozbek"})
"""Harflari bir-biriga ulanadigan (yozma) shrift toifalari."""


@dataclass(frozen=True)
class WordFrame:
    """So'z darajasidagi tebranish: butun so'z uchun bitta."""

    dy: float
    angle: float
    """Radian."""
    scale: float
    strength: float
    cx: float
    """Burilish markazi."""
    cy: float


class Pen:
    def __init__(self, canvas: skia.Canvas, style: NotebookStyle, rng: Rng, text_left: float) -> None:
        self.canvas = canvas
        self.style = style
        self.rng = rng
        self.text_left = text_left
        personal = style.personal
        self.stretch = personal.stretch if personal else 1.0
        self.weight = personal.weight if personal else 1.0
        self.shear = math.tan(math.radians(personal.slant)) if personal else 0.0
        self.drift = personal.drift if personal else 0.0
        self.wobble = style.wobble
        self.jitter = style.wobble * style.font_size * 0.032
        self._ink = style.ink_rgb
        self._in_pencil = False
        self._line_offset = 0.0
        self._line_slope = 0.0
        self._wave_amp = 0.0
        self._wave_len = 400.0
        self._wave_phase = 0.0
        self._paints: dict[tuple[int, int], skia.Paint] = {}

    # ------------------------------------------------------------------ asbob

    @contextmanager
    def pencil(self, always: bool = False) -> Iterator[None]:
        """Shu blok ichida oddiy qalam ishlatiladi (`always` bo'lmasa — uslub ruxsat bergandagina)."""
        if self._in_pencil or (not always and self.style.drawing != "pencil"):
            yield
            return
        saved = self._ink, self._paints
        self._ink, self._paints, self._in_pencil = INKS["graphite"].rgb, {}, True
        try:
            yield
        finally:
            self._ink, self._paints = saved
            self._in_pencil = False

    def _draw_stroke(self, path: skia.Path, width: float, strength: float) -> None:
        """Bitta harakat. Qalam izi yumshoq: och keng iz ustidan ingichka quyuq iz."""
        if self._in_pencil:
            self.canvas.drawPath(path, self._stroke_paint(width * 1.15, strength * 0.5))
            ghost = skia.Path(path)
            ghost.offset(self.rng.signed() * 0.35, self.rng.signed() * 0.35)
            self.canvas.drawPath(ghost, self._stroke_paint(width * 0.6, strength * 0.82))
            return
        self.canvas.drawPath(path, self._stroke_paint(width, strength))

    # ------------------------------------------------------------------ qator

    def begin_line(self) -> None:
        rng = self.rng
        self._line_offset = rng.signed() * (self.wobble * 1.6 + self.drift)
        self._line_slope = self.wobble * 0.0016 * (0.6 + 0.4 * rng.next())
        self._wave_amp = self.wobble * rng.range(0.2, 0.9)
        self._wave_len = rng.range(260.0, 520.0)
        self._wave_phase = rng.range(0.0, math.tau)

    def line_dy(self, x: float) -> float:
        """Qatorning shu nuqtadagi siljishi: doimiy siljish + qiyalik + sekin to'lqin."""
        along = x - self.text_left
        wave = self._wave_amp * math.sin(self._wave_phase + along / self._wave_len * math.tau)
        return self._line_offset + self._line_slope * along * 0.35 + wave

    # ------------------------------------------------------------------ so'z

    def begin_word(self, x: float, width: float, baseline: float, size: float, connected: bool) -> WordFrame:
        rng = self.rng
        tilt = 0.012 if connected else 0.006
        return WordFrame(
            dy=rng.signed() * self.jitter * 0.5 + self.line_dy(x + width / 2),
            angle=rng.signed() * self.wobble * tilt,
            scale=1 + rng.signed() * self.wobble * 0.015,
            strength=1 - rng.next() * self.wobble * 0.08,
            cx=x + width / 2,
            cy=baseline - size * 0.3,
        )

    # ------------------------------------------------------------------ chizish

    def _paint(self, strength: float, extra: float) -> skia.Paint:
        """Siyoh bo'yog'i: kuchi (0–1) bo'yicha oq qog'ozdan siyoh rangigacha."""
        key = (round(strength * 64), round(extra * 20))
        paint = self._paints.get(key)
        if paint is None:
            s = key[0] / 64
            r, g, b = (round(255 * (1 - s) + c * s) for c in self._ink)
            paint = skia.Paint(AntiAlias=True, Color=skia.Color(r, g, b))
            paint.setBlendMode(skia.BlendMode.kDarken)
            if key[1] > 0:
                paint.setStyle(skia.Paint.kStrokeAndFill_Style)
                paint.setStrokeWidth(key[1] / 20 * 2)
                paint.setStrokeJoin(skia.Paint.kRound_Join)
            self._paints[key] = paint
        return paint

    def _thicken(self, font: Font | None) -> float:
        """Qo'shimcha qalinlik (px): juda ingichka shriftlar va qalin shaxsiy uslub uchun."""
        base = 0.45 if font is not None and font.thin else 0.0
        return max(base, (self.weight - 1) * 2.2)

    def _frame_matrix(self, baseline: float, frame: WordFrame | None) -> skia.Matrix:
        m = skia.Matrix()
        # Qiyalik (shaxsiy uslub): asosiy chiziqdan yuqoridagi nuqtalar o'ngga suriladi.
        m.setAll(1, -self.shear, self.shear * baseline, 0, 1, 0, 0, 0, 1)
        if frame is not None:
            m.preTranslate(0, frame.dy)
            m.preRotate(math.degrees(frame.angle), frame.cx, frame.cy)
            m.preScale(frame.scale, frame.scale, frame.cx, frame.cy)
        return m

    def glyph(
        self,
        font: Font,
        gid: int,
        x: float,
        baseline: float,
        size: float,
        frame: WordFrame | None,
        connected: bool,
        advance: float,
    ) -> None:
        """Shrift belgisini chizadi. `x` — belgi boshi (px), `advance` — kengligi (px)."""
        path = font.path(gid)
        if path is None:
            return
        rng = self.rng
        amount = 0.25 if connected else 1.0
        dx = rng.signed() * self.jitter * amount
        dy = rng.signed() * self.jitter * 0.7 * amount
        angle = rng.signed() * self.wobble * 0.05 * (0.2 if connected else 1.0)
        scale = 1 + rng.signed() * self.wobble * 0.025 * amount
        pressure = 1 - rng.next() * self.wobble * 0.18
        strength = pressure * (frame.strength if frame else 1.0) * min(1.0, max(0.55, self.weight))
        if frame is None:
            dy += self.line_dy(x)

        gx = x + advance / 2
        gy = baseline - size * 0.3
        m = self._frame_matrix(baseline, frame)
        m.preTranslate(dx, dy)
        m.preRotate(math.degrees(angle), gx, gy)
        m.preScale(scale, scale, gx, gy)
        m.preTranslate(x, baseline)
        paint = self._paint(strength, self._thicken(font))
        if font.erode > 0:
            # Ingichkalashtirilgan shrift — kontur sifatida (ingichkalash konturda bajarilgan).
            m.preScale(size * self.stretch, size)
            placed = skia.Path(path)
            placed.transform(m)
            self.canvas.drawPath(placed, paint)
            return
        # Belgi matn sifatida chiziladi: rasm tezroq, PDF kichik (shrift bir marta joylanadi).
        m.preScale(self.stretch, 1.0)
        self.canvas.save()
        self.canvas.concat(m)
        self.canvas.drawTextBlob(font.blob(gid, size), 0, 0, paint)
        self.canvas.restore()

    def symbol(self, ch: str, x: float, baseline: float, size: float, frame: WordFrame | None) -> None:
        """Shriftda yo'q belgini qalam harakatlari bilan chizadi."""
        symbol = SYMBOLS.get(ch)
        if symbol is None:
            return
        rng = self.rng
        dx = rng.signed() * self.jitter * 0.6
        dy = rng.signed() * self.jitter * 0.5
        if frame is None:
            dy += self.line_dy(x)
        strength = (1 - rng.next() * self.wobble * 0.16) * (frame.strength if frame else 1.0)
        m = self._frame_matrix(baseline, frame)
        m.preTranslate(dx, dy)
        self.strokes(symbol.strokes, x, baseline, size, strength, m)

    def strokes(
        self,
        strokes: tuple[Stroke, ...] | list[Stroke],
        x: float,
        baseline: float,
        size: float,
        strength: float = 1.0,
        matrix: skia.Matrix | None = None,
    ) -> None:
        """Qalam harakatlari (em, y yuqoriga) — dumaloq uchli chiziqlar bilan."""
        for stroke in strokes:
            if not stroke.points:
                continue
            path = skia.Path()
            first = stroke.points[0]
            path.moveTo(x + first[0] * size, baseline - first[1] * size)
            if len(stroke.points) == 1:
                path.lineTo(x + first[0] * size + 0.01, baseline - first[1] * size)
            for px, py in stroke.points[1:]:
                path.lineTo(x + px * size, baseline - py * size)
            if stroke.closed:
                path.close()
            if matrix is not None:
                path.transform(matrix)
            paint = skia.Paint(self._paint(strength, 0.0))
            paint.setStyle(skia.Paint.kStroke_Style)
            paint.setStrokeWidth(max(0.02, stroke.width) * size * max(0.8, self.weight))
            paint.setStrokeCap(skia.Paint.kRound_Cap)
            paint.setStrokeJoin(skia.Paint.kRound_Join)
            self.canvas.drawPath(path, paint)

    def _stroke_paint(self, width: float, strength: float) -> skia.Paint:
        paint = skia.Paint(self._paint(strength, 0.0))
        paint.setStyle(skia.Paint.kStroke_Style)
        paint.setStrokeWidth(width * max(0.8, self.weight))
        paint.setStrokeCap(skia.Paint.kRound_Cap)
        paint.setStrokeJoin(skia.Paint.kRound_Join)
        return paint

    def _place(self, path: skia.Path, anchor_x: float, baseline: float, frame: WordFrame | None) -> None:
        m = self._frame_matrix(baseline, frame)
        if frame is None:
            m.preTranslate(0, self.line_dy(anchor_x))
        path.transform(m)

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        thickness: float,
        strength: float = 1.0,
        frame: WordFrame | None = None,
        baseline: float | None = None,
    ) -> None:
        """Qo'lda chizilgan to'g'ri chiziq (kasr, ustki chiziq, jadval) — chizg'ichsiz, ozgina egilgan."""
        length = math.hypot(x2 - x1, y2 - y1)
        bend = self.rng.signed() * self.wobble * min(1.2, 0.25 + length * 0.004)
        nx, ny = (-(y2 - y1) / length, (x2 - x1) / length) if length > 0 else (0.0, 1.0)
        path = skia.Path()
        path.moveTo(x1, y1)
        path.quadTo((x1 + x2) / 2 + nx * bend, (y1 + y2) / 2 + ny * bend, x2, y2)
        self._place(path, (x1 + x2) / 2, y1 if baseline is None else baseline, frame)
        self._draw_stroke(path, thickness, strength * (1 - self.rng.next() * self.wobble * 0.1))

    def curve(
        self,
        points: list[tuple[float, float]] | tuple[tuple[float, float], ...],
        width: float,
        frame: WordFrame | None = None,
        smooth: bool = False,
        baseline: float | None = None,
        strength: float = 1.0,
    ) -> None:
        """Qalam chizig'i nuqtalar orqali: `smooth` — silliq egri (qavs, figurali qavs)."""
        if len(points) < 2:
            return
        rng = self.rng
        wiggle = self.wobble * 0.5
        pts = [(x + rng.signed() * wiggle, y + rng.signed() * wiggle) for x, y in points]
        path = skia.Path()
        path.moveTo(*pts[0])
        if smooth and len(pts) > 2:
            # O'rta nuqtalar orqali kvadratik egri: chiziq nuqtalar yonidan silliq o'tadi.
            for i in range(1, len(pts) - 1):
                mx, my = (pts[i][0] + pts[i + 1][0]) / 2, (pts[i][1] + pts[i + 1][1]) / 2
                if i == len(pts) - 2:
                    mx, my = pts[-1]
                path.quadTo(pts[i][0], pts[i][1], mx, my)
        else:
            for point in pts[1:]:
                path.lineTo(*point)
        anchor = sum(x for x, _ in pts) / len(pts)
        ref = max(y for _, y in pts) if baseline is None else baseline
        self._place(path, anchor, ref, frame)
        self._draw_stroke(path, width, strength * (1 - rng.next() * self.wobble * 0.1))

    def begin_formula(self, x: float, width: float, baseline: float, size: float) -> WordFrame:
        """Formula butunicha bitta "so'z" kabi tebranadi (burilish juda kichik — formula uzun bo'lishi mumkin)."""
        rng = self.rng
        tilt = 0.004 * min(1.0, 4 * size / max(width, 1.0))
        return WordFrame(
            dy=rng.signed() * self.jitter * 0.4 + self.line_dy(x + width / 2),
            angle=rng.signed() * self.wobble * tilt,
            scale=1.0,
            strength=1 - rng.next() * self.wobble * 0.06,
            cx=x + width / 2,
            cy=baseline - size * 0.3,
        )
