"""Geometrik shakllar va grafiklar: `[uchburchak ABC AB=3 BC=4 AC=5]` → qalam chiziqlari.

Shakl alohida qatorda, kvadrat qavs ichida yoziladi: nomi, uchlari va `kalit=qiymat` lar.
Natija — formula qutisi (`Box`): chiziqlar qalamda, harf va sonlar ruchkada chiziladi.
"""

from __future__ import annotations

import ast
import contextlib
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from daftar.engine.math.typeset import Box, Curve, Glyph, GlyphSource, Rule

Point = tuple[float, float]

_LINE = re.compile(r"^\s*\[\s*([^\W\d_][\w'ʻʼ‘’`-]*)\s*(.*?)\s*\]\s*$")
_OPTION = re.compile(r"([^\s=]+)\s*=\s*(\S+)")
_APOSTROPHES = str.maketrans("ʻʼ‘’`", "'''''")
_NUMBER = re.compile(r"^\d+(?:[.,]\d+)?")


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
            self.line(_lerp(a, b, t0), _lerp(a, b, t1), 0.85)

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
        mid = _lerp(a, b, 0.5)
        nx, ny = b[1] - a[1], a[0] - b[0]
        if nx * (mid[0] - origin[0]) + ny * (mid[1] - origin[1]) < 0:
            nx, ny = -nx, -ny
        self.outside(text, mid, (mid[0] - nx, mid[1] - ny), 0.6)

    def right_angle(self, corner: Point, a: Point, b: Point) -> None:
        d = self.unit * 0.42
        pa = _lerp(corner, a, d / (math.dist(corner, a) or 1))
        pb = _lerp(corner, b, d / (math.dist(corner, b) or 1))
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


def _lerp(a: Point, b: Point, t: float) -> Point:
    return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t


def _center(points: list[Point]) -> Point:
    return sum(x for x, _ in points) / len(points), sum(y for _, y in points) / len(points)


# ---------------------------------------------------------------------------- tekis shakllar


def _triangle_points(spec: Spec, names: list[str]) -> list[Point]:
    """A — chap past, B — tepa, C — o'ng past; berilgan tomon va burchaklarga mos nisbatda."""
    a, b, c = names
    ab, bc, ac = spec.side_length(a, b), spec.side_length(b, c), spec.side_length(a, c)
    angles = {n: spec.number(n) for n in names if n}
    angle_a, angle_b, angle_c = (angles.get(n) for n in names)
    known = [v for v in (angle_a, angle_b, angle_c) if v]
    if len(known) == 2 and sum(known) < 180:
        rest = 180 - sum(known)
        angle_a, angle_b, angle_c = angle_a or rest, angle_b or rest, angle_c or rest
    if ab and bc and ac and 2 * max(ab, bc, ac) < ab + bc + ac:
        x = (ab * ab + ac * ac - bc * bc) / (2 * ac)
        return [(0, 0), (x, math.sqrt(max(0.0, ab * ab - x * x))), (ac, 0)]
    if angle_a and angle_c and angle_a + angle_c < 180:
        third = math.radians(180 - angle_a - angle_c)
        length = math.sin(math.radians(angle_c)) / math.sin(third)
        return [
            (0, 0),
            (length * math.cos(math.radians(angle_a)), length * math.sin(math.radians(angle_a))),
            (1, 0),
        ]
    if angle_a and angle_a < 180:
        length, base = ab or 3.0, ac or 4.0
        t = math.radians(angle_a)
        return [(0, 0), (length * math.cos(t), length * math.sin(t)), (base, 0)]
    if angle_c and angle_c < 180:
        length, base = bc or 3.0, ac or 4.0
        t = math.radians(180 - angle_c)
        return [(0, 0), (base + length * math.cos(t), length * math.sin(t)), (base, 0)]
    if angle_b and angle_b < 180:
        half = math.radians(angle_b / 2)
        return [(0, 0), (math.sin(half), math.cos(half)), (2 * math.sin(half), 0)]
    return [(0, 0), (1.6, 3.2), (4.2, 0)]


