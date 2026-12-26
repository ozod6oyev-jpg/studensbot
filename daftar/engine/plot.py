"""Koordinata chizmalari: grafik, vektorlar, nuqtalar, fazo, son o'qi va birlik aylana.

[jarayon 1(1;4) 2(3;4) 3(3;1) 1-2-3-1]    [grafik (1;2) (2;4) to'g'ri o'qlar=t,s;S,m]
[grafik y=x^2 y=x+2 x=-3..3 soha=-1..2]    [vektor a=(3;2) b=(-1;2) yig'indi]
[koordinata A(1;1) B(4;1) C(2;3) ABC]      [fazo A(2;3;4) a=(1;2;2)]
[o'q (-2;5] x>7]   [o'q -2 (3) + - +]      [birlik aylana 60]
"""

from __future__ import annotations

import ast
import contextlib
import itertools
import math
import re
from collections.abc import Callable

from daftar.engine.math.units import pretty
from daftar.engine.sketch import Point, Sketch, Spec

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


_POWERS = str.maketrans({"²": "^2", "³": "^3", "·": "*", "×": "*", "−": "-", "–": "-", ",": ".", "π": "pi"})
_CALLED = "|".join(sorted(_FUNCTIONS, key=len, reverse=True))


def _python_source(source: str, variable: str) -> str:
    """Chatdagi yozuv (`2x²`, `|x - 1|`, `√x`, `sin 2x`, `x(x-1)`) — hisoblanadigan ifodaga."""
    text = source.translate(_POWERS)
    text = re.sub(r"\|([^|]+)\|", r"abs(\1)", text)
    text = re.sub(r"√\s*(\d+(?:\.\d+)?|[A-Za-z])", r"sqrt(\1)", text).replace("√", "sqrt")
    text = re.sub(rf"\b({_CALLED})\s*(\d*[A-Za-z]\b|\d+)(?!\s*\()", r"\1(\2)", text)
    text = re.sub(rf"(?<![A-Za-z])({re.escape(variable)})\s*(?=\(|(?:{_CALLED})\b)", r"\1*", text)
    return re.sub(r"(\d|\))\s*(?=[A-Za-z(])", r"\1*", text.replace("^", "**"))


def compile_function(source: str, variable: str = "x") -> Callable[[float], float]:
    """`2x^2 - sin(x)` → funksiya. Faqat arifmetika va ma'lum funksiyalar (eval ishlatilmaydi)."""
    if len(source) > 120:
        raise ValueError("ifoda juda uzun")
    text = _python_source(source, variable)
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


def _tick(value: float) -> str:
    return f"{value:g}".replace(".", ",")


