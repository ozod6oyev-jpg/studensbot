"""Fizika chizmalari: mexanika, elektr, optika. Hammasi bitta qatorda, kvadrat qavsda yoziladi.

[kuchlar N mg F Fishq]          [qiya tekislik 30 N mg Fishq]    [blok m1 m2 T mg]
[mayatnik l 30 T mg]            [prujina k m F]                  [richag F1 F2 l1 l2]
[otish 45 v0 H L]               [aylanma v a R]                  [zanjir ε,r R1 (R2 | R3) A]
[zaryadlar +Q1 -Q2 r=1,5 m F]   [maydon +Q -Q]                   [magnit]
[linza F=2 d=3]                 [ko'zgu 30]                      [sinish 45 n=1,5]
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable

from daftar.engine.circuit import CONTENT as CIRCUIT_CONTENT
from daftar.engine.circuit import draw_circuit
from daftar.engine.math.units import SYMBOLS
from daftar.engine.sketch import Point, Sketch, Spec, lerp

_VALUE = re.compile(r"^\d+(?:[.,]\d+)?")
_DEGREES = re.compile(r"(?<![\w=.,])(\d+(?:[.,]\d+)?)\s*°?(?=\s|$)")


def _number(text: str) -> float:
    return float(text.replace(",", "."))


def _names(spec: Spec, default: str = "") -> list[str]:
    """Chizmada ko'rsatiladigan kattaliklar nomi (so'z va sonlarsiz)."""
    raw = re.sub(r"\S+\s*=\s*\S+|(?<!\S)[\d.,]+°?(?!\S)", " ", spec.raw)
    names = [word for word in raw.split() if word.lower() not in _WORDS]
    return [_force_name(name) for name in (names or default.split())][:8]


def _force_name(name: str) -> str:
    """`Fishq` → `F_ishq`, `FA` → `F_A`: kuchning turi indeksda."""
    return re.sub(r"^F([a-z][a-z']*|A)$", r"F_\1", name)


def _key(name: str) -> str:
    return name.replace("_", "").replace("'", "").lower()


def _angle(spec: Spec, default: float, low: float, high: float) -> tuple[float, str]:
    """(chiziladigan burchak, yozuvi): `30` → 30°, berilmasa — α."""
    match = _DEGREES.search(spec.raw)
    if match is None:
        return default, "α"
    value = _number(match[1])
    if not 0 < value < 90:
        raise ValueError("burchak 0 va 90 orasida bo'ladi")
    return min(high, max(low, value)), f"{match[1]}°"


# ---------------------------------------------------------------------------- umumiy bo'laklar


def _support(s: Sketch, a: Point, b: Point, side: int = -1) -> None:
    """Qo'zg'almas sirt: chiziq va uning bir tomonida qiya chiziqchalar (`side`: -1 — o'ng qo'l tomonda)."""
    s.line(a, b, 1.1)
    length = math.dist(a, b) or 1.0
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    nx, ny = -uy * side, ux * side
    d = 0.42 * s.unit
    for i in range(1, round(length / (0.7 * s.unit)) + 1):
        x, y = lerp(a, b, (i - 0.35) / round(length / (0.7 * s.unit)))
        s.line((x, y), (x + (nx - ux) * d, y + (ny - uy) * d), 0.6)


def _box(s: Sketch, center: Point, w: float, h: float, angle: float = 0.0) -> None:
    c, d = math.cos(angle), math.sin(angle)
    corners = ((-w / 2, -h / 2), (-w / 2, h / 2), (w / 2, h / 2), (w / 2, -h / 2))
    s.polygon([(center[0] + x * c - y * d, center[1] + x * d + y * c) for x, y in corners])


def _force(s: Sketch, start: Point, angle: float, length: float, name: str, side: int = 0) -> None:
    """Vektor: `start` dan `angle` (radian) tomonga, uchida nomi (`side` — tik vektorda qaysi yonida)."""
    ux, uy = math.cos(angle), math.sin(angle)
    tip = (start[0] + ux * length, start[1] + uy * length)
    s.arrow(start, tip, 1.25)
    half = s.note_width(name) / 2
    if abs(uy) > 0.8:  # tik kuch — nomi yonida
        side = side or (-1 if ux < -0.2 else 1)
        x = tip[0] + side * (0.35 * s.size + half)
        s.note(name, (x, tip[1] - math.copysign(0.15 * s.size, uy)), vector=True)
    else:  # qiya yoki yotiq kuch — nomi strelkaning ustida
        up = 1 if ux > 0 else -1
        x = tip[0] - up * uy * 0.85 * s.size + (ux * half * 0.3 if abs(uy) < 0.1 else -half * 0.6)
        s.note(name, (x, tip[1] + abs(ux) * 0.85 * s.size), vector=True)


def _corner(s: Sketch, at: Point, start: float, end: float, r: float, text: str) -> None:
    """Burchak yoyi va uning o'rtasidagi yozuv (graduslarda)."""
    s.ellipse(at, r, r, start, end)
    middle = math.radians((start + end) / 2)
    reach = r + 0.35 * s.size + 0.32 * s.note_width(text, 0.75)
    s.note(text, (at[0] + reach * math.cos(middle), at[1] + reach * math.sin(middle)), 0.75)