def _triangle(s: Sketch, spec: Spec) -> None:
    names = spec.vertices("ABC")
    points = s.fit(_triangle_points(spec, names))
    center = _center(points)
    s.polygon(points)
    for i, name in enumerate(names):
        s.outside(name, points[i], center)
        j = (i + 1) % 3
        s.side_label(spec.side(name, names[j]) if name else None, points[i], points[j], center)
        others = [points[k] for k in range(3) if k != i]
        u = [(p[0] - points[i][0], p[1] - points[i][1]) for p in others]
        cos = (u[0][0] * u[1][0] + u[0][1] * u[1][1]) / ((math.hypot(*u[0]) * math.hypot(*u[1])) or 1)
        if abs(cos) < 0.01:
            s.right_angle(points[i], *others)
        elif name and name in spec.options:
            text = spec.options[name]
            s.angle(points[i], *others, text + "°" if text.isdigit() else text)
    if "h" in spec.options:
        foot = (points[1][0], 0.0)
        s.dashed(points[1], foot)
        text = spec.options["h"]
        s.label("h" if text in "+1" else text, (foot[0] + s.size * 0.55, points[1][1] * 0.4))


def _quad(s: Sketch, spec: Spec, points: list[Point], square_corner: bool) -> None:
    names = spec.vertices("ABCD")
    points = s.fit(points)
    center = _center(points)
    s.polygon(points)
    for i, name in enumerate(names):
        j = (i + 1) % 4
        s.outside(name, points[i], center)
        s.side_label(spec.side(name, names[j]) if name else None, points[i], points[j], center)
    s.side_label(spec.options.get("a"), points[3], points[0], center)
    s.side_label(spec.options.get("b"), points[0], points[1], center)
    if square_corner:
        s.right_angle(points[0], points[1], points[3])
    if "h" in spec.options and not square_corner:
        foot = (points[1][0], 0.0)
        s.dashed(points[1], foot)
        s.label(spec.options["h"], (foot[0] + s.size * 0.6, points[1][1] * 0.45))
    if "d" in spec.options:
        s.dashed(points[0], points[2])


# Uchlar tartibi: A — chap past, B — chap tepa, C — o'ng tepa, D — o'ng past.
def _square(s: Sketch, spec: Spec) -> None:
    _quad(s, spec, [(0, 0), (0, 1), (1, 1), (1, 0)], True)


def _rectangle(s: Sketch, spec: Spec) -> None:
    w, h = spec.number("a", "AD", "BC") or 8, spec.number("b", "AB", "CD") or 5
    ratio = min(4.0, max(0.4, w / h))
    _quad(s, spec, [(0, 0), (0, 1), (ratio, 1), (ratio, 0)], True)


def _parallelogram(s: Sketch, spec: Spec) -> None:
    _quad(s, spec, [(0, 0), (1.2, 3), (6.2, 3), (5, 0)], False)


def _rhombus(s: Sketch, spec: Spec) -> None:
    names = spec.vertices("ABCD")
    u = s.unit
    points = [(0.0, 3 * u), (4 * u, 6 * u), (8 * u, 3 * u), (4 * u, 0.0)]
    s.polygon(points)
    for i, name in enumerate(names):
        s.outside(name, points[i], (4 * u, 3 * u))
    s.side_label(spec.options.get("a"), points[3], points[2], (4 * u, 3 * u))
    if "d" in spec.options or "d1" in spec.options:
        s.dashed(points[0], points[2])
        s.dashed(points[1], points[3])


def _trapezoid(s: Sketch, spec: Spec) -> None:
    _quad(s, spec, [(0, 0), (1.6, 3.4), (4.6, 3.4), (6.6, 0)], False)


def _circle(s: Sketch, spec: Spec) -> None:
    r = 3 * s.unit
    s.ellipse((r, r), r, r, 20, 382)
    s.dot((r, r))
    s.label((spec.labels or ["O"])[0], (r - s.size * 0.45, r - s.size * 0.4))
    radius = spec.options.get("r") or spec.options.get("R")
    if diameter := spec.options.get("d"):
        s.line((0, r), (2 * r, r))
        s.label(diameter, (r * 1.4, r + s.size * 0.45))
    elif radius:
        end = (r + r * math.cos(0.6), r + r * math.sin(0.6))
        s.line((r, r), end)
        s.label(radius, (r + (end[0] - r) * 0.45 - s.size * 0.2, r + (end[1] - r) * 0.5 + s.size * 0.5))