class Axes:
    """Belgilangan x va y o'qlari: strelkalar, bo'linmalar va sonlar."""

    def __init__(
        self, s: Sketch, xs: Point, ys: Point, names: tuple[str, str] = ("x", "y"), equal: bool = False
    ) -> None:
        self.s = s
        (x0, x1), (y0, y1) = xs, ys
        x0, x1, y0, y1 = min(0.0, x0), max(0.0, x1), min(0.0, y0), max(0.0, y1)
        self.step_x, self.step_y = _nice_step((x1 - x0) or 1, 8), _nice_step((y1 - y0) or 1, 6)
        if equal:  # vektor va shakllarda ikkala o'q masshtabi bir xil — burchak va uzunlik buzilmaydi
            self.step_x = self.step_y = max(self.step_x, self.step_y)
        left, low = math.floor(x0 / self.step_x + 1e-9), math.floor(y0 / self.step_y + 1e-9)
        cols = max(2, math.ceil(x1 / self.step_x - 1e-9) - left)
        rows = max(2, math.ceil(y1 / self.step_y - 1e-9) - low)
        self.unit = u = s.unit * (2 if cols <= 6 and rows <= (6 if equal else 4) else 1)
        self.span = (left, left + cols)
        self.low, self.high = (low - 0.4) * u, (low + rows + 0.4) * u
        xa, xb = (left - 0.6) * u, (left + cols + 0.9) * u
        ya, yb = (low - 0.6) * u, (low + rows + 0.9) * u
        s.arrow((xa, 0), (xb, 0))
        s.arrow((0, ya), (0, yb))
        if len(names[0]) < 3:
            s.label(names[0], (xb, -s.size * 0.55))
        else:  # «t, s» — o'q uchidan nariroqda: sonlar va egri chiziqqa tegmaydi
            s.note(names[0], (xb + s.size * 0.25, 0), 0.9, anchor=0)
        if len(names[1]) < 3:
            s.label(names[1], (-s.size * 0.6, yb - s.size * 0.1))
        else:
            s.note(names[1], (0, yb + s.size * 0.65), 0.9, anchor=0.4)
        s.label("0", (-s.size * 0.35, -s.size * 0.42), 0.7)
        mark = s.unit * 0.105
        every = 2 if u < s.size * 1.15 else 1
        for i in range(left, left + cols + 1):
            if i:
                s.line((i * u, -mark), (i * u, mark), 0.8)
                if i % every == 0:
                    s.label(_tick(i * self.step_x), (i * u, -s.size * 0.5), 0.62)
        for i in range(low, low + rows + 1):
            if i:
                s.line((-mark, i * u), (mark, i * u), 0.8)
                if i % every == 0:
                    text = _tick(i * self.step_y)
                    s.label(text, (-s.size * (0.22 + 0.2 * len(text)), i * u), 0.62)

    def place(self, x: float, y: float) -> Point:
        return x / self.step_x * self.unit, y / self.step_y * self.unit


_NUM = r"-?\d+(?:[.,]\d+)?"
_POINT = re.compile(rf"\(\s*({_NUM})\s*[;,]\s*({_NUM})\s*\)")
_INTERVAL = re.compile(r"(?:^|\s)[^\W\d]\s*=\s*(-?[\d.,]+?)\s*\.\.\s*(-?[\d.,]+)")
_AREA = re.compile(r"(?:^|\s)soha\s*=\s*(-?[\d.,]+?)\s*\.\.\s*(-?[\d.,]+)")
_FORMULA = re.compile(
    r"(?:^|[\s;])([^\W\d]\w*(?:\(\w\))?)\s*=\s*([^=]+?)[;,]?(?=\s+[^\W\d][\w'()]*\s*=|\s*\(\s*-?\d+[\d.,]*\s*[;,]|$)"
)


_AXES = re.compile(
    r"o'qlar\s*=\s*(?P<names>[^(=]*?)\s*(?=\(|$|\S+\s*=|nuqtalar\b|to'g'ri\b|\d+-\d|\S\s*\()", re.IGNORECASE
)


def _axis_names(raw: str, default: tuple[str, str]) -> tuple[tuple[str, str], str]:
    """`o'qlar=t,S` yoki birliklari bilan `o'qlar=t,s;S,m` → («t, s», «S, m»); qolgan matn."""
    match = _AXES.search(raw)
    if match is None:
        return default, raw
    names = match["names"].strip()
    parts = []
    for part in re.split(";" if ";" in names else ",", names):
        name, comma, unit = (piece.strip() for piece in part.partition(","))
        parts.append(f"{name}, {pretty(f'1 {unit}')[2:]}" if comma and unit else name)
    parts += [""] * (2 - len(parts))
    return (parts[0] or default[0], parts[1] or default[1]), raw[: match.start()] + " " + raw[match.end() :]


def _value(text: str) -> float:
    return float(text.replace(",", "."))


