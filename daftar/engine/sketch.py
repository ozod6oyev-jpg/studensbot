"""Chizma asosi: shakl tavsifi (`Spec`) va qalam chiziqlari yig'iladigan varaqcha (`Sketch`)."""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from daftar.engine.math.tables import SUPERSCRIPTS
from daftar.engine.math.typeset import Box, Curve, Glyph, GlyphSource, Rule
from daftar.engine.math.units import pretty

Point = tuple[float, float]

_NUMBER = re.compile(r"^\d+(?:[.,]\d+)?")
_INDEXED = re.compile(
    r"(?P<base>(?<![^\W\d_])[^\W\d_])(?:_(?P<word>[^\W_]+(?:'[^\W_]+)?)|(?P<digits>\d{1,2})(?![\d.,]*\d))"
)
"""Chizmadagi nom: `R1` → R₁, `F_ishq` → F ostida «ishq»."""
_RAISED = "".join(SUPERSCRIPTS)


@dataclass
class Spec:
    name: str
    labels: list[str]
    options: dict[str, str]
    raw: str

    def number(self, *keys: str) -> float | None:
        for key in keys:
            match = _NUMBER.match(self.options.get(key, ""))
            if match:
                value = float(match.group().replace(",", "."))
                if 0 < value < 1e6:
                    return value
        return None

    def side(self, a: str, b: str) -> str | None:
        return self.options.get(a + b) or self.options.get(b + a)

    def side_length(self, a: str, b: str) -> float | None:
        return self.number(a + b, b + a)

    def vertices(self, default: str) -> list[str]:
        """Uchlar nomi; berilmagani standart harflar bilan to'ldiriladi (`-` — nomsiz)."""
        if self.labels == ["-"]:
            return [""] * len(default)
        given = self.labels[: len(default)]
        return given + [ch for ch in default if ch not in given][: len(default) - len(given)]