def _regular(s: Sketch, spec: Spec) -> None:
    n = int(spec.number("n", "tomon") or 6)
    n = min(12, max(3, n))
    r = 3 * s.unit
    turn = -math.pi / 2 - math.pi / n
    points = [
        (r + r * math.cos(turn - math.tau * i / n), r + r * math.sin(turn - math.tau * i / n))
        for i in range(n)
    ]
    s.polygon(points)
    for name, point in zip(spec.vertices("ABCDEFGHIJKL"[:n]), points, strict=False):
        s.outside(name, point, (r, r))
    s.side_label(spec.options.get("a"), points[-1], points[0], (r, r))


def _angle(s: Sketch, spec: Spec) -> None:
    names = spec.vertices("ABC")
    value = spec.number(names[1], "burchak", "alfa") or 50.0
    value = min(175.0, value)
    r, t = 6 * s.unit, math.radians(value)
    b, c, a = (0.0, 0.0), (r, 0.0), (r * math.cos(t), r * math.sin(t))
    s.line(b, c)
    s.line(b, a)
    if abs(value - 90) < 0.01:
        s.right_angle(b, a, c)
    else:
        s.angle(b, c, a, f"{value:g}°")
    middle = t / 2
    s.outside(names[1], b, (math.cos(middle), math.sin(middle)))
    s.outside(names[0], a, b)
    s.outside(names[2], c, b)


def _segment(s: Sketch, spec: Spec) -> None:
    names = spec.vertices("AB")
    a, b = (0.0, 0.0), (8 * s.unit, 0.0)
    s.line(a, b)
    for name, point in zip(names, (a, b), strict=True):
        s.dot(point)
        s.label(name, (point[0], s.size * 0.62))
    s.label(spec.side(*names) if all(names) else None, (4 * s.unit, s.size * 0.6))


# ---------------------------------------------------------------------------- fazoviy shakllar


def _prism(s: Sketch, spec: Spec, w: float, h: float, d: float) -> None:
    u = s.unit
    if s.ruled:
        h = 2 * math.ceil(h / 2)  # balandlik — butun qatorlarda
    w, h, dx, dy = w * u, h * u, d * u, d * u
    front = [(0.0, 0.0), (0.0, h), (w, h), (w, 0.0)]
    back = [(x + dx, y + dy) for x, y in front]
    s.polygon(front)
    s.line(back[1], back[2])
    s.line(back[2], back[3])
    for i in (1, 2, 3):
        s.line(front[i], back[i])
    s.dashed(back[0], back[1])
    s.dashed(back[0], back[3])
    s.dashed(back[0], front[0])
    s.label(spec.options.get("a"), (w / 2, -s.size * 0.55))
    s.label(spec.options.get("b"), (w + dx * 0.5 + s.size * 0.5, dy * 0.5 - s.size * 0.35))
    height = spec.options.get("c") or spec.options.get("h")
    s.label(height, (w + dx + s.size * 0.6, dy + h / 2))


def _cube(s: Sketch, spec: Spec) -> None:
    edge = 6 if s.ruled else 5
    _prism(s, spec, edge, edge, 2)


def _box(s: Sketch, spec: Spec) -> None:
    _prism(s, spec, 7, 4, 2)


def _pyramid(s: Sketch, spec: Spec) -> None:
    u = s.unit
    a, b, c, d = (0.0, 0.0), (2.5 * u, 2 * u), (8.5 * u, 2 * u), (6 * u, 0.0)
    center = (4.25 * u, u)
    top = (center[0], 7 * u)
    s.line(a, d)
    s.line(d, c)
    s.dashed(a, b)
    s.dashed(b, c)
    for p in (a, c, d):
        s.line(p, top)
    s.dashed(b, top)
    names = spec.vertices("ABCDS")
    for name, p in zip(names, (a, b, c, d, top), strict=True):
        s.outside(name, p, (center[0], 2.5 * u))
    if "h" in spec.options:
        s.dashed(top, center)
        s.label(spec.options["h"], (center[0] + s.size * 0.5, 3 * u))
    s.label(spec.options.get("a"), (3 * u, -s.size * 0.55))