def _graph(s: Sketch, spec: Spec) -> None:
    names, raw = _axis_names(spec.raw, ("x", "y"))
    interval = _INTERVAL.search(raw)
    x0, x1 = map(_value, interval.groups()) if interval else (-4.0, 4.0)
    if x1 <= x0:
        raise ValueError("oraliq noto'g'ri")
    points = [(_value(x), _value(y)) for x, y in _POINT.findall(raw)]
    functions: list[Callable[[float], float]] = []
    for name, source in _FORMULA.findall(raw):
        if ".." in source or name == "soha":
            continue
        letters = set(re.findall(r"[A-Za-z]+", source.replace("√", " "))) - set(_CONSTANTS)
        letters = {n for n in letters if len(n) == 1}
        functions.append(compile_function(source, letters.pop() if len(letters) == 1 else "x"))
    if not functions and not points:
        raise ValueError("funksiya yoki nuqtalar yo'q")
    curves = [_sampled(f, x0, x1) for f in functions[:4]]
    if points and not curves:
        x0, x1 = min(0.0, *(p[0] for p in points)), max(0.0, *(p[0] for p in points))
    ys = sorted([p[1] for curve in curves for p in curve if p] + [p[1] for p in points])
    if not ys:
        raise ValueError("oraliqda qiymat yo'q")
    trim = len(ys) // 12 if ys[-1] - ys[0] > 60 else 0
    plane = Axes(s, (x0, x1), (ys[trim], ys[-1 - trim]), names)

    for curve in curves:
        run: list[Point] = []
        for sample in [*curve, None]:
            point = plane.place(*sample) if sample else None
            if point and plane.low <= point[1] <= plane.high:
                run.append(point)
                continue
            if len(run) > 1:
                s.curve(run, 1.15)
            run = []
    if area := _AREA.search(raw):
        if not functions:
            raise ValueError("soha uchun funksiya kerak")
        _shade(s, plane, functions, *map(_value, area.groups()))
    placed = [plane.place(*p) for p in points]
    if len(placed) > 1 and "to'g'ri" in raw.lower().split():
        s.line(*_fitted(placed), 1.1)
    elif len(placed) > 1 and not curves:
        s.curve(_through(sorted(placed)), 1.1)
    for point in placed:
        s.dot(point)


def _fitted(points: list[Point]) -> tuple[Point, Point]:
    """Tajriba nuqtalariga eng yaqin to'g'ri chiziq (eng kichik kvadratlar)."""
    mx, my = sum(x for x, _ in points) / len(points), sum(y for _, y in points) / len(points)
    spread = sum((x - mx) ** 2 for x, _ in points)
    if spread < 1e-9:
        raise ValueError("nuqtalar tik chiziqda")
    slope = sum((x - mx) * (y - my) for x, y in points) / spread
    x0, x1 = min(0.0, *(x for x, _ in points)), max(x for x, _ in points)
    if abs(my - slope * mx) > 0.12 * max(abs(y) for _, y in points):
        x0 = min(x for x, _ in points)  # koordinata boshidan o'tmaydigan bog'lanish nuqtalar oralig'ida
    return (x0, my + slope * (x0 - mx)), (x1, my + slope * (x1 - mx))


_STATE = re.compile(rf"([A-Z]|\d)\s*\(\s*({_NUM})\s*[;,]\s*({_NUM})\s*\)")
_CYCLE = re.compile(r"(?<!\S)[A-Z\d](?:\s*[-–−→]\s*[A-Z\d])+(?!\S)")


def _process(s: Sketch, spec: Spec) -> None:
    """Gaz jarayonlari: `[jarayon 1(1;4) 2(3;4) 3(3;1) 1-2-3-1]`, o'qlari odatda V va p.

    Izobara va izoxora — to'g'ri chiziq, qolgani — ikki holatdan o'tuvchi darajali egri (izoterma, adiabata).
    """
    names, raw = _axis_names(spec.raw, ("V", "p"))
    states = {name: (_value(x), _value(y)) for name, x, y in _STATE.findall(raw)}
    if len(states) < 2:
        raise ValueError("holatlar yo'q")
    match = _CYCLE.search(_STATE.sub(" ", raw))
    path = re.findall(r"[A-Z\d]", match.group()) if match else list(states)
    if any(name not in states for name in path):
        raise ValueError("noma'lum holat")
    plane = Axes(s, *_bounds(list(states.values())), names)
    for a, b in itertools.pairwise(path):
        (x0, y0), (x1, y1) = states[a], states[b]
        if min(x0, x1, y0, y1) <= 0 or abs(x1 - x0) < 1e-9 * abs(x0) or abs(y1 - y0) < 1e-9 * abs(y0):
            line = [plane.place(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t) for t in (0.0, 0.55, 1.0)]
            s.line(line[0], line[2], 1.15)
            s.arrow(line[0], line[1], 1.15)
            continue
        power = math.log(y1 / y0) / math.log(x1 / x0)
        xs = [x0 + (x1 - x0) * i / 24 for i in range(25)]
        points = [plane.place(x, y0 * (x / x0) ** power) for x in xs]
        s.curve(points, 1.15)
        s.arrow(points[10], points[13], 1.15)
    placed = {name: plane.place(*state) for name, state in states.items()}
    middle = (
        sum(x for x, _ in placed.values()) / len(placed),
        sum(y for _, y in placed.values()) / len(placed),
    )
    for name, point in placed.items():
        s.dot(point)
        s.outside(name, point, middle)


