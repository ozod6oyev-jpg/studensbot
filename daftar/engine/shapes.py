"""Geometrik shakllar: `[uchburchak ABC AB=3 BC=4 AC=5]` → qalam chiziqlari.

Shakl alohida qatorda, kvadrat qavs ichida yoziladi: nomi, uchlari va `kalit=qiymat` lar.
Natija — formula qutisi (`Box`): chiziqlar qalamda, harf va sonlar ruchkada chiziladi.
Grafik, vektor va koordinata chizmalari — `plot.py` da, fizika chizmalari — `physics.py` da.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable

from daftar.engine.math.typeset import Box, GlyphSource
from daftar.engine.physics import PHYSICS, PHYSICS_CONTENT
from daftar.engine.plot import PLOTS, compile_function
from daftar.engine.sketch import Point, Sketch, Spec, center_of, lerp

__all__ = ["SHAPES", "Sketch", "Spec", "compile_function", "draw_shape", "parse_shape"]

_LINE = re.compile(r"^\s*\[\s*([^\W\d_][\w'ʻʼ‘’`-]*)\s*(.*?)\s*\]\s*$")
_OPTION = re.compile(r"([^\s=]+)\s*=\s*(\S+)")
_APOSTROPHES = str.maketrans("ʻʼ‘’`", "'''''")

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
    center = center_of(points)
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
    center = center_of(points)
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


# ---------------------------------------------------------------------------- chiziqlar


def _ray(s: Sketch, spec: Spec) -> None:
    names = spec.vertices("AB")
    a, b, end = (0.0, 0.0), (6 * s.unit, 0.0), (8 * s.unit, 0.0)
    s.line(a, end)
    for name, point in zip(names, (a, b), strict=True):
        s.dot(point)
        s.label(name, (point[0], s.size * 0.62))


def _straight(s: Sketch, spec: Spec) -> None:
    """`[to'g'ri chiziq a]` — nomi bitta harf, `[to'g'ri chiziq AB]` — ikki nuqtadan o'tadi."""
    names = re.findall(r"[^\W\d_][\d₁']*", spec.raw.split()[-1])
    s.line((0, 0), (9 * s.unit, 0))
    if len(names) == 1:
        s.label(names[0], (8.4 * s.unit, s.size * 0.62))
        return
    for name, x in zip(names[:2], (2 * s.unit, 7 * s.unit), strict=True):
        s.dot((x, 0))
        s.label(name, (x, s.size * 0.62))


def _parallel(s: Sketch, spec: Spec) -> None:
    """Parallel to'g'ri chiziqlar; uchinchi nom — kesuvchi, `burchak=60` — uning qiyaligi."""
    u = s.unit
    names = spec.raw.split()
    names = [n for n in names if "=" not in n]
    gap = 3 * u if not s.ruled else 2 * s.ruled
    for y, name in ((gap, names[0]), (0.0, names[1])):
        s.line((0, y), (10 * u, y))
        s.label(name, (9.6 * u, y + s.size * 0.55))
    value = spec.number("burchak", "alfa")
    if len(names) < 3 and value is None:
        return
    tilt = math.radians(min(150.0, max(30.0, value or 60.0)))
    run = gap / math.tan(tilt)
    low, high = (4.5 * u - run / 2, 0.0), (4.5 * u + run / 2, gap)
    start, end = lerp(low, high, -0.45), lerp(low, high, 1.45)
    s.line(start, end)
    if len(names) > 2:
        s.label(names[2], (end[0] - s.size * 0.5, end[1] - s.size * 0.1))
    if value is not None:
        for corner in (low, high):
            s.angle(corner, (corner[0] + u, corner[1]), end, f"{value:g}°")


def _perpendicular(s: Sketch, spec: Spec) -> None:
    u = s.unit
    names = [*spec.raw.split(), "a", "b"]
    foot = (4 * u, 0.0)
    s.line((0, 0), (9 * u, 0))
    s.line((4 * u, -1.5 * u), (4 * u, 4.5 * u))
    s.right_angle(foot, (foot[0] + u, 0), (foot[0], u))
    s.label(names[0], (8.6 * u, s.size * 0.55))
    s.label(names[1], (4 * u + s.size * 0.5, 4.1 * u))