def _cone(s: Sketch, spec: Spec) -> None:
    u = s.unit
    r, ry, h = 3 * u, 0.9 * u, 6 * u
    c = (r, 0.0)
    s.ellipse(c, r, ry, 180, 360)
    s.ellipse(c, r, ry, 0, 180, dash=True)
    s.line((0, 0), (r, h))
    s.line((2 * r, 0), (r, h))
    _axis(s, spec, c, r, h)


def _cylinder(s: Sketch, spec: Spec) -> None:
    u = s.unit
    r, ry, h = 3 * u, 0.9 * u, 6 * u
    c = (r, 0.0)
    s.ellipse(c, r, ry, 180, 360)
    s.ellipse(c, r, ry, 0, 180, dash=True)
    s.ellipse((r, h), r, ry, 10, 372)
    s.line((0, 0), (0, h))
    s.line((2 * r, 0), (2 * r, h))
    _axis(s, spec, c, r, h)


def _axis(s: Sketch, spec: Spec, c: Point, r: float, h: float) -> None:
    s.dot(c)
    if text := spec.options.get("h") or spec.options.get("H"):
        s.dashed(c, (c[0], h))
        s.label(text, (c[0] - s.size * 0.5, h * 0.42))
    if text := spec.options.get("r") or spec.options.get("R"):
        s.dashed(c, (c[0] + r, c[1]))
        s.label(text, (c[0] + r * 0.5, c[1] + s.size * 0.48))


def _sphere(s: Sketch, spec: Spec) -> None:
    r = 3 * s.unit
    c = (r, r)
    s.ellipse(c, r, r, 20, 382)
    s.ellipse(c, r, r * 0.28, 180, 360)
    s.ellipse(c, r, r * 0.28, 0, 180, dash=True)
    s.dot(c)
    if text := spec.options.get("r") or spec.options.get("R"):
        s.dashed(c, (2 * r, r))
        s.label(text, (r * 1.45, r + s.size * 0.48))


# ---------------------------------------------------------------------------- grafik

_FUNCTIONS: dict[str, Callable[[float], float]] = {
    "sin": math.sin,
    "cos": math.cos,
    "tg": math.tan,
    "tan": math.tan,
    "ctg": lambda x: 1 / math.tan(x),
    "sqrt": math.sqrt,
    "ln": math.log,
    "lg": math.log10,
    "log": math.log10,
    "exp": math.exp,
    "abs": abs,
}
_CONSTANTS = {"pi": math.pi, "e": math.e}


def compile_function(source: str, variable: str = "x") -> Callable[[float], float]:
    """`2x^2 - sin(x)` → funksiya. Faqat arifmetika va ma'lum funksiyalar (eval ishlatilmaydi)."""
    if len(source) > 120:
        raise ValueError("ifoda juda uzun")
    text = source.replace("^", "**").replace("·", "*").replace("−", "-").replace(",", ".")
    text = re.sub(r"(\d|\))\s*(?=[A-Za-z(])", r"\1*", text)
    tree = ast.parse(text, mode="eval").body

    def run(node: ast.AST, x: float) -> float:
        match node:
            case ast.Constant(value=int() | float() as value):
                return float(value)
            case ast.Name(id=name) if name == variable:
                return x
            case ast.Name(id=name) if name in _CONSTANTS:
                return _CONSTANTS[name]
            case ast.UnaryOp(op=ast.USub(), operand=operand):
                return -run(operand, x)
            case ast.UnaryOp(op=ast.UAdd(), operand=operand):
                return run(operand, x)
            case ast.BinOp(left=left, op=op, right=right):
                a, b = run(left, x), run(right, x)
                match op:
                    case ast.Add():
                        return a + b
                    case ast.Sub():
                        return a - b
                    case ast.Mult():
                        return a * b
                    case ast.Div():
                        return a / b
                    case ast.Pow():
                        value = a**b
                        if isinstance(value, complex):
                            raise ValueError("haqiqiy son emas")
                        return value
            case ast.Call(func=ast.Name(id=name), args=[arg], keywords=[]) if name in _FUNCTIONS:
                return float(_FUNCTIONS[name](run(arg, x)))
        raise SyntaxError("noma'lum ifoda")

    # Sinov hisobi: ifoda noto'g'ri bo'lsa — SyntaxError; 1/(x-1) kabilar shu nuqtada aniqlanmagan xolos.
    with contextlib.suppress(ArithmeticError, ValueError):
        run(tree, 1.0)
    return lambda x: run(tree, x)