def _sampled(f: Callable[[float], float], x0: float, x1: float) -> list[Point | None]:
    out: list[Point | None] = []
    for i in range(121):
        x = x0 + (x1 - x0) * i / 120
        try:
            y = f(x)
            out.append((x, y) if math.isfinite(y) else None)
        except (ArithmeticError, ValueError):
            out.append(None)
    return out


def _shade(s: Sketch, plane: Axes, functions: list[Callable[[float], float]], a: float, b: float) -> None:
    """`soha=0..2` — egri chiziq va x o'qi (yoki ikki egri chiziq) orasidagi yuza shtrixlanadi."""
    if b <= a:
        raise ValueError("soha noto'g'ri")
    kx, ky = plane.unit / plane.step_x, plane.unit / plane.step_y

    def edges(x: float) -> tuple[float, float]:
        first = functions[0](x) * ky
        second = functions[1](x) * ky if len(functions) > 1 else 0.0
        return min(first, second), max(first, second)

    def inside(px: float, py: float) -> bool:
        if not a * kx <= px <= b * kx:
            return False
        try:
            low, high = edges(px / kx)
        except (ArithmeticError, ValueError):
            return False
        return low <= py <= high

    s.hatch(inside, a * kx, b * kx, plane.low, plane.high)
    for x in (a, b):
        with contextlib.suppress(ArithmeticError, ValueError):
            low, high = edges(x)
            if high - low > s.unit * 0.1:
                s.line((x * kx, max(low, plane.low)), (x * kx, min(high, plane.high)))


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


# ---------------------------------------------------------------------------- vektor va nuqtalar

_NAMED = re.compile(rf"([^\W\d_][\d₀-₉]*'?)\s*(=?)\s*\(\s*({_NUM})\s*[;,]\s*({_NUM})\s*\)")
_NAMED_3D = re.compile(
    rf"([^\W\d_][\d₀-₉]*'?)\s*(=?)\s*\(\s*({_NUM})\s*[;,]\s*({_NUM})\s*[;,]\s*({_NUM})\s*\)"
)
_DIGITS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")


def _named(raw: str) -> tuple[dict[str, Point], dict[str, Point]]:
    """`A(1;2)` — nuqta, `a=(3;2)` yoki kichik harf `a(3;2)` — vektor."""
    points: dict[str, Point] = {}
    vectors: dict[str, Point] = {}
    for name, equals, x, y in _NAMED.findall(raw.replace("−", "-").replace("–", "-")):
        target = vectors if equals or name[0].islower() else points
        target[name] = (_value(x), _value(y))
    return points, vectors


def _bounds(points: list[Point]) -> tuple[Point, Point]:
    xs, ys = [0.0, *(p[0] for p in points)], [0.0, *(p[1] for p in points)]
    if max(map(abs, xs + ys)) > 1e6:
        raise ValueError("koordinata juda katta")
    return (min(xs), max(xs)), (min(ys), max(ys))


