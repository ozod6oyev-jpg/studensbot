"""Elektr zanjiri: `[zanjir ε,r R1 (R2 | R3 R4) A K]`.

Yonma-yon yozilganlar — ketma-ket, qavs ichida `|` bilan ajratilganlar — parallel ulangan.
Harfi elementni bildiradi: R — qarshilik, C — kondensator, L — g'altak, A — ampermetr, V — voltmetr,
K — kalit, ε yoki E — tok manbai, U — qisqichlar, H — chiroq, D — diod, I — tok yo'nalishi.
Manba pastki simda, qolganlari ustki simda turadi; manba berilmasa — ochiq uchli zanjir bo'lagi.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from daftar.engine.math.units import SOURCE
from daftar.engine.sketch import Point, Sketch

_TOKEN = re.compile(
    rf"(?P<name>[εEUIRCLAVKHD]\d{{0,2}}'?(?:_\w+)?)(?P<inner>\s*[,;]\s*r\d?)?"
    rf"(?:\s*=\s*(?P<value>\d+(?:[.,]\d+)?(?:\s*{SOURCE})?))?"
    r"|(?P<extra>r\d?\s*=\s*\d+(?:[.,]\d+)?(?:\s*Om)?)"
    r"|(?P<mark>\|\|?|[()])|(?P<skip>[-—–,;\s]+)|(?P<bad>.)"
)
CONTENT = re.compile(r"^(?=.*[RCLUEAVHKDε])(?!.*[a-zʻʼ']{4})[\wεΩ\s()|,;.=—–-]+$")
MAX_ELEMENTS = 14
MAX_LENGTH = 26


@dataclass
class Element:
    name: str
    value: str = ""
    size: tuple[float, float, float] = (4, 1.6, 0.7)
    """(uzunligi, simdan tepasi, simdan pasti) — katakda."""


@dataclass
class Series:
    items: list[Element | Parallel] = field(default_factory=list)


@dataclass
class Parallel:
    branches: list[Series] = field(default_factory=list)


Part = Element | Series | Parallel


def _read(raw: str) -> Series:
    root = Series()
    stack: list[Series | Parallel] = [root]
    last: Element | None = None
    count = 0
    for match in _TOKEN.finditer(raw):
        if match["bad"]:
            raise ValueError("zanjir tushunarsiz")
        current = stack[-1]
        assert isinstance(current, Series)
        if match["name"]:
            count += 1
            inner = re.sub(r"\s", "", match["inner"] or "").replace(";", ",").replace(",", ", ")
            last = Element(match["name"].replace("E", "ε") + inner, match["value"] or "")
            current.items.append(last)
        elif match["extra"]:
            if last is None:
                raise ValueError("ichki qarshilik manbadan keyin yoziladi")
            last.value += (", " if last.value else "") + match["extra"]
        elif match["mark"] == "(":
            group = Parallel([Series()])
            current.items.append(group)
            stack += [group, group.branches[0]]
        elif match["mark"] == ")":
            if len(stack) < 3:
                raise ValueError("ortiqcha qavs")
            del stack[-2:]
        elif match["mark"]:
            if len(stack) < 3:
                raise ValueError("parallel ulash qavs ichida yoziladi")
            group = stack[-2]
            assert isinstance(group, Parallel)
            group.branches.append(Series())
            stack[-1] = group.branches[-1]
    if len(stack) != 1 or not 0 < count <= MAX_ELEMENTS:
        raise ValueError("zanjir tushunarsiz")
    return root


# ---------------------------------------------------------------------------- o'lchash


def _measure(s: Sketch, part: Part) -> tuple[float, float, float]:
    match part:
        case Element():
            kind = part.name[0]
            text = max(s.note_width(part.name, 0.85), s.note_width(part.value, 0.75)) / s.unit
            length = {"R": 4, "L": 4, "I": 2}.get(kind, 3)
            down = {"C": 0.9, "ε": 0.9, "R": 0.6}.get(kind, 0.8)
            part.size = (
                max(length, math.ceil(text + 0.6)),
                {"I": 1.5, "K": 1.7, "U": 1.2, "C": 2.1, "ε": 2.1}.get(kind, 1.8),
                down + (0.9 if part.value else 0.0),
            )
            return part.size
        case Series():
            sizes = [_measure(s, item) for item in part.items] or [(2.0, 0.4, 0.4)]
            return sum(w for w, _, _ in sizes), max(u for _, u, _ in sizes), max(d for _, _, d in sizes)
        case Parallel():
            sizes = [_measure(s, branch) for branch in part.branches]
            offsets = _offsets(sizes)
            return (
                max(w for w, _, _ in sizes) + 2,
                offsets[0] + sizes[0][1],
                sizes[-1][2] - offsets[-1],
            )


def _offsets(sizes: list[tuple[float, float, float]]) -> list[int]:
    """Parallel tarmoqlarning umumiy simga nisbatan balandligi (butun katakda, tepadan pastga)."""
    heights = [0]
    for (_, _, down), (_, up, _) in zip(sizes, sizes[1:], strict=False):
        heights.append(heights[-1] - max(2, math.ceil(down + up - 0.15)))
    middle = round(heights[-1] / 2)
    return [h - middle for h in heights]


# ---------------------------------------------------------------------------- chizish


def _wire(s: Sketch, *points: Point) -> None:
    for a, b in zip(points, points[1:], strict=False):
        if math.dist(a, b) > 0.5:
            s.line(a, b)


def _draw(s: Sketch, part: Part, x: float, y: float) -> None:
    """`x`, `y` — bo'lakning chap uchi (katakda)."""
    u = s.unit
    match part:
        case Element():
            _element(s, part, x, y)
        case Series():
            for item in part.items:
                _draw(s, item, x, y)
                x += _measure(s, item)[0]
        case Parallel():
            sizes = [_measure(s, branch) for branch in part.branches]
            width = max(w for w, _, _ in sizes)
            levels = [y + offset for offset in _offsets(sizes)]
            ends = (x + 1, x + 1 + width)
            _wire(s, (x * u, y * u), (ends[0] * u, y * u))
            _wire(s, (ends[1] * u, y * u), ((ends[1] + 1) * u, y * u))
            for end in ends:
                _wire(s, (end * u, levels[0] * u), (end * u, levels[-1] * u))
                s.dot((end * u, y * u))
            for branch, (w, _, _), level in zip(part.branches, sizes, levels, strict=True):
                start = ends[0] + math.floor((width - w) / 2)
                _wire(s, (ends[0] * u, level * u), (start * u, level * u))
                _wire(s, ((start + w) * u, level * u), (ends[1] * u, level * u))
                if branch.items:
                    _draw(s, branch, start, level)
                else:
                    _wire(s, (start * u, level * u), ((start + w) * u, level * u))