@dataclass
class Sketch:
    """Chizma: koordinatalar pikselda, y yuqoriga musbat."""

    glyphs: GlyphSource
    size: float
    unit: float
    """Katak o'lchami — shakllar shunga karrali."""
    ruled: float = 0.0
    """Yo'l-yo'l daftarda chiziqlar orasi (0 — katak yoki toza qog'oz)."""
    prims: list = field(default_factory=list)

    @property
    def row(self) -> float:
        """Qog'ozdagi gorizontal chiziqlar orasi: shakl asoslari shu chiziqlar ustiga tushadi."""
        return self.ruled or self.unit

    def fit(self, points: list[Point], cols: float = 9, rows: float = 6) -> list[Point]:
        """Shaklni kerakli o'lchamga keltiradi: tomonlari imkon qadar qog'oz chiziqlari ustidan o'tadi."""
        xs, ys = [x for x, _ in points], [y for _, y in points]
        width, height = max(xs) - min(xs) or 1, max(ys) - min(ys) or 1
        k = min(cols * self.unit / width, rows * self.unit / height)
        k = max(1, round(height * k / self.row)) * self.row / height
        if width * k > (cols + 1.5) * self.unit:
            k = cols * self.unit / width
        kx = k
        if not self.ruled:
            # Katak daftarda eni ham katakka karrali; tik tomonli shaklda burchak buzilmaydi.
            snapped = max(1, round(width * k / self.unit)) * self.unit / width
            upright = (
                sum(abs(x - min(xs)) < 1e-6 for x in xs) > 1 or sum(abs(x - max(xs)) < 1e-6 for x in xs) > 1
            )
            if upright or abs(snapped / k - 1) < 0.05:
                kx = snapped
        return [((x - min(xs)) * kx, (y - min(ys)) * k) for x, y in points]

    @property
    def pen(self) -> float:
        return max(1.5, self.size * 0.06)

    def line(self, a: Point, b: Point, width: float = 1.0) -> None:
        self.prims.append(Rule(a[0], -a[1], b[0], -b[1], self.pen * width, drawing=True))

    def dashed(self, a: Point, b: Point) -> None:
        length = math.dist(a, b)
        count = max(1, round(length / (self.unit * 0.55)))
        for i in range(count):
            t0, t1 = i / count, (i + 0.58) / count
            self.line(lerp(a, b, t0), lerp(a, b, t1), 0.85)

    def polygon(self, points: list[Point]) -> None:
        for i, point in enumerate(points):
            self.line(point, points[(i + 1) % len(points)])

    def curve(self, points: list[Point], width: float = 1.0) -> None:
        self.prims.append(Curve(tuple((x, -y) for x, y in points), self.pen * width, True, drawing=True))

    def ellipse(
        self, c: Point, rx: float, ry: float, start: float = 0, end: float = 360, dash: bool = False
    ) -> None:
        steps = max(6, round(abs(end - start) / 10))
        points = [
            (c[0] + rx * math.cos(math.radians(a)), c[1] + ry * math.sin(math.radians(a)))
            for a in (start + (end - start) * i / steps for i in range(steps + 1))
        ]
        if dash:
            for i in range(0, len(points) - 1, 2):
                self.line(points[i], points[i + 1], 0.85)
        else:
            self.curve(points)

    def dot(self, p: Point) -> None:
        self.line(p, (p[0] + 0.6, p[1]), 2.6)

    def label(self, text: str | None, center: Point, scale: float = 1.0) -> None:
        if not text:
            return
        text = self.glyphs.printed(text, always=True)
        measured = self.glyphs.measure(text)
        if measured is None:
            return
        size = self.size * scale
        x = center[0] - measured[0] * size / 2
        y = center[1] - (measured[1] - measured[2]) * size / 2
        self.prims.append(Glyph(text, x, -y, size))

    def note_width(self, text: str, scale: float = 1.0) -> float:
        return sum(width for _, _, _, width in self._note(text, scale))

    def _note(self, text: str, scale: float) -> list[tuple[str, float, float, float]]:
        """Yozuv bo'laklari: (matn, o'lchami, asosiy chiziqdan balandligi, kengligi)."""
        text = pretty(text)
        pieces: list[tuple[str, int]] = []
        position = 0
        for match in _INDEXED.finditer(text):
            pieces += [(text[position : match.end("base")], 0), (match["word"] or match["digits"], -1)]
            position = match.end()
        for part in re.findall(rf"[{_RAISED}]+|[^{_RAISED}]+", text[position:]):
            raised = part[0] in SUPERSCRIPTS
            pieces.append(("".join(SUPERSCRIPTS[ch] for ch in part) if raised else part, int(raised)))
        out = []
        for piece, level in pieces:
            size = self.size * scale * (0.68 if level else 1.0)
            shown = self.glyphs.printed(piece, always=True)
            measured = self.glyphs.measure(shown)
            if measured:
                rise = {0: 0.0, 1: 0.32, -1: -0.16}[level] * self.size * scale
                out.append((shown, size, rise, measured[0] * size))
        return out

    def note(
        self, text: str, at: Point, scale: float = 1.0, anchor: float = 0.5, vector: bool = False
    ) -> None:
        """Indeksli yozuv (`R1`, `F_ishq`, `9,8 m/s2`); `anchor`: 0 — `at` dan o'ngga, 1 — chapga, 0.5 — o'rtada.

        `vector` — nomning asosiy harfi ustida strelka (`mg` da — faqat g ustida).
        """
        pieces = self._note(text, scale)
        if not pieces:
            return
        size = pieces[0][1]
        _, top, bottom = self.glyphs.measure(pieces[0][0]) or (0.0, 0.7, 0.0)
        x = at[0] - sum(w for *_, w in pieces) * anchor
        y = at[1] - (top - bottom) * size / 2
        if vector:
            last = max(i for i, (_, _, rise, _) in enumerate(pieces) if not rise or i == 0)
            end = x + sum(width for *_, width in pieces[: last + 1])
            letter, top, _ = self.glyphs.measure(pieces[last][0][-1]) or (0.4, 0.5, 0.0)
            line, pen = y + (max(top, 0.45) + 0.16) * size, self.size * 0.045
            a, b, head = end - letter * size * 0.95, end + 0.04 * size, 0.12 * size
            self.prims.append(Rule(a, -line, b, -line, pen))
            self.prims.append(
                Curve(((b - head, -line - head * 0.7), (b, -line), (b - head, -line + head * 0.7)), pen)
            )
        for shown, piece_size, rise, piece_width in pieces:
            self.prims.append(Glyph(shown, x, -(y + rise), piece_size))
            x += piece_width

    def arrow(self, a: Point, b: Point, width: float = 1.0) -> None:
        """`b` uchida strelkasi bor chiziq."""
        self.line(a, b, width)
        length = math.dist(a, b)
        if length < 1:
            return
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        head = min(self.unit * 0.34, length * 0.4)
        for side in (1, -1):
            wing = (b[0] - ux * head - side * uy * head * 0.5, b[1] - uy * head + side * ux * head * 0.5)
            self.line(b, wing, width)

    def vector_label(self, name: str, center: Point) -> None:
        """Vektor nomi — harf ustida ruchkada chizilgan strelka."""
        measured = self.glyphs.measure(self.glyphs.printed(name, always=True))
        if measured is None:
            return
        self.label(name, center)
        half = max(measured[0] * self.size / 2, self.size * 0.2)
        x, y = center[0] + self.size * 0.04, center[1] + (measured[1] + measured[2]) * self.size / 2
        y += self.size * 0.14
        head, pen = self.size * 0.12, self.size * 0.045
        self.prims.append(Rule(x - half, -y, x + half, -y, pen))
        wings = ((x + half - head, -y - head * 0.7), (x + half, -y), (x + half - head, -y + head * 0.7))
        self.prims.append(Curve(wings, pen))

    def hatch(
        self,
        inside: Callable[[float, float], bool],
        x0: float,
        x1: float,
        y0: float,
        y1: float,
        slant: int = 1,
    ) -> None:
        """Sohani qiya chiziqchalar bilan to'ldiradi (`inside` — nuqta sohadami)."""
        gap, height = self.unit * 0.42, y1 - y0
        start = x0 - height
        while start < x1 + (height if slant < 0 else 0):
            run: list[Point] = []
            steps = max(8, round(height / (self.unit * 0.12)))
            for i in range(steps + 2):
                t = i / steps
                p = (start + height * (t if slant > 0 else 1 - t), y0 + height * t)
                if i <= steps and inside(*p):
                    run.append(p)
                    continue
                if len(run) > 1:
                    self.line(run[0], run[-1], 0.6)
                run = []
            start += gap

    def ring(self, p: Point) -> None:
        """Ichi bo'sh nuqta — oraliqqa kirmaydigan chegara."""
        r = self.unit * 0.13
        self.ellipse(p, r, r, 20, 385)

    def outside(self, text: str | None, point: Point, origin: Point, gap: float = 0.62) -> None:
        """Yozuv nuqtaning tashqarisida — `origin` dan uzoqlashgan tomonda."""
        if not text:
            return
        dx, dy = point[0] - origin[0], point[1] - origin[1]
        length = math.hypot(dx, dy) or 1.0
        measured = self.glyphs.measure(self.glyphs.printed(text, always=True))
        half = measured[0] * self.size / 2 if measured else 0.0
        reach = self.size * gap
        extra = max(0.0, half - self.size * 0.25)
        x = point[0] + dx / length * (reach + extra)
        self.label(text, (x, point[1] + dy / length * reach))

    def side_label(self, text: str | None, a: Point, b: Point, origin: Point) -> None:
        if not text:
            return
        mid = lerp(a, b, 0.5)
        nx, ny = b[1] - a[1], a[0] - b[0]
        if nx * (mid[0] - origin[0]) + ny * (mid[1] - origin[1]) < 0:
            nx, ny = -nx, -ny
        self.outside(text, mid, (mid[0] - nx, mid[1] - ny), 0.6)

    def right_angle(self, corner: Point, a: Point, b: Point) -> None:
        d = self.unit * 0.42
        pa = lerp(corner, a, d / (math.dist(corner, a) or 1))
        pb = lerp(corner, b, d / (math.dist(corner, b) or 1))
        far = (pa[0] + pb[0] - corner[0], pa[1] + pb[1] - corner[1])
        self.line(pa, far, 0.8)
        self.line(far, pb, 0.8)

    def angle(self, corner: Point, a: Point, b: Point, text: str | None) -> None:
        a0 = math.degrees(math.atan2(a[1] - corner[1], a[0] - corner[0]))
        a1 = math.degrees(math.atan2(b[1] - corner[1], b[0] - corner[0]))
        delta = (a1 - a0 + 180) % 360 - 180
        r = self.unit * 0.85
        self.ellipse(corner, r, r, a0, a0 + delta)
        middle = math.radians(a0 + delta / 2)
        reach = r + self.size * 0.62
        self.label(text, (corner[0] + reach * math.cos(middle), corner[1] + reach * math.sin(middle)), 0.75)

    def box(self) -> Box:
        """Chizmani chap past burchagi asosiy chiziqqa keladigan qilib qutiga soladi."""
        xs: list[float] = []
        ys: list[float] = []
        for prim in self.prims:
            if isinstance(prim, Rule):
                xs += [prim.x1, prim.x2]
                ys += [prim.y1, prim.y2]
            elif isinstance(prim, Curve):
                xs += [x for x, _ in prim.points]
                ys += [y for _, y in prim.points]
            else:
                advance, top, bottom = self.glyphs.measure(prim.text) or (0.0, 0.0, 0.0)
                xs += [prim.x, prim.x + advance * prim.size]
                ys += [prim.y - top * prim.size, prim.y + bottom * prim.size]
        if not xs:
            return Box()
        left, bottom = min(xs), max(ys)
        # Shakl chiziqlari qog'oz chiziqlariga tushsin: siljish katakka (yo'l-yo'lda — qatorga) karrali.
        dx = math.ceil(-left / self.unit - 0.05) * self.unit
        dy = -math.ceil(bottom / self.row - 0.35 * self.unit / self.row) * self.row
        out = Box(width=max(xs) + dx, height=-(min(ys) + dy), depth=max(0.0, bottom + dy))
        out.add(Box(prims=self.prims), dx, dy)
        return out


def lerp(a: Point, b: Point, t: float) -> Point:
    return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t


def center_of(points: list[Point]) -> Point:
    return sum(x for x, _ in points) / len(points), sum(y for _, y in points) / len(points)