def _between(s: Sketch, a: Point, b: Point, text: str) -> None:
    """O'lcham chizig'i: ikki uchida strelka, ostida qiymati."""
    middle = lerp(a, b, 0.5)
    s.arrow(middle, a, 0.8)
    s.arrow(middle, b, 0.8)
    s.note(text, (middle[0], middle[1] - 0.62 * s.size), 0.85)


# ---------------------------------------------------------------------------- mexanika

_DOWNWARD = frozenset(["mg", "p", "g", "fog", "fogir", "q"])
_UPWARD = frozenset(["n", "fa", "farx", "fel", "fk"])
_BACKWARD = frozenset(["fishq", "fq", "fqar", "fqarsh", "fish"])


def _sorted(names: list[str], resting: bool) -> tuple[dict[str, list[str]], list[str], str]:
    """Kuchlar yo'nalishi bo'yicha, harakat (a, v) va jism belgisi (m)."""
    forces: dict[str, list[str]] = {"up": [], "down": [], "back": [], "ahead": []}
    motion, body = [], ""
    for name in names:
        key = _key(name)
        if re.fullmatch(r"m\d?", key):
            body = name
        elif re.fullmatch(r"[av]\d?", key):
            motion.append(name)
        elif key in _DOWNWARD:
            forces["down"].append(name)
        elif key in _UPWARD or (key[0] == "t" and not resting):
            forces["up"].append(name)
        else:
            forces["back" if key in _BACKWARD else "ahead"].append(name)
    return forces, motion, body


def _body_forces(s: Sketch, spec: Spec) -> None:
    """Jismga ta'sir qiluvchi kuchlar: N bo'lsa — jism sirtda turadi, bo'lmasa — osilgan yoki tushayotgan."""
    names = _names(spec, "N mg F Fishq")
    resting = any(_key(name) == "n" for name in names)
    forces, motion, body = _sorted(names, resting)
    u = s.unit
    middle = (0.0, u)
    if resting:
        _support(s, (-5 * u, 0), (5 * u, 0))
    _box(s, middle, 3 * u, 2 * u)
    s.dot(middle)
    starts = {
        "up": (middle, math.pi / 2, 3.3),
        "down": (middle, -math.pi / 2, 3.3),
        "back": ((-1.5 * u, 0.5 * u), math.pi, 2.7),
        "ahead": ((1.5 * u, u), 0.0, 2.9),
    }
    for side, group in forces.items():
        (x, y), angle, length = starts[side]
        for i, name in enumerate(group):
            step = 0.8 * u * i
            shift = (step, 0.0) if side in ("up", "down") else (0.0, step)
            _force(s, (x + shift[0], y + shift[1]), angle, length * u, name)
    for i, name in enumerate(motion):
        if not resting:  # osilgan jism tik harakat qiladi
            x = (2.6 + 1.6 * i) * u
            s.arrow((x, 0), (x, 2.2 * u))
            s.note(name, (x + 0.6 * s.size, 1.2 * u), vector=True)
            continue
        y = (3.4 + 1.7 * i) * u
        s.arrow((1.6 * u, y), (3.8 * u, y))
        s.note(name, (2.7 * u, y + 0.75 * s.size), vector=True)
    if body:
        s.note(body, (-0.85 * u, 1.4 * u), 0.8)