def _vectors(s: Sketch, spec: Spec) -> None:
    """Vektorlar koordinata boshidan, `yig'indi` — parallelogramm qoidasi bilan; `A(1;2) B(4;3)` — AB vektor."""
    points, vectors = _named(spec.raw)
    if not vectors and len(points) < 2:
        raise ValueError("vektor koordinatalari yo'q")
    total = None
    if "yig'indi" in spec.raw and len(vectors) >= 2:
        (ax, ay), (bx, by) = list(vectors.values())[:2]
        total = (ax + bx, ay + by)
    plane = Axes(s, *_bounds([*points.values(), *vectors.values(), *([total] if total else [])]), equal=True)
    origin = (0.0, 0.0)
    for name, end in vectors.items():
        tip = plane.place(*end)
        s.arrow(origin, tip, 1.2)
        s.vector_label(name, _beyond(s, tip))
    if total:
        first, second = [plane.place(*v) for v in list(vectors.values())[:2]]
        tip = plane.place(*total)
        s.dashed(first, tip)
        s.dashed(second, tip)
        s.arrow(origin, tip, 1.2)
        x, y = _beyond(s, tip, 0.8)
        shift = s.size * 0.62 * (1 if tip[0] > 0 else -1 if tip[0] < 0 else 0)
        for name, dx in zip([*vectors][:2], (-0.62, 0.62), strict=True):
            s.vector_label(name, (x + shift + dx * s.size, y))
        s.label("+", (x + shift, y))
    named = list(points.items())
    for (name, start), (other, end) in zip(named[::2], named[1::2], strict=False):
        a, b = plane.place(*start), plane.place(*end)
        s.arrow(a, b, 1.2)
        s.dot(a)
        s.outside(name, a, b)
        s.outside(other, b, a)


def _beyond(s: Sketch, tip: Point, gap: float = 0.7) -> Point:
    """Vektor uchidan nariroqdagi yozuv o'rni."""
    length = math.hypot(*tip) or 1.0
    return tip[0] * (1 + s.size * gap / length), tip[1] * (1 + s.size * gap / length)


def _points(s: Sketch, spec: Spec) -> None:
    """Nuqtalar koordinata tekisligida; `ABC` so'zi ularni birlashtiradi, `AB` — kesma."""
    points, _ = _named(spec.raw)
    if not points:
        raise ValueError("nuqtalar yo'q")
    plane = Axes(s, *_bounds(list(points.values())), equal=True)
    placed = {name: plane.place(*p) for name, p in points.items()}
    rest = _NAMED.sub(" ", spec.raw)
    middle = (
        sum(x for x, _ in placed.values()) / len(placed),
        sum(y for _, y in placed.values()) / len(placed),
    )
    for word in rest.split():
        names = re.findall(r"[^\W\d_][\d₀-₉]*'?", word)
        if len(names) < 2 or any(name not in placed for name in names):
            raise ValueError("noma'lum nuqta")
        corners = [placed[name] for name in names]
        for a, b in itertools.pairwise(corners if len(corners) == 2 else [*corners, corners[0]]):
            s.line(a, b, 1.1)
    for name, point in placed.items():
        s.dot(point)
        if rest.strip() and len(placed) > 1:
            s.outside(name, point, middle)
        else:
            s.label(name, (point[0] + s.size * 0.42, point[1] + s.size * 0.42))