def _nice_step(span: float, count: int) -> float:
    raw = span / max(1, count)
    power = 10 ** math.floor(math.log10(raw))
    return next(m * power for m in (1, 2, 5, 10) if m * power >= raw * 0.999)


_POINT = re.compile(r"\(\s*(-?\d+(?:[.,]\d+)?)\s*[;,]\s*(-?\d+(?:[.,]\d+)?)\s*\)")


def _graph(s: Sketch, spec: Spec) -> None:
    raw = spec.raw
    options = dict(spec.options)
    axes = re.split(r"[,;]", options.get("o'qlar", "x,y"))
    ax, ay = (axes + ["y"])[:2]
    interval = re.search(r"(?:^|\s)[^\W\d]\s*=\s*(-?[\d.,]+?)\s*\.\.\s*(-?[\d.,]+)", raw)
    x0, x1 = (float(v.replace(",", ".")) for v in interval.groups()) if interval else (-4.0, 4.0)
    formula = re.search(
        r"(?:^|\s)([^\W\d]\w*)\s*=\s*([^=]+?)(?=\s+[^\W\d][\w']*\s*=|\s*\(\s*-?\d+[\d.,]*\s*[;,]|$)", raw
    )
    points = [tuple(float(v.replace(",", ".")) for v in m) for m in _POINT.findall(raw)]
    samples: list[Point | None] = []
    if formula and ".." not in formula.group(2):
        source = formula.group(2)
        names = set(re.findall(r"[A-Za-z]+", source)) - set(_FUNCTIONS) - set(_CONSTANTS)
        f = compile_function(source, names.pop() if len(names) == 1 else "x")
        if x1 <= x0:
            raise ValueError("oraliq noto'g'ri")
        for i in range(121):
            x = x0 + (x1 - x0) * i / 120
            try:
                y = f(x)
                samples.append((x, y) if math.isfinite(y) else None)
            except (ArithmeticError, ValueError):
                samples.append(None)
    elif not points:
        raise ValueError("funksiya yoki nuqtalar yo'q")
    if points and not samples:
        x0, x1 = min(0.0, *(p[0] for p in points)), max(0.0, *(p[0] for p in points))
    ys = sorted([p[1] for p in samples if p] + [p[1] for p in points])
    if not ys:
        raise ValueError("oraliqda qiymat yo'q")
    trim = len(ys) // 12 if ys[-1] - ys[0] > 60 else 0
    y0, y1 = min(0.0, ys[trim]), max(0.0, ys[-1 - trim])
    x0, x1 = min(0.0, x0), max(0.0, x1)
    step_x, step_y = _nice_step((x1 - x0) or 1, 8), _nice_step((y1 - y0) or 1, 6)
    cols = max(2, math.ceil(x1 / step_x - 1e-9) - math.floor(x0 / step_x + 1e-9))
    rows = max(2, math.ceil(y1 / step_y - 1e-9) - math.floor(y0 / step_y + 1e-9))
    u = s.unit * (2 if cols <= 6 and rows <= 4 else 1)
    left, low = math.floor(x0 / step_x + 1e-9), math.floor(y0 / step_y + 1e-9)

    def place(x: float, y: float) -> Point:
        return x / step_x * u, y / step_y * u

    xa, xb = (left - 0.6) * u, (left + cols + 0.9) * u
    ya, yb = (low - 0.6) * u, (low + rows + 0.9) * u
    arrow = s.unit * 0.3
    s.line((xa, 0), (xb, 0))
    s.line((0, ya), (0, yb))
    for sign in (1, -1):
        s.line((xb, 0), (xb - arrow, sign * arrow * 0.55))
        s.line((0, yb), (sign * arrow * 0.55, yb - arrow))
    s.label(ax, (xb, -s.size * 0.55))
    s.label(ay, (-s.size * 0.6, yb - s.size * 0.1))
    s.label("0", (-s.size * 0.35, -s.size * 0.42), 0.7)
    every = 2 if u < s.size * 1.15 else 1
    for i in range(left, left + cols + 1):
        if i:
            s.line((i * u, -arrow * 0.35), (i * u, arrow * 0.35), 0.8)
            if i % every == 0:
                s.label(_tick(i * step_x), (i * u, -s.size * 0.5), 0.62)
    for i in range(low, low + rows + 1):
        if i:
            s.line((-arrow * 0.35, i * u), (arrow * 0.35, i * u), 0.8)
            if i % every == 0:
                text = _tick(i * step_y)
                s.label(text, (-s.size * (0.22 + 0.2 * len(text)), i * u), 0.62)

    run: list[Point] = []
    limit_low, limit_high = (low - 0.4) * u, (low + rows + 0.4) * u
    for sample in [*samples, None]:
        point = place(*sample) if sample else None
        if point and limit_low <= point[1] <= limit_high:
            run.append(point)
            continue
        if len(run) > 1:
            s.curve(run, 1.15)
        run = []
    placed = [place(*p) for p in points]
    if len(placed) > 1 and not samples:
        s.curve(_through(sorted(placed)), 1.1)
    for point in placed:
        s.dot(point)