def _incline(s: Sketch, spec: Spec) -> None:
    """Qiya tekislikdagi jism: og'irlik kuchi tik, N — sirtga perpendikulyar, ishqalanish — sirt bo'ylab."""
    alpha, text = _angle(spec, 30.0, 15.0, 55.0)
    names = _names(spec, "N mg Fishq")
    forces, motion, body = _sorted(names, True)
    u, t = s.unit, math.radians(alpha)
    base = min(10.0, 7 / math.tan(t))
    top = (base * u, base * math.tan(t) * u)
    s.polygon([(0, 0), top, (base * u, 0)])
    _corner(s, (0, 0), 0, alpha, 1.7 * u, text)
    e, n = (math.cos(t), math.sin(t)), (-math.sin(t), math.cos(t))
    foot = lerp((0, 0), top, 0.58)
    middle = (foot[0] + n[0] * 0.8 * u, foot[1] + n[1] * 0.8 * u)
    _box(s, middle, 2.6 * u, 1.6 * u, t)
    s.dot(middle)
    for name in forces["up"]:
        _force(s, middle, t + math.pi / 2, 3 * u, name)
    for name in forces["down"]:
        _force(s, middle, -math.pi / 2, 3.1 * u, name)
    pulled = bool(forces["ahead"])  # yuqoriga tortilsa, ishqalanish pastga qaragan
    for name in forces["ahead"]:
        _force(s, (middle[0] + e[0] * 1.3 * u, middle[1] + e[1] * 1.3 * u), t, 2.7 * u, name)
    for name in forces["back"]:
        side = -1 if pulled else 1
        start = (
            middle[0] + side * e[0] * 1.3 * u - n[0] * 0.4 * u,
            middle[1] + side * e[1] * 1.3 * u - n[1] * 0.4 * u,
        )
        _force(s, start, t + (math.pi if pulled else 0.0), 2.3 * u, name)
    for i, name in enumerate(motion):
        side, lift = (1 if pulled else -1), (2.2 + 1.5 * i) * u
        a = (middle[0] + n[0] * lift + side * e[0] * 1.4 * u, middle[1] + n[1] * lift + side * e[1] * 1.4 * u)
        b = (a[0] + side * e[0] * 2.2 * u, a[1] + side * e[1] * 2.2 * u)
        s.arrow(a, b)
        x, y = lerp(a, b, 0.6)
        s.note(name, (x + n[0] * 0.7 * s.size, y + n[1] * 0.7 * s.size), vector=True)
    if body:
        s.note(body, (middle[0] + e[0] * 0.7 * u, middle[1] + e[1] * 0.7 * u - 0.05 * u), 0.7)


def _pulley(s: Sketch, spec: Spec) -> None:
    """Qo'zg'almas blokka osilgan ikki yuk: `[blok m1 m2 T mg]`."""
    names = _names(spec, "m1 m2")
    masses = [name for name in names if re.fullmatch(r"m\d?", _key(name))] or ["m1", "m2"]
    masses = (masses + ["m2"])[:2]
    pulls = [name for name in names if _key(name)[0] == "t"]
    weights = [name for name in names if _key(name) in _DOWNWARD]
    u, r = s.unit, 1.5
    center = (0.0, -2.2 * u)
    _support(s, (-2.5 * u, 0), (2.5 * u, 0), 1)
    s.line((0, 0), center)
    s.ellipse(center, r * u, r * u, 20, 382)
    s.dot(center)
    for number, (side, bottom) in enumerate(((-1, -6.0), (1, -7.5))):
        x = side * r * u
        s.line((x, center[1]), (x, bottom * u))
        _box(s, (x, (bottom - 0.75) * u), 2.2 * u, 1.5 * u)
        s.note(masses[number], (x, (bottom - 0.75) * u), 0.85)
        for name in pulls[:1]:
            s.arrow((x, bottom * u), (x, (bottom + 1.9) * u), 1.25)
            half = s.note_width(name) / 2
            s.note(name, (x + side * (0.35 * s.size + half), (bottom + 1.6) * u), vector=True)
        for name in weights[:1]:
            label = (name[0] + masses[number][1:] + name[1:]) if name == "mg" else name
            s.arrow((x, (bottom - 1.5) * u), (x, (bottom - 3.4) * u), 1.25)
            half = s.note_width(label) / 2
            s.note(label, (x + side * (0.35 * s.size + half), (bottom - 3.1) * u), vector=True)


def _pendulum(s: Sketch, spec: Spec) -> None:
    """Matematik mayatnik: `[mayatnik l 30 T mg]`."""
    alpha, text = _angle(spec, 30.0, 12.0, 50.0)
    names = _names(spec, "l")
    u, t, length = s.unit, math.radians(alpha), 7.0
    bob = (length * math.sin(t) * u, -length * math.cos(t) * u)
    _support(s, (-2 * u, 0), (2 * u, 0), 1)
    s.line((0, 0), bob)
    s.dashed((0, 0), (0, -(length + 0.6) * u))
    _corner(s, (0, 0), -90, -90 + alpha, 2.2 * u, text)
    s.ellipse(bob, 0.45 * u, 0.45 * u, 20, 382)
    s.ellipse((0, 0), length * u, length * u, -90 - alpha * 0.35, -90 + alpha - 5, dash=True)
    for name in names:
        key = _key(name)
        if key in ("l", "r"):
            x, y = lerp((0, 0), bob, 0.62 if len(names) == 1 else 0.33)
            s.note(
                spec.options.get(name, name),
                (x + 0.65 * s.size * math.cos(t), y + 0.65 * s.size * math.sin(t)),
            )
        elif key[0] == "t" or key == "n":
            _force(s, bob, math.pi / 2 + t, 2.9 * u, name, 1)
        elif key in _DOWNWARD:
            _force(s, (bob[0], bob[1] - 0.45 * u), -math.pi / 2, 2.4 * u, name)