def _space(s: Sketch, spec: Spec) -> None:
    """Fazodagi nuqta va vektorlar: x — o'ziga qarab, y — o'ngga, z — tepaga."""
    found = _NAMED_3D.findall(spec.raw.replace("−", "-").replace("–", "-"))
    if not found:
        raise ValueError("nuqtalar yo'q")
    items = [(n, bool(eq) or n[0].islower(), (_value(x), _value(y), _value(z))) for n, eq, x, y, z in found]
    largest = max(abs(v) for _, _, p in items for v in p) or 1.0
    step = _nice_step(largest, 5)
    u = s.unit

    def place(x: float, y: float, z: float) -> Point:
        x, y, z = x / step, y / step, z / step
        return y * u - x * u * 0.6, z * u - x * u * 0.6

    ends = [max(2.0, *(p[axis] / step for _, _, p in items)) + 0.9 for axis in range(3)]
    origin = (0.0, 0.0)
    for axis, name in enumerate("xyz"):
        tip = place(*(ends[axis] * step if i == axis else 0.0 for i in range(3)))
        s.arrow(origin, tip)
        shift = [(-0.45, 0.1), (0.1, -0.5), (-0.55, -0.1)][axis]
        s.label(name, (tip[0] + shift[0] * s.size, tip[1] + shift[1] * s.size))
        for i in range(1, math.floor(ends[axis])):
            x, y = place(*(i * step if k == axis else 0.0 for k in range(3)))
            d = s.unit * 0.1
            s.line(
                (x - d, y + (d if axis == 0 else 0)), (x + d, y - (d if axis == 0 else 0)), 0.8
            ) if axis != 1 else (s.line((x, y - d), (x, y + d), 0.8))
    s.label("0", (s.size * 0.32, -s.size * 0.4), 0.7)
    for name, is_vector, (x, y, z) in items:
        tip, floor = place(x, y, z), place(x, y, 0)
        for a, b in ((place(x, 0, 0), floor), (place(0, y, 0), floor), (floor, tip)):
            if math.dist(a, b) > 1:
                s.dashed(a, b)
        if is_vector:
            s.arrow(origin, tip, 1.2)
            s.vector_label(name, _beyond(s, tip))
        else:
            s.dot(tip)
            s.label(name, (tip[0] + s.size * 0.45, tip[1] + s.size * 0.35))


# ---------------------------------------------------------------------------- son o'qi

_EDGE = r"[+-]?(?:\d+(?:[.,]\d+)?(?:/\d+)?|∞)"
_AXIS_ITEM = re.compile(
    rf"(?P<left>[(\[])\s*(?P<a>{_EDGE})\s*(?:;|,\s)\s*(?P<b>{_EDGE})\s*(?P<right>[)\]])"
    rf"|[^\W\d_]\s*(?P<sign><=|>=|<|>|≤|≥)\s*(?P<bound>{_EDGE})"
    rf"|\(\s*(?P<hollow>{_EDGE})\s*\)|(?P<point>{_EDGE})|(?P<mark>[+-])(?=\s|$)|[∪,;]|(?P<bad>\S)"
)


def _edge(text: str) -> float:
    if "∞" in text:
        return -math.inf if text.startswith("-") else math.inf
    top, _, bottom = text.partition("/")
    return _value(top) / (_value(bottom) if bottom else 1.0)


def _axis_items(raw: str) -> tuple[list[tuple[float, float]], dict[float, tuple[str, bool]], list[str]]:
    """Son o'qidagi oraliqlar, nuqtalar (yozuvi va bo'yalganligi) va oraliqlar ishoralari."""
    text = raw.replace("−", "-").replace("–", "-").replace("oo", "∞")
    spans: list[tuple[float, float]] = []
    points: dict[float, tuple[str, bool]] = {}
    marks: list[str] = []

    def add(label: str, filled: bool) -> float:
        value = _edge(label)
        if math.isfinite(value):
            points[value] = (label.lstrip("+"), filled or points.get(value, ("", False))[1])
        return value

    for match in _AXIS_ITEM.finditer(text):
        part = match.groupdict()
        if part["bad"]:
            raise ValueError("son o'qi tushunarsiz")
        if part["left"]:
            a, b = add(part["a"], part["left"] == "["), add(part["b"], part["right"] == "]")
            if a >= b:
                raise ValueError("oraliq noto'g'ri")
            spans.append((a, b))
        elif part["sign"]:
            value = add(part["bound"], part["sign"] in ("<=", ">=", "≤", "≥"))
            spans.append((value, math.inf) if part["sign"] in (">", ">=", "≥") else (-math.inf, value))
        elif part["hollow"] or part["point"]:
            add(part["hollow"] or part["point"], bool(part["point"]))
        elif part["mark"]:
            marks.append(part["mark"])
    return spans, points, marks