def _element(s: Sketch, element: Element, x: float, y: float) -> None:
    u = s.unit
    length, up, down = element.size
    a, b, middle, level = x * u, (x + length) * u, (x + length / 2) * u, y * u
    half = _BODIES[element.name[0]](s, middle, level)
    _wire(s, (a, level), (middle - half, level))
    _wire(s, (middle + half, level), (b, level))
    if element.name[0] in "AV" and not element.name[1:]:
        s.label(element.name, (middle, level), 0.75)
    else:
        s.note(element.name, (middle, level + (up - 0.62) * u), 0.85)
    if element.value:
        s.note(element.value, (middle, level - (down - 0.35) * u), 0.75)


def _resistor(s: Sketch, x: float, y: float) -> float:
    w, h = s.unit, 0.4 * s.unit
    s.polygon([(x - w, y - h), (x - w, y + h), (x + w, y + h), (x + w, y - h)])
    return w


def _capacitor(s: Sketch, x: float, y: float) -> float:
    gap = 0.2 * s.unit
    for side in (-gap, gap):
        s.line((x + side, y - 0.75 * s.unit), (x + side, y + 0.75 * s.unit), 1.2)
    return gap


def _battery(s: Sketch, x: float, y: float) -> float:
    gap = 0.18 * s.unit
    s.line((x - gap, y - 0.85 * s.unit), (x - gap, y + 0.85 * s.unit))
    s.line((x + gap, y - 0.42 * s.unit), (x + gap, y + 0.42 * s.unit), 2.0)
    return gap


def _coil(s: Sketch, x: float, y: float) -> float:
    r = 0.36 * s.unit
    for i in range(4):
        s.ellipse((x + (2 * i - 3) * r, y), r, r, 180, 0)
    return 4 * r


def _round(s: Sketch, x: float, y: float) -> float:
    r = 0.66 * s.unit
    s.ellipse((x, y), r, r, 20, 382)
    return r


def _lamp(s: Sketch, x: float, y: float) -> float:
    r = _round(s, x, y)
    d = r * 0.7
    s.line((x - d, y - d), (x + d, y + d), 0.9)
    s.line((x - d, y + d), (x + d, y - d), 0.9)
    return r


def _switch(s: Sketch, x: float, y: float) -> float:
    w = 0.7 * s.unit
    s.dot((x - w, y))
    s.dot((x + w, y))
    s.line((x - w, y), (x + w * 0.85, y + 0.75 * s.unit))
    return w


def _terminals(s: Sketch, x: float, y: float) -> float:
    w = 0.75 * s.unit
    s.ring((x - w, y))
    s.ring((x + w, y))
    return w + 0.13 * s.unit


def _diode(s: Sketch, x: float, y: float) -> float:
    w = 0.45 * s.unit
    s.polygon([(x - w, y - w), (x - w, y + w), (x + w, y)])
    s.line((x + w, y - w), (x + w, y + w))
    return w


def _current(s: Sketch, x: float, y: float) -> float:
    s.arrow((x - 0.6 * s.unit, y), (x + 0.45 * s.unit, y))
    return 0.0


_BODIES: dict[str, Callable[[Sketch, float, float], float]] = {
    "R": _resistor,
    "C": _capacitor,
    "ε": _battery,
    "L": _coil,
    "A": _round,
    "V": _round,
    "H": _lamp,
    "K": _switch,
    "U": _terminals,
    "D": _diode,
    "I": _current,
}


def draw_circuit(s: Sketch, raw: str) -> None:
    root = _read(raw)
    u = s.unit
    sources = [item for item in root.items if isinstance(item, Element) and item.name[0] in "εU"]
    top = Series([item for item in root.items if item not in sources])
    if not sources or not top.items:  # manbasiz bo'lak: ikki uchi ochiq
        length = _measure(s, root)[0]
        _draw(s, root, 0, 0)
        s.ring((-0.13 * u, 0))
        s.ring((length * u + 0.13 * u, 0))
        return
    bottom = Series(list(sources))
    while _measure(s, top)[0] > MAX_LENGTH and isinstance(top.items[-1], Element) and len(top.items) > 2:
        bottom.items.append(top.items.pop())
    (length, _, down), (below, up, _) = _measure(s, top), _measure(s, bottom)
    width = max(length, below) + 2
    floor = -math.ceil(down + up + 0.3)
    for part, size, level in ((top, length, 0), (bottom, below, floor)):
        start = math.floor((width - size) / 2)
        _wire(s, (0, level * u), (start * u, level * u))
        _wire(s, ((start + size) * u, level * u), (width * u, level * u))
        _draw(s, part, start, level)
    for x in (0, width):
        _wire(s, (x * u, 0), (x * u, floor * u))