def _coil_points(a: Point, b: Point, amplitude: float, turns: int = 8) -> list[Point]:
    """Prujina o'ramlari `a` dan `b` gacha."""
    length = math.dist(a, b)
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    lead = length * 0.1
    points = [a]
    steps = turns * 8
    for i in range(steps + 1):
        phase = math.tau * turns * i / steps
        along = lead + (length - 2 * lead) * i / steps + amplitude * 0.45 * math.sin(phase * 1.0) * 0.9
        across = amplitude * math.sin(phase + math.pi / 2) - amplitude * (1 if i in (0, steps) else 0)
        points.append((a[0] + ux * along - uy * across, a[1] + uy * along + ux * across))
    return [*points, b]


def _spring(s: Sketch, spec: Spec) -> None:
    """Prujina va yuk: gorizontal yoki `osma` (shiftga osilgan)."""
    hanging = "osma" in spec.raw.lower().split() or "osilgan" in spec.raw.lower().split()
    names = _names(spec, "k m")
    forces, motion, body = _sorted([n for n in names if _key(n) not in ("k", "x")], not hanging)
    stiffness = next((n for n in names if _key(n) == "k"), "")
    u = s.unit
    if hanging:
        _support(s, (-2 * u, 0), (2 * u, 0), 1)
        s.curve(_coil_points((0, 0), (0, -5 * u), 0.5 * u))
        middle = (0.0, -6 * u)
        s.note(stiffness, (-1.15 * u, -2.5 * u))
    else:
        _support(s, (0, 3 * u), (0, 0), -1)
        _support(s, (0, 0), (11 * u, 0))
        s.curve(_coil_points((0, u), (5 * u, u), 0.5 * u))
        middle = (6.5 * u, u)
        s.note(stiffness, (2.5 * u, 2.2 * u))
    _box(s, middle, 3 * u, 2 * u)
    if body or not (forces["up"] or forces["down"]):
        s.note(
            body or "m", (middle[0] - (0.75 * u if forces["down"] or forces["up"] else 0), middle[1]), 0.85
        )
    for name in forces["up"]:
        _force(s, (middle[0] + (1.1 * u if hanging else 0), middle[1] + u), math.pi / 2, 2.3 * u, name)
    for name in forces["down"]:
        _force(s, middle, -math.pi / 2, 3.1 * u, name)
    for name in forces["ahead"]:
        _force(s, (middle[0] + 1.5 * u, middle[1]), 0.0, 2.6 * u, name)
    for name in forces["back"]:
        _force(s, (middle[0] - 1.5 * u, 0.4 * u), math.pi, 2.3 * u, name)
    for name in motion:
        s.arrow((middle[0], middle[1] + 1.9 * u), (middle[0] + 2.2 * u, middle[1] + 1.9 * u))
        s.note(name, (middle[0] + 1.1 * u, middle[1] + 1.9 * u + 0.75 * s.size), vector=True)


def _lever(s: Sketch, spec: Spec) -> None:
    """Richag: `[richag F1 F2 l1 l2]` — tayanch nuqtasi, yelkalar va uchlardagi kuchlar."""
    names = _names(spec, "F1 F2 l1 l2")
    pulls = [n for n in names if _key(n)[0] in "fpmq"][:2] or ["F1", "F2"]
    arms = [n for n in names if _key(n)[0] in "ld"][:2] or ["l1", "l2"]
    u = s.unit
    left, right = -4.0 * u, 7.0 * u
    s.line((left, 0), (right, 0), 1.5)
    s.polygon([(0, -0.05 * u), (-0.75 * u, -1.4 * u), (0.75 * u, -1.4 * u)])
    _support(s, (-1.6 * u, -1.4 * u), (1.6 * u, -1.4 * u))
    s.label("O", (0, 0.75 * u), 0.8)
    for x, name, length in zip((left, right), pulls, (3.4, 2.2), strict=False):
        _force(s, (x, 0), -math.pi / 2, length * u, name)
    for x, name in zip((left / 2, right / 2), arms, strict=False):
        s.note(name, (x, 0.75 * u), 0.9)