def _through(points: list[Point]) -> list[Point]:
    """Nuqtalarning o'zidan o'tadigan silliq egri (Katmull–Rom)."""
    padded = [points[0], *points, points[-1]]
    out: list[Point] = [points[0]]
    for p0, p1, p2, p3 in zip(padded, padded[1:], padded[2:], padded[3:], strict=False):
        for i in range(1, 9):
            t = i / 8
            out.append(
                tuple(
                    0.5
                    * (
                        2 * b
                        + (c - a) * t
                        + (2 * a - 5 * b + 4 * c - d) * t**2
                        + (3 * b - a - 3 * c + d) * t**3
                    )
                    for a, b, c, d in zip(p0, p1, p2, p3, strict=True)
                )  # type: ignore[arg-type]
            )
    return out


def _tick(value: float) -> str:
    return f"{value:g}".replace(".", ",")


SHAPES: dict[str, Callable[[Sketch, Spec], None]] = {
    "uchburchak": _triangle,
    "kvadrat": _square,
    "to'rtburchak": _rectangle,
    "to'g'rito'rtburchak": _rectangle,
    "parallelogramm": _parallelogram,
    "romb": _rhombus,
    "trapetsiya": _trapezoid,
    "aylana": _circle,
    "doira": _circle,
    "ko'pburchak": _regular,
    "burchak": _angle,
    "kesma": _segment,
    "kub": _cube,
    "parallelepiped": _box,
    "piramida": _pyramid,
    "konus": _cone,
    "silindr": _cylinder,
    "shar": _sphere,
    "sfera": _sphere,
    "grafik": _graph,
}


def parse_shape(line: str) -> Spec | None:
    """Qator shakl buyrug'i bo'lsa — uning tavsifi; oddiy matn bo'lsa None."""
    match = _LINE.match(line)
    if match is None:
        return None
    name = match.group(1).translate(_APOSTROPHES).lower()
    if name not in SHAPES:
        return None
    raw = match.group(2).translate(_APOSTROPHES)
    options = dict(_OPTION.findall(raw))
    rest = _OPTION.sub(" ", raw).split()
    labels: list[str] = []
    if rest and name != "grafik":
        word = rest[0]
        labels = ["-"] if word == "-" else re.findall(r"[^\W\d_][\d₁']*", word)
    return Spec(name, labels, options, raw)


def draw_shape(spec: Spec, glyphs: GlyphSource, size: float, unit: float, ruled: float = 0.0) -> Box:
    """Shaklni quti qilib chizadi. Noto'g'ri qiymatda ValueError/SyntaxError."""
    sketch = Sketch(glyphs, size, unit, ruled)
    SHAPES[spec.name](sketch, spec)
    return sketch.box()