def _number_line(s: Sketch, spec: Spec) -> None:
    """`[o'q (-2;5] x>7]` — oraliqlar shtrixi, `[o'q -2 (3) + - +]` — oraliqlar usuli (ishoralar)."""
    spans, points, marks = _axis_items(spec.raw)
    if not points or len(points) > 8 or (marks and len(marks) != len(points) + 1):
        raise ValueError("son o'qi tushunarsiz")
    u = s.unit
    gap = 3 * u if len(points) < 5 else 2 * u
    values = sorted(points)
    at = {value: gap * (i + 1) for i, value in enumerate(values)}
    end = gap * (len(values) + 1)
    x = 0.0
    for value in values:
        if not points[value][1]:  # ichi bo'sh nuqta ichidan chiziq o'tmaydi
            s.line((x, 0), (at[value] - 0.13 * u, 0))
            x = at[value] + 0.13 * u
    s.arrow((x, 0), (end + 0.6 * u, 0))
    s.label("x", (end + 0.5 * u, -s.size * 0.6))
    height = 0.75 * u
    for number, (a, b) in enumerate(spans):
        x0, x1 = at.get(a, 0.0), at.get(b, end)
        s.hatch(lambda x, y, x0=x0, x1=x1: x0 <= x <= x1, x0, x1, 0.0, height, -1 if number % 2 else 1)
    edges = [0.0, *at.values(), end]
    for mark, (x0, x1) in zip(marks, itertools.pairwise(edges), strict=False):
        s.ellipse(((x0 + x1) / 2, 0), (x1 - x0) / 2, 0.8 * u, 175 if x0 else 120, 5 if x1 < end else 60)
        s.label("+" if mark == "+" else "−", ((x0 + x1) / 2, 1.25 * u))
    for value in values:
        text, filled = points[value]
        (s.dot if filled else s.ring)((at[value], 0))
        s.label(text, (at[value], -s.size * 0.6), 0.85)


def _unit_circle(s: Sketch, spec: Spec) -> None:
    """Birlik aylana; `[birlik aylana 60]` — shu burchak radiusi, sinus va kosinusi bilan."""
    r = 4 * s.unit
    for a, b in (((-r * 1.35, 0), (r * 1.4, 0)), ((0, -r * 1.35), (0, r * 1.4))):
        s.arrow(a, b)
    s.label("x", (r * 1.38, -s.size * 0.55))
    s.label("y", (-s.size * 0.55, r * 1.36))
    s.ellipse((0, 0), r, r, 15, 377)
    s.label("0", (-s.size * 0.35, -s.size * 0.42), 0.7)
    for text, x, y in (("1", 1, 0), ("-1", -1, 0), ("1", 0, 1), ("-1", 0, -1)):
        s.label(
            text,
            (x * r + s.size * (0.32 if x >= 0 else -0.42), y * r + s.size * (0.42 if y >= 0 else -0.42)),
            0.7,
        )
    angle = re.search(r"(-?\d+(?:[.,]\d+)?)\s*°?", spec.raw)
    if angle is None:
        return
    value = _value(angle.group(1))
    t = math.radians(value)
    tip = (r * math.cos(t), r * math.sin(t))
    s.line((0, 0), tip, 1.1)
    s.dot(tip)
    inner = r * 0.24
    s.ellipse((0, 0), inner, inner, 0, math.fmod(value, 360) or 360)
    half = math.radians((math.fmod(value, 360) or 360) / 2)
    reach = inner + s.size * 0.6
    x = reach * math.cos(half)
    if abs(x) < s.size * 0.6:  # yozuv y o'qining ustiga tushmasin
        x = math.copysign(s.size * 0.75, x)
    s.label(f"{_tick(value)}°", (x, reach * math.sin(half)), 0.7)
    if abs(tip[0]) > 1 and abs(tip[1]) > 1:
        s.dashed(tip, (tip[0], 0))
        s.dashed(tip, (0, tip[1]))


PLOTS: dict[str, Callable[[Sketch, Spec], None]] = {
    "grafik": _graph,
    "jarayon": _process,
    "vektor": _vectors,
    "koordinata": _points,
    "fazo": _space,
    "o'q": _number_line,
    "birlik": _unit_circle,
}