def _projectile(s: Sketch, spec: Spec) -> None:
    """Burchak ostida (`[otish 45 v0 H L]`) yoki `gorizontal` otilgan jism yo'li."""
    names = _names(spec, "v0 H L")
    speed = next((n for n in names if _key(n)[0] == "v"), "")
    height = next((n for n in names if _key(n)[0] == "h"), "")
    far = next((n for n in names if _key(n)[0] in "lsx"), "")
    u = s.unit
    if "gorizontal" in spec.raw.lower():
        reach, top = 9.0, 5.0
        path = [(reach * i / 24, top * (1 - (i / 24) ** 2)) for i in range(25)]
        s.arrow((0, 0), (0, (top + 1.6) * u))
        _force(s, (0, top * u), 0.0, 3 * u, speed or "v0")
        s.note(height, (-0.75 * s.size, top / 2 * u))
    else:
        alpha, text = _angle(spec, 45.0, 20.0, 75.0)
        slope = math.tan(math.radians(alpha))
        reach = min(12.0, 22 / slope)
        top = reach * slope / 4
        path = [(reach * i / 30, reach * slope * i / 30 * (1 - i / 30)) for i in range(31)]
        s.arrow((0, 0), (0, max(top + 1.4, 3.2) * u))
        t = math.radians(alpha)
        tip = (3.1 * u * math.cos(t), 3.1 * u * math.sin(t))
        s.arrow((0, 0), tip, 1.25)
        s.note(speed or "v0", (tip[0] - 0.3 * s.size, tip[1] + 0.8 * s.size), vector=True)
        _corner(s, (0, 0), 0, alpha, 1.3 * u, text)
        if height:
            s.dashed((reach / 2 * u, 0), (reach / 2 * u, top * u))
            s.note(height, (reach / 2 * u + 0.6 * s.size, top * 0.45 * u))
    s.curve([(x * u, y * u) for x, y in path], 1.15)
    s.arrow((0, 0), ((reach + 1.5) * u, 0))
    s.label("x", ((reach + 1.4) * u, -0.6 * s.size))
    s.label(
        "y", (-0.6 * s.size, max(top + 1.4, 3.2) * u if "gorizontal" not in spec.raw else (top + 1.5) * u)
    )
    if far:
        s.note(far, (reach / 2 * u, -0.65 * s.size))


def _circular(s: Sketch, spec: Spec) -> None:
    """Aylana bo'ylab harakat: tezlik urinma bo'ylab, tezlanish markazga."""
    names = _names(spec, "v a R")
    u, r = s.unit, 4.0
    s.ellipse((0, 0), r * u, r * u, 15, 377)
    s.dot((0, 0))
    s.label("O", (-0.5 * s.size, -0.55 * s.size), 0.8)
    t = math.radians(40)
    point = (r * u * math.cos(t), r * u * math.sin(t))
    s.dot(point)
    for name in names:
        key = _key(name)
        if key[0] == "v":
            tip = (point[0] - 3.2 * u * math.sin(t), point[1] + 3.2 * u * math.cos(t))
            s.arrow(point, tip, 1.25)
            s.note(name, (tip[0] + 0.2 * s.size, tip[1] + 0.75 * s.size), vector=True)
        elif key[0] in "af":
            tip = lerp(point, (0, 0), 0.55)
            s.arrow(point, tip, 1.25)
            s.note(name, (tip[0] - 0.35 * s.size, tip[1] + 0.75 * s.size), vector=True)
        elif key[0] == "r":
            end = (r * u * math.cos(math.radians(-35)), r * u * math.sin(math.radians(-35)))
            s.line((0, 0), end)
            s.note(name, (end[0] * 0.5 + 0.3 * s.size, end[1] * 0.5 + 0.55 * s.size))
        elif key[0] in "ωw":
            s.ellipse((0, 0), 1.5 * u, 1.5 * u, 110, 200)
            s.arrow((-1.42 * u, 0.0), (-1.4 * u, -0.6 * u))
            s.note("ω", (-2.2 * u, 0.8 * u))


# ---------------------------------------------------------------------------- elektr va magnit

_CHARGE = re.compile(r"(?<!\S)([+\-−–])\s*([^\W\d_]\d?'?)?(?!\S)")
_DISTANCE = re.compile(
    r"(?<!\S)([rdalR]\d?)(?:\s*=\s*(\d+(?:[.,]\d+)?)(?:\s*(mm|sm|cm|dm|m|km|mkm|nm)(?!\w))?)?(?!\S)"
)


def _charge(s: Sketch, at: Point, positive: bool) -> None:
    r, d = 0.6 * s.unit, 0.3 * s.unit
    s.ellipse(at, r, r, 20, 382)
    s.line((at[0] - d, at[1]), (at[0] + d, at[1]), 1.2)
    if positive:
        s.line((at[0], at[1] - d), (at[0], at[1] + d), 1.2)


def _read_charges(spec: Spec, limit: int) -> list[tuple[bool, str]]:
    found = [(sign == "+", name) for sign, name in _CHARGE.findall(spec.raw)]
    if not found or len(found) > limit:
        raise ValueError("zaryadlar ishorasi bilan yoziladi: +Q1 -Q2")
    return found