# ---------------------------------------------------------------------------- to'plamlar

_SETS = re.compile(r"^([A-Z])\s*([∩∪\\∖⊂⊆]?)\s*([A-Z])$")


def _sets(s: Sketch, spec: Spec) -> None:
    """Eyler doiralari: `[to'plam A∩B]` — kesishma, `A∪B` — birlashma, `A\\B` — ayirma shtrixlanadi."""
    match = _SETS.match(spec.raw.strip())
    if match is None:
        raise ValueError("to'plam nomlari yo'q")
    first, sign, second = match.groups()
    r = 3 * s.unit
    if sign in ("⊂", "⊆"):
        s.ellipse((r * 1.3, r), r * 1.3, r, 20, 382)
        s.ellipse((r * 1.05, r * 0.9), r * 0.6, r * 0.5, 20, 382)
        s.label(first, (r * 1.05, r * 0.9))
        s.label(second, (r * 2.0, r * 1.25))
        return
    a, b = (r, r), (r * 2.15, r)
    s.ellipse(a, r, r, 20, 382)
    s.ellipse(b, r, r, 200, 562)
    s.label(first, (r * 0.35, r * 2.0))
    s.label(second, (r * 2.8, r * 2.0))
    if not sign:
        return

    def inside(x: float, y: float) -> bool:
        in_a, in_b = math.dist((x, y), a) < r * 0.98, math.dist((x, y), b) < r * 0.98
        return (in_a and in_b) if sign == "∩" else (in_a or in_b) if sign == "∪" else (in_a and not in_b)

    s.hatch(inside, 0.0, r * 3.15, 0.0, 2 * r)


SHAPES: dict[str, Callable[[Sketch, Spec], None]] = {
    "nur": _ray,
    "to'g'ri": _straight,
    "parallel": _parallel,
    "perpendikulyar": _perpendicular,
    "to'plam": _sets,
    **PLOTS,
    **PHYSICS,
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
}


_CONTENT = {
    **PHYSICS_CONTENT,
    "to'g'ri": re.compile(r"^chiziq\s+\S{1,5}$"),
    "parallel": re.compile(r"^[^\W\d_]\d?\s+[^\W\d_]\d?(?:\s+[^\W\d_]\d?)?(?:\s+\w+=\d+)?$"),
    "perpendikulyar": re.compile(r"^(?:[^\W\d_]\d?\s+[^\W\d_]\d?)?$"),
    "to'plam": _SETS,
    "birlik": re.compile(r"^aylana\b"),
    "o'q": re.compile(r"\d"),
    "jarayon": re.compile(r"[A-Z\d]\s*\("),
    "koordinata": re.compile(r"^[^\W\d_][\d₀-₉]*'?\s*\("),
    "vektor": re.compile(r"\("),
    "fazo": re.compile(r"\("),
}
"""Oddiy so'z ham bo'ladigan nomlar: ichidagi yozuv shunga mos bo'lsagina chizma (aks holda matn)."""


def parse_shape(line: str) -> Spec | None:
    """Qator shakl buyrug'i bo'lsa — uning tavsifi; oddiy matn bo'lsa None."""
    match = _LINE.match(line)
    if match is None:
        return None
    name = match.group(1).translate(_APOSTROPHES).lower()
    if name not in SHAPES:
        return None
    raw = match.group(2).translate(_APOSTROPHES)
    if name in _CONTENT and not _CONTENT[name].search(raw):
        return None
    options = dict(_OPTION.findall(raw))
    rest = _OPTION.sub(" ", raw).split()
    labels: list[str] = []
    if rest and name not in PLOTS and name not in PHYSICS:
        word = rest[0]
        labels = ["-"] if word == "-" else re.findall(r"[^\W\d_][\d₁']*", word)
    return Spec(name, labels, options, raw)


def draw_shape(spec: Spec, glyphs: GlyphSource, size: float, unit: float, ruled: float = 0.0) -> Box:
    """Shaklni quti qilib chizadi. Noto'g'ri qiymatda ValueError/SyntaxError."""
    sketch = Sketch(glyphs, size, unit, ruled)
    SHAPES[spec.name](sketch, spec)
    return sketch.box()