def _charges(s: Sketch, spec: Spec) -> None:
    """Nuqtaviy zaryadlar: bir chiziqda, `uchburchak` yoki `kvadrat` uchlarida; F — o'zaro ta'sir kuchi."""
    charges = _read_charges(spec, 4)
    distances = [f"{n} = {v} {unit}".strip() if v else n for n, v, unit in _DISTANCE.findall(spec.raw)]
    words = [word for word in spec.raw.split() if "=" not in word]
    u = s.unit
    corner = {
        "uchburchak": [(0.0, 0.0), (3.5, 6.0), (7.0, 0.0)],
        "kvadrat": [(0.0, 0.0), (0.0, 6.0), (6.0, 6.0), (6.0, 0.0)],
    }
    shape = next((corner[word] for word in words if word in corner), None)
    if shape is not None:
        places = [(x * u, y * u) for x, y in shape]
        center = (sum(x for x, _ in places) / len(places), sum(y for _, y in places) / len(places))
        for i, a in enumerate(places):
            b = places[(i + 1) % len(places)]
            length = math.dist(a, b)
            s.line(lerp(a, b, 0.6 * u / length), lerp(b, a, 0.6 * u / length))
        for place, (positive, name) in zip(places, (charges * 4)[: len(places)], strict=False):
            _charge(s, place, positive)
            away = math.dist(place, center)
            s.note(name, lerp(center, place, 1 + 1.25 * u / away))
        if distances:
            s.note(distances[0], (places[-1][0] / 2, -0.65 * s.size), 0.9)
        return
    gap = (8 if "F" in words or "E" in words else 6) * u
    for i, (positive, name) in enumerate(charges):
        _charge(s, (i * gap, 0), positive)
        s.note(name, (i * gap, 1.45 * u))
        if i and (text := distances[i - 1] if i <= len(distances) else ""):
            _between(s, ((i - 1) * gap, -1.3 * u), (i * gap, -1.3 * u), text)
        if i and "F" not in words:
            s.dashed(((i - 1) * gap + 0.6 * u, 0), (i * gap - 0.6 * u, 0))
    middle = (gap / 2, 0.0)
    if "F" in words and len(charges) == 2:
        apart = charges[0][0] == charges[1][0]
        for x, side in ((0.0, -1 if apart else 1), (gap, 1 if apart else -1)):
            _force(s, (x + side * 0.6 * u, 0), 0.0 if side > 0 else math.pi, 1.9 * u, "F")
    if "A" in words and len(charges) == 2:
        s.dot(middle)
        s.label("A", (middle[0], 0.8 * u), 0.8)
    if "E" in words and len(charges) == 2 and charges[0][0] != charges[1][0]:
        _force(s, middle, 0.0 if charges[0][0] else math.pi, 1.9 * u, "E")


def _field(s: Sketch, spec: Spec) -> None:
    """Elektr maydon kuch chiziqlari: bitta yoki ikkita zaryad, `jinsli` — bir jinsli maydon."""
    u = s.unit
    if "jinsli" in spec.raw.lower():
        for i in range(4):
            y = i * 1.5 * u
            s.arrow((0, y), (4.6 * u, y))
            s.line((4.5 * u, y), (8 * u, y))
        name = next((n for n in _names(spec) if n in "EB"), "E")
        s.note(name, (8.7 * u, 2.25 * u), vector=True)
        return
    charges = _read_charges(spec, 2) if spec.raw.strip() else [(True, "Q")]
    if len(charges) == 1:
        positive, name = charges[0]
        _charge(s, (0, 0), positive)
        for i in range(12):
            t = math.tau * i / 12
            near, far = ((k * u * math.cos(t), k * u * math.sin(t)) for k in (0.65, 4.2))
            start, end = (near, far) if positive else (far, near)
            middle = lerp(start, end, 0.6)
            s.arrow(start, middle)
            s.line(middle, end)
        s.note(name, (2.1 * u, 0.55 * u), 0.75)
        return
    places = [(-3.0, 0.0), (3.0, 0.0)]
    signs = [1 if positive else -1 for positive, _ in charges]
    for place, (positive, name) in zip(places, charges, strict=True):
        _charge(s, (place[0] * u, 0), positive)
        s.note(name, (place[0] * u, -1.35 * u), 0.8)
    for number, sign in enumerate(signs):
        outward = sign > 0
        for i in range(12):
            t = math.tau * (i + 0.5) / 12
            path = _trace(places, signs, number, t, sign)
            if not outward and sum(signs) == 0 and math.dist(path[-1], places[1 - number]) < 0.7:
                continue  # bu chiziq musbat zaryaddan boshlab chizilgan
            points = [(x * u, y * u) for x, y in path[::4]] + [(path[-1][0] * u, path[-1][1] * u)]
            s.curve(points)
            k = len(path) // 2
            if k > 6:
                a, b = path[k - 6], path[k]
                a, b = (a, b) if outward else (b, a)
                s.arrow((a[0] * u, a[1] * u), (b[0] * u, b[1] * u))


def _trace(places: list[Point], signs: list[int], number: int, angle: float, way: int) -> list[Point]:
    """Kuch chizig'i: maydon yo'nalishi bo'ylab mayda qadamlar bilan."""
    x, y = places[number][0] + 0.65 * math.cos(angle), places[number][1] + 0.65 * math.sin(angle)
    path = [(x, y)]
    for _ in range(140):
        ex = ey = 0.0
        for (px, py), sign in zip(places, signs, strict=True):
            r = math.hypot(x - px, y - py) or 1e-6
            ex += sign * (x - px) / r**3
            ey += sign * (y - py) / r**3
        size = math.hypot(ex, ey)
        if size < 1e-9:
            break
        x, y = x + way * 0.15 * ex / size, y + way * 0.15 * ey / size
        if abs(x) > 7.5 or abs(y) > 4.2:
            break
        path.append((x, y))
        if any(math.hypot(x - px, y - py) < 0.62 for i, (px, py) in enumerate(places) if i != number):
            break
    return path


def _magnet(s: Sketch, spec: Spec) -> None:
    """Tasma magnit va uning kuch chiziqlari (N dan S ga)."""
    u = s.unit
    s.polygon([(-3 * u, -0.8 * u), (-3 * u, 0.8 * u), (3 * u, 0.8 * u), (3 * u, -0.8 * u)])
    s.line((0, -0.8 * u), (0, 0.8 * u))
    s.label("N", (-1.5 * u, 0))
    s.label("S", (1.5 * u, 0))
    for side in (1, -1):
        for k in (1, 2):
            a, b = (2.6 + 0.9 * k) * u, 1.35 * k * u
            points = [
                (-a * math.cos(math.pi * i / 16), side * (0.55 * u + b * math.sin(math.pi * i / 16)))
                for i in range(17)
            ]
            s.curve([(-3 * u, side * 0.3 * u), *points, (3 * u, side * 0.3 * u)])
            s.arrow((points[7][0], points[8][1]), (points[9][0], points[8][1]))


# ---------------------------------------------------------------------------- optika


def _lens(s: Sketch, spec: Spec) -> None:
    """Yupqa linzada tasvir yasash: `[linza F=2 d=3]`, `sochuvchi` — sochuvchi linza."""
    focus, far = spec.number("F", "f") or 2.0, spec.number("d") or 3.0
    spreading = "sochuvchi" in spec.raw.lower()
    signed = -focus if spreading else focus
    if abs(far - focus) < 1e-6 and not spreading:
        raise ValueError("jism fokusda: tasvir cheksizlikda")
    image = signed * far / (far - signed)
    grow = abs(image / far)
    if max(far, abs(image)) > 40 * focus or focus > 40 * far:
        raise ValueError("masofalar nisbati juda katta")
    u = s.unit
    k = min(11 / max(far, 2 * focus), 13 / max(abs(image), 2 * focus)) * u
    height = min(3.0, 5.0 / max(grow, 0.01)) * u
    height = max(height, 0.6 * u)
    left, right = -max(far, 2 * focus) * k - 1.2 * u, max(image, 2 * focus) * k + 1.6 * u
    half = max(height, height * grow if grow < 3 else 0) + 1.2 * u

    def beam(start: Point, slope: float, dx: float) -> None:
        """Linzadan o'tgan nur; varaqdan juda uzoqqa ketib qolmaydi."""
        room = (half - math.copysign(start[1], slope)) / abs(slope) if slope else dx
        dx = min(dx, max(room, u))
        s.line(start, (start[0] + dx, start[1] + slope * dx), 0.9)

    s.line((left, 0), (right, 0), 0.9)
    s.line((0, -half), (0, half), 1.15)
    for side in (1, -1):
        for wing in (1, -1):
            tip = side * half
            s.line((0, tip), (wing * 0.4 * u, tip + side * (0.4 if spreading else -0.4) * u), 1.15)
    for i in (-2, -1, 1, 2):
        x = i * focus * k
        s.line((x, -0.16 * u), (x, 0.16 * u))
        s.label("F" if abs(i) == 1 else "2F", (x, -0.62 * s.size), 0.72)
    top, tip = (-far * k, height), (image * k, -image / far * height)
    s.arrow((top[0], 0), top, 1.3)
    s.label("A", (top[0] - 0.5 * s.size, top[1]), 0.8)
    s.label("B", (top[0] - 0.5 * s.size, -0.45 * s.size), 0.8)
    entry = (0.0, height)
    s.line(top, entry, 0.9)
    end = right - 0.6 * u
    slope = -height / (signed * k)
    center = -height / (far * k)
    if image > 0:
        beam(entry, slope, tip[0] * 1.12)
        beam(top, center, tip[0] * 1.12 - top[0])
        s.arrow((tip[0], 0), tip, 1.3)
    else:
        beam(entry, slope, end)
        beam(top, center, end - top[0])
        s.dashed(entry, tip if not spreading else (signed * k, 0.0))
        if not spreading:
            s.dashed(top, tip)
        s.arrow((tip[0], 0), tip, 1.3)
    shift = 0.55 * s.size * (1 if image > 0 else -1)
    s.label("A'", (tip[0] + shift, tip[1]), 0.8)
    s.label("B'", (tip[0] + shift, 0.45 * s.size if image > 0 else -0.45 * s.size), 0.8)


def _ray(s: Sketch, a: Point, b: Point) -> None:
    """Nur: o'rtasida yo'nalish strelkasi."""
    middle = lerp(a, b, 0.55)
    s.arrow(a, middle)
    s.line(middle, b)


def _mirror(s: Sketch, spec: Spec) -> None:
    """Yassi ko'zgudan qaytish: tushish burchagi qaytish burchagiga teng."""
    alpha, text = _angle(spec, 40.0, 15.0, 70.0)
    u, t = s.unit, math.radians(alpha)
    _support(s, (-5 * u, 0), (5 * u, 0))
    s.dashed((0, 0), (0, 5.2 * u))
    length = min(5.6, 5 / math.cos(t), 5 / math.sin(t))
    x, y = length * math.sin(t) * u, length * math.cos(t) * u
    _ray(s, (-x, y), (0, 0))
    _ray(s, (0, 0), (x, y))
    _corner(s, (0, 0), 90, 90 + alpha, 1.7 * u, text)
    _corner(s, (0, 0), 90, 90 - alpha, 2.0 * u, text if text != "α" else "β")


def _refraction(s: Sketch, spec: Spec) -> None:
    """Yorug'likning sinishi: `[sinish 45 n=1,5]` yoki `[sinish 45 n1=1 n2=1,5]`."""
    alpha, text = _angle(spec, 45.0, 10.0, 75.0)
    first, second = spec.number("n1") or 1.0, spec.number("n2", "n") or 1.5
    match = _DEGREES.search(spec.raw)
    ratio = math.sin(math.radians(_number(match[1]) if match else alpha)) * first / second
    u, t = s.unit, math.radians(alpha)
    s.line((-5.5 * u, 0), (5.5 * u, 0), 1.2)
    s.dashed((0, -4.5 * u), (0, 4.5 * u))
    length = min(5.0, 4.3 / math.cos(t), 5 / math.sin(t))
    start = (-length * math.sin(t) * u, length * math.cos(t) * u)
    _ray(s, start, (0, 0))
    _corner(s, (0, 0), 90, 90 + alpha, 1.6 * u, text)
    names = (spec.options.get("n1"), spec.options.get("n2") or spec.options.get("n"))
    for name, value, y in zip(("n1", "n2"), names, (0.9, -0.9), strict=True):
        s.note(f"{name} = {value}" if value else name, (4.2 * u, y * u), 0.85)
    if ratio >= 1:  # to'la ichki qaytish
        _ray(s, (0, 0), (-start[0], start[1]))
        _corner(s, (0, 0), 90, 90 - alpha, 1.9 * u, text)
        return
    beta = math.asin(ratio)
    reach = 4.8
    _ray(s, (0, 0), (reach * math.sin(beta) * u, -reach * math.cos(beta) * u))
    shown = "β" if match is None or not names[1] else f"{math.degrees(beta):.0f}°"
    _corner(s, (0, 0), -90, -90 + math.degrees(beta), 2.0 * u, shown)


PHYSICS: dict[str, Callable[[Sketch, Spec], None]] = {
    "kuchlar": _body_forces,
    "qiya": _incline,
    "blok": _pulley,
    "mayatnik": _pendulum,
    "prujina": _spring,
    "richag": _lever,
    "otish": _projectile,
    "aylanma": _circular,
    "zaryadlar": _charges,
    "zaryad": _charges,
    "maydon": _field,
    "magnit": _magnet,
    "zanjir": lambda s, spec: draw_circuit(s, spec.raw),
    "linza": _lens,
    "ko'zgu": _mirror,
    "sinish": _refraction,
}

_WORDS = frozenset(
    ["tekislik", "osma", "osilgan", "gorizontal", "burchak", "ostida", "uchburchak", "kvadrat", "sochuvchi",
     "yig'uvchi", "jinsli", "bir", "harakat"]
)  # fmt: skip
_UNITS = "|".join(re.escape(unit) for unit in sorted(SYMBOLS, key=len, reverse=True))
_ITEM = (
    rf"(?:{'|'.join(sorted(_WORDS))}|[+\-−–]?[^\W\d_]?\d?'?|[+\-−–]?[^\W\d_]\d?_[\w']{{1,7}}|F[a-z][a-z']{{0,6}}|FA|mg"
    rf"|(?:[^\W\d_]\d?\s*=\s*)?\d+(?:[.,]\d+)?°?|{_UNITS})"
)
_ITEMS = re.compile(rf"^(?:{_ITEM}(?:\s+{_ITEM})*)?$")
"""Chizma buyrug'i ichida faqat nomlar, sonlar va kalit so'zlar bo'ladi — aks holda bu oddiy matn."""

PHYSICS_CONTENT = {name: _ITEMS for name in PHYSICS} | {
    "zanjir": CIRCUIT_CONTENT,
    "qiya": re.compile(rf"^tekislik(?:\s+{_ITEM})*$"),
}
