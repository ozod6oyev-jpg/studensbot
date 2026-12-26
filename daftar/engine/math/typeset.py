"""Formulani joylash: AST → qutilar (Box) → chizish primitivlari.

Qoidalar TeX'ning (The TeXbook, G ilova) soddalashtirilgan nusxasi, qo'lyozmaga
moslangan:
  * belgilar sinfiga qarab bo'shliq (a + b = c, sin x, f(x));
  * daraja va indeks belgining haqiqiy (siyoh) balandligiga qarab ko'tariladi;
  * kasr chizig'i matematik o'q (`+`, `=` markazi) ustida turadi;
  * katta qavslar, ildiz, strelka va qavslar qalam harakati bilan chiziladi;
  * katak daftarda har belgi o'z katagida, kasr chizig'i katak chizig'ida,
    surat ustki katakda, maxraj ostki katakda (maktabdagidek).

Koordinatalar: x o'ngga, y pastga; quti boshi — asosiy chiziq (baseline) chap nuqtasi.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Protocol

from daftar.engine.math.nodes import (
    Accent,
    Array,
    BigOp,
    Cls,
    Fenced,
    Frac,
    Node,
    Row,
    Scripts,
    Space,
    Sqrt,
    Stack,
    Sym,
    Text,
    Unit,
)

# ---------------------------------------------------------------------------- primitivlar


@dataclass(frozen=True)
class Glyph:
    text: str
    x: float
    y: float
    """Asosiy chiziq (pastga musbat)."""
    size: float


@dataclass(frozen=True)
class Rule:
    x1: float
    y1: float
    x2: float
    y2: float
    width: float
    drawing: bool = False
    """Chizma chizig'i (jadval, shakl) — formula chizig'idan farqli, qalamda chiziladi."""


@dataclass(frozen=True)
class Curve:
    points: tuple[tuple[float, float], ...]
    width: float
    smooth: bool = False
    drawing: bool = False


Prim = Glyph | Rule | Curve


def _moved(prim: Prim, dx: float, dy: float) -> Prim:
    if isinstance(prim, Glyph):
        return Glyph(prim.text, prim.x + dx, prim.y + dy, prim.size)
    if isinstance(prim, Rule):
        return Rule(prim.x1 + dx, prim.y1 + dy, prim.x2 + dx, prim.y2 + dy, prim.width, prim.drawing)
    return Curve(tuple((x + dx, y + dy) for x, y in prim.points), prim.width, prim.smooth, prim.drawing)


@dataclass
class Box:
    width: float = 0.0
    height: float = 0.0
    """Asosiy chiziqdan yuqoriga."""
    depth: float = 0.0
    """Asosiy chiziqdan pastga."""
    prims: list[Prim] = field(default_factory=list)
    tall: bool = False
    """Ichida kasr yoki ostki/ustki chegarali operator bor (katak daftarda o'q katak chizig'iga tushadi)."""
    single: bool = False
    """Bitta belgi (katak daftarda katak o'rtasiga qo'yiladi)."""

    def add(self, other: Box, dx: float = 0.0, dy: float = 0.0) -> None:
        self.prims.extend(_moved(p, dx, dy) for p in other.prims)
        self.tall = self.tall or other.tall

    def scaled(self, k: float) -> Box:
        """Hamma o'lchami `k` barobar (varaqqa sig'magan formula va jadval uchun)."""
        prims: list[Prim] = []
        for p in self.prims:
            if isinstance(p, Glyph):
                prims.append(Glyph(p.text, p.x * k, p.y * k, p.size * k))
            elif isinstance(p, Rule):
                prims.append(Rule(p.x1 * k, p.y1 * k, p.x2 * k, p.y2 * k, p.width, p.drawing))
            else:
                points = tuple((x * k, y * k) for x, y in p.points)
                prims.append(Curve(points, p.width, p.smooth, p.drawing))
        return Box(self.width * k, self.height * k, self.depth * k, prims, self.tall, self.single)

    def shift(self, dy: float) -> None:
        """Qutini vertikal suradi (manfiy — yuqoriga)."""
        self.prims = [_moved(p, 0.0, dy) for p in self.prims]
        self.height -= dy
        self.depth += dy


# ---------------------------------------------------------------------------- belgi manbai


class GlyphSource(Protocol):
    """Qo'lyozma shrifti: belgini o'lchaydi va chizadi (shriftda yo'q bo'lsa — qalam belgisi)."""

    def measure(self, text: str) -> tuple[float, float, float] | None:
        """(kenglik, yuqoriga balandlik, pastga chuqurlik) em birligida; chizib bo'lmasa None."""
        ...

    def has(self, ch: str) -> bool: ...

    def printed(self, text: str, always: bool = False) -> str:
        """Nomlar (AB, ABC) bosma harfda; `always` — hamma bosh harf (formula va shakl belgilari)."""
        ...


def is_digit(node: Node) -> bool:
    return isinstance(node, Sym) and node.ch.isdigit()


def is_unit(node: Node) -> bool:
    core = node.base if isinstance(node, Scripts) else node
    return isinstance(core, Unit) or (isinstance(core, Text) and core.capitals)


def is_capital(node: Node) -> bool:
    return isinstance(node, Sym) and "A" <= node.ch <= "Z"


DIGIT_PITCH = 0.64
"""Katak daftarda sonning qo'shni raqamlari orasi (katakda): raqamlar yaqin, son yaxlit ko'rinadi."""
MARK_PITCH = 0.3
"""O'nli vergul yoki nuqtaning kengligi (katakda)."""


def number_span(width: float, cell: float) -> int:
    """Shu kenglikdagi son nechta katakni egallaydi (ikki yonida ozgina ochiq joy qoladi)."""
    return max(1, math.ceil(width / cell + 0.2 - 1e-6))


# ---------------------------------------------------------------------------- bo'shliqlar

# TeX jadvali: 0 — yo'q, 1 — ingichka, 2 — o'rta, 3 — keng; manfiy — faqat asosiy o'lchamda.
_SPACING: dict[Cls, dict[Cls, int]] = {
    Cls.ORD: {Cls.OP: 1, Cls.BIN: -2, Cls.REL: -3, Cls.INNER: -1},
    Cls.OP: {Cls.ORD: 1, Cls.OP: 1, Cls.REL: -3, Cls.INNER: -1},
    Cls.BIN: {Cls.ORD: -2, Cls.OP: -2, Cls.OPEN: -2, Cls.INNER: -2},
    Cls.REL: {Cls.ORD: -3, Cls.OP: -3, Cls.OPEN: -3, Cls.INNER: -3},
    Cls.OPEN: {},
    Cls.CLOSE: {Cls.OP: 1, Cls.BIN: -2, Cls.REL: -3, Cls.INNER: -1},
    Cls.PUNCT: {
        Cls.ORD: -1,
        Cls.OP: -1,
        Cls.REL: -1,
        Cls.OPEN: -1,
        Cls.CLOSE: -1,
        Cls.PUNCT: -1,
        Cls.INNER: -1,
    },
    Cls.INNER: {Cls.ORD: -1, Cls.OP: 1, Cls.BIN: -2, Cls.REL: -3, Cls.OPEN: -1, Cls.PUNCT: -1, Cls.INNER: -1},
}
_MU = {1: 3 / 18, 2: 4 / 18, 3: 5 / 18}
HAND_SPACING = 1.3
"""Qo'lda yozilganda amallar atrofida biroz kengroq joy qoladi."""


def _space(left: Cls, right: Cls, script: bool) -> float:
    code = _SPACING.get(left, {}).get(right, 0)
    if code == 0 or (code < 0 and script):
        return 0.0
    return _MU[abs(code)] * HAND_SPACING


def _is_value_bar(node: Node) -> bool:
    return (
        isinstance(node, Scripts)
        and node.sub is not None
        and isinstance(node.base, Sym)
        and node.base.ch == "|"
    )


def _classes(nodes: list[Node]) -> list[Cls]:
    """Bin → ord: boshida yoki amal/munosabat/qavsdan keyin turgan minus — unar."""
    classes = [node.cls for node in nodes]

    def digit(j: int) -> bool:
        return 0 <= j < len(nodes) and isinstance(nodes[j], Sym) and nodes[j].ch.isdigit()  # type: ignore[attr-defined]

    for i, node in enumerate(nodes):
        # O'nli kasr: 9,8 va 3.14 — vergul/nuqta raqamlar orasida bo'lsa, bo'shliq qo'yilmaydi.
        if isinstance(node, Sym) and node.ch in ",." and not node.spaced and digit(i - 1) and digit(i + 1):
            classes[i] = Cls.ORD
    for i, cls in enumerate(classes):
        if cls != Cls.BIN:
            continue
        prev = classes[i - 1] if i > 0 else None
        nxt = classes[i + 1] if i + 1 < len(classes) else None
        if prev in (None, Cls.BIN, Cls.OP, Cls.REL, Cls.OPEN, Cls.PUNCT) or nxt in (
            None,
            Cls.REL,
            Cls.CLOSE,
            Cls.PUNCT,
        ):
            classes[i] = Cls.ORD
    return classes


def _covered_edges(
    spans: dict[tuple[int, int], tuple[int, int]],
) -> tuple[set[tuple[int, int]], set[tuple[int, int]]]:
    """Birlashgan kataklar ichida qoladigan yotiq va tik chiziq bo'laklari (qator, ustun)."""
    flat: set[tuple[int, int]] = set()
    upright: set[tuple[int, int]] = set()
    for (r, c), (rows, columns) in spans.items():
        flat |= {(r + i, c + j) for i in range(1, rows) for j in range(columns)}
        upright |= {(r + i, c + j) for i in range(rows) for j in range(1, columns)}
    return flat, upright


def _runs(count: int, skipped: set[int]) -> list[tuple[int, int]]:
    """0..count oralig'ining `skipped` bo'laklarisiz uzluksiz qismlari."""
    runs: list[tuple[int, int]] = []
    for i in range(count):
        if i in skipped:
            continue
        if runs and runs[-1][1] == i:
            runs[-1] = (runs[-1][0], i + 1)
        else:
            runs.append((i, i + 1))
    return runs


# ---------------------------------------------------------------------------- joylovchi


@dataclass(frozen=True)
class Context:
    size: float
    script: bool = False
    cramped: bool = False
    grid: bool = False
    """Katak daftar rejimida (faqat asosiy o'lchamdagi qatorlar)."""


_OPENING = {")": "(", "]": "[", "}": "{", "⟩": "⟨", ">": "⟨", "⌋": "⌊", "⌉": "⌈"}
"""O'ng qavs chap qavsning oynadagi aksi sifatida chiziladi."""


class Typesetter:
    def __init__(
        self,
        glyphs: GlyphSource,
        size: float,
        *,
        cell: float = 0.0,
        digit: float = 0.0,
        ruled_pitch: float = 0.0,
        ruled_offset: float = 0.0,
        warnings: dict[str, None] | None = None,
        nib: float = 0.0,
    ) -> None:
        self.glyphs = glyphs
        self.S = size
        self.cell = cell
        self.digit = digit or cell
        """Son ichidagi raqamlar oralig'i shundan olinadi (maydaroq yozuvda katakdan kichik)."""
        self.ruled_pitch = ruled_pitch
        """Jadval qatorlari oralig'i: yo'l-yo'l daftarda chiziqlar oralig'i (0 — qog'oz chiziqsiz)."""
        self.ruled_offset = ruled_offset
        """Asosiy chiziqdan pastdagi qog'oz chizig'igacha masofa (yo'l-yo'l daftar)."""
        self.warnings = warnings if warnings is not None else {}
        self.axis_em = self._axis()
        self.x_height_em = self._extent("x", 0.45)
        self.digit_em = self._extent("8", 0.68)
        self.rule = max(1.2, nib * 1.1 * size) if nib else max(1.4, 0.055 * size)

    # -- shrift o'lchamlari

    def _extent(self, ch: str, fallback: float) -> float:
        measured = self.glyphs.measure(ch)
        return measured[1] if measured and measured[1] > 0.1 else fallback

    def _axis(self) -> float:
        """Matematik o'q: `+` (yoki `−`) belgisining markazi."""
        for ch in ("+", "−", "-", "="):
            measured = self.glyphs.measure(ch)
            if measured and measured[1] > 0.05:
                top, bottom = measured[1], -measured[2]
                return max(0.15, min(0.4, (top + bottom) / 2))
        return 0.26

    def axis(self, size: float) -> float:
        return self.axis_em * size

    # -- kirish nuqtasi

    def formula(self, row: Row) -> Box:
        grid = self.cell > 0
        box = self.row(row, Context(self.S, grid=grid))
        if grid and box.tall:
            # Katak daftar: kasr chizig'i (o'q) matn yozilgan katak chizig'iga tushadi — surat
            # ustki katakda, maxraj ostki katakda; formula qatordagi so'zlar bilan bir balandlikda.
            box.shift(self.axis(self.S))
        return box

    # -- tugunlar

    def node(self, node: Node, ctx: Context) -> Box:
        match node:
            case Sym():
                return self.symbol(node.ch, ctx)
            case Text():
                return self.text(node.text, ctx, node.capitals)
            case Unit():
                return self.row(node.body, Context(ctx.size, ctx.script, ctx.cramped))
            case Space():
                return Box(width=node.em * ctx.size)
            case Row():
                return self.row(node, ctx)
            case Frac():
                return self.frac(node, ctx)
            case Sqrt():
                return self.sqrt(node, ctx)
            case BigOp():
                return self.bigop(node, ctx)
            case Scripts():
                return self.scripts(node, ctx)
            case Fenced():
                return self.fenced(node, ctx)
            case Array():
                return self.array(node, ctx)
            case Accent():
                return self.accent(node, ctx)
            case Stack():
                return self.stack(node, ctx)
        return Box()

    def symbol(self, ch: str, ctx: Context) -> Box:
        ch = self.glyphs.printed(ch, always=True)
        measured = self.glyphs.measure(ch)
        if measured is None:
            return Box()
        advance, top, bottom = measured
        size = ctx.size
        return Box(
            advance * size,
            max(top, 0.0) * size,
            max(bottom, 0.0) * size,
            [Glyph(ch, 0.0, 0.0, size)],
            single=True,
        )

    def text(self, text: str, ctx: Context, capitals: bool = False) -> Box:
        if not text:
            return Box()
        text = self.glyphs.printed(text, always=capitals)
        measured = self.glyphs.measure(text)
        if measured is None:
            return Box()
        advance, top, bottom = measured
        size = ctx.size
        return Box(
            advance * size, max(top, 0.0) * size, max(bottom, 0.0) * size, [Glyph(text, 0.0, 0.0, size)]
        )

    def row(self, row: Row, ctx: Context) -> Box:
        nodes = list(row.items)
        if not nodes:
            return Box()
        classes = _classes(nodes)
        boxes = [self.node(node, ctx) for node in nodes]
        for i in range(1, len(nodes)):
            if _is_value_bar(nodes[i]) and boxes[i - 1].height + boxes[i - 1].depth > ctx.size:
                boxes[i] = self.value_bar(nodes[i], ctx, boxes[i - 1])  # type: ignore[arg-type]
        if ctx.grid:
            return self._grid_row(nodes, boxes, classes)

        out = Box()
        x = 0.0
        prev: Cls | None = None
        for node, cls, box in zip(nodes, classes, boxes, strict=True):
            if isinstance(node, Space):
                x += box.width
                continue
            if prev is not None:
                x += _space(prev, cls, ctx.script) * ctx.size
                if prev == Cls.PUNCT and not ctx.script:
                    x += 0.12 * ctx.size  # `x = 2, y = 3` — verguldan keyin so'z oralig'idek joy
            out.add(box, x)
            out.height = max(out.height, box.height)
            out.depth = max(out.depth, box.depth)
            x += box.width
            prev = cls
        out.width = x
        out.single = len(boxes) == 1 and boxes[0].single
        return out

    def _grid_row(self, nodes: list[Node], boxes: list[Box], classes: list[Cls]) -> Box:
        """Katak daftar: har had (`2ab`, `f(x)`, `125`) yaxlit yoziladi va o'z kataklari o'rtasida turadi,
        amal belgisi — alohida katakda. Vergul oldingi yozuvga tegib turadi, undan keyin bitta katak bo'sh.
        """
        cell = self.cell
        out = Box()
        x = 0.0
        ink = 0.0  # oxirgi yozilgan narsaning o'ng cheti (vergul shu yerga qo'yiladi)
        index = 0
        loose = (
            False  # oxirgi yozuv — birlik: keyingisi yangi katakdan boshlanadi, vergul esa unga tegib turadi
        )
        while index < len(nodes):
            node, box, cls = nodes[index], boxes[index], classes[index]
            if loose and not isinstance(node, Space) and not (isinstance(node, Sym) and node.ch in ".,;"):
                x, loose = math.ceil(x / cell - 0.05) * cell, False
            if isinstance(node, Space):
                if node.em >= 0.9:
                    x += cell * round(node.em)
                index += 1
                continue
            if isinstance(node, Sym) and node.ch in ".,;" and x > 0:
                at = max(ink + 0.02 * self.S, x - box.width * 0.75)
                at = min(at, x - 0.2 * box.width) if ink < x - box.width else ink + 0.02 * self.S
                out.add(box, at)
                clear = 0.5 * cell if cls == Cls.PUNCT and index + 1 < len(nodes) else 0.0
                ink = at + box.width
                x = max(x, math.ceil((at + box.width * 0.6 + clear) / cell - 0.05) * cell)
                loose = False
                index += 1
                continue
            if _is_value_bar(node) and x > 0:
                at = ink + 0.03 * self.S
                out.add(box, at)
                out.height, out.depth = max(out.height, box.height), max(out.depth, box.depth)
                ink = at + box.width
                x = max(x, math.ceil(ink / cell - 0.05) * cell)
                index += 1
                continue
            if is_unit(node) and x > 0:
                # Birlik sonning yonida turadi: ular orasida faqat so'z oralig'idek joy.
                at = max(ink + 0.3 * self.S, x - cell)
                out.add(box, at)
                out.height, out.depth = max(out.height, box.height), max(out.depth, box.depth)
                x = ink = at + box.width
                loose = True
                index += 1
                continue
            end = self._term_end(nodes, boxes, classes, index)
            if end > index:
                term, right = self._term(nodes[index:end], boxes[index:end], classes[index:end])
                out.add(term, x)
                ink = x + right
                x += term.width
                index = end
                box = term
            else:
                cells = max(1, math.ceil(box.width / cell - 0.12))
                shift = (cells * cell - box.width) / 2
                out.add(box, x + shift)
                ink = x + shift + box.width
                x += cells * cell
                index += 1
            out.height = max(out.height, box.height)
            out.depth = max(out.depth, box.depth)
        out.width = x
        return out

    @staticmethod
    def _term_end(nodes: list[Node], boxes: list[Box], classes: list[Cls], start: int) -> int:
        """Birga yoziladigan had qayerda tugaydi: `2ab`, `f(x)`, `(a`, `12,5`, `−b`, `sin(2x)`."""
        i = start
        while i < len(nodes):
            node, cls = nodes[i], classes[i]
            core = node.base if isinstance(node, Scripts) else node
            if isinstance(core, Sym):
                if cls not in (Cls.ORD, Cls.OPEN, Cls.CLOSE):
                    break
                if core.ch in "…⋯∴∵" or (core.ch in ".," and i == start):
                    break
            elif isinstance(core, Accent):
                if core.kind in ("boxed", "fbox", "overbrace", "underbrace") or boxes[i].tall:
                    break
            elif not (
                isinstance(core, Text)
                and (cls == Cls.OP or isinstance(node, Scripts))
                and len(core.text) <= 6
            ):
                break
            i += 1
        return i

    def _term(self, nodes: list[Node], boxes: list[Box], classes: list[Cls]) -> tuple[Box, float]:
        """Bitta had va uning siyohi tugagan joy: raqamlar bir-biriga yaqin, harflar yonma-yon."""
        cell = self.cell
        out = Box()
        x = 0.0
        prev: Cls | None = None
        digits = True
        for node, box, cls in zip(nodes, boxes, classes, strict=True):
            base = self.node(node.base, Context(self.S)).width if isinstance(node, Scripts) else box.width
            core = node.base if isinstance(node, Scripts) else node
            if is_digit(core):
                pitch = max(DIGIT_PITCH * self.digit, base)
            elif isinstance(core, Sym) and core.ch in ".,":
                pitch = MARK_PITCH * self.digit
            else:
                pitch = base
                digits = False
            if prev is not None:
                x += _space(prev, cls, False) * self.S
            if isinstance(core, Sym) and core.ch == "°" and x > 0:
                x -= 0.08 * self.S
            out.add(box, x + (pitch - base) / 2)
            out.height = max(out.height, box.height)
            out.depth = max(out.depth, box.depth)
            x += max(pitch, (pitch - base) / 2 + box.width)
            prev = cls
        span = number_span(x, cell) if digits and len(nodes) > 1 else max(1, math.ceil(x / cell - 0.12))
        out.width = span * cell
        shift = (out.width - x) / 2
        out.prims = [_moved(p, shift, 0.0) for p in out.prims]
        return out, shift + x

    # -- daraja va indeks

    def _script_ctx(self, ctx: Context, cramped: bool) -> Context:
        return Context(max(self.S * 0.45, ctx.size * 0.7), script=True, cramped=cramped)

    def scripts(self, node: Scripts, ctx: Context) -> Box:
        base_ctx = Context(ctx.size, ctx.script, ctx.cramped)
        if _is_value_bar(node):
            return self.value_bar(node, ctx)
        base = self.node(node.base, base_ctx)
        under = isinstance(node.base, Accent) and node.base.kind in ("underbrace", "overbrace")
        if under or (isinstance(node.base, BigOp) and node.base.limits):
            return self.limits(base, node, ctx)

        sup = self.row(node.sup, self._script_ctx(ctx, ctx.cramped)) if node.sup else None
        sub = self.row(node.sub, self._script_ctx(ctx, True)) if node.sub else None
        size = ctx.size
        s = self._script_ctx(ctx, False).size
        x_height = self.x_height_em * size
        simple = isinstance(node.base, Sym | Text) or base.single
        integral = isinstance(node.base, BigOp) and not node.base.word
        top = base.height
        if isinstance(node.base, Text) and node.base.capitals:
            top = self.text(node.base.text[-1], base_ctx, True).height  # kg/m³ — daraja faqat «m» niki

        u = 0.0 if simple else base.height - 0.386 * s
        v = 0.0 if simple else base.depth + 0.05 * s
        if integral:
            # Integral chegaralari belgining yonida: tepa — o'ngda yuqorida, past — pastda.
            if sup is not None:
                u = base.height - 0.35 * sup.height + sup.depth
            if sub is not None:
                v = base.depth + 0.65 * sub.height - sub.height * 0.35
        else:
            if sup is not None:
                # Qo'lyozmada daraja harfning yuqori qismiga tegib turadi (x² — 2 x ning tepasida).
                u = max(
                    u,
                    (0.27 if ctx.cramped else 0.3) * size,
                    sup.depth + 0.25 * x_height,
                    top - 0.45 * sup.height,
                )
            if sub is not None:
                v = max(v, (0.25 if sup is not None else 0.15) * size, sub.height - 0.8 * x_height)
            if sup is not None and sub is not None:
                gap = (u - sup.depth) - (sub.height - v)
                need = 4 * self.rule
                if gap < need:
                    v += need - gap

        kern = 0.04 * size
        x_sup = base.width * (0.92 if integral else 1.0) + kern
        x_sub = base.width * (0.5 if integral else 1.0) + kern * 0.5

        out = Box()
        out.add(base)
        out.height, out.depth = base.height, base.depth
        width = base.width
        if sup is not None:
            out.add(sup, x_sup, -u)
            out.height = max(out.height, u + sup.height)
            width = max(width, x_sup + sup.width)
        if sub is not None:
            out.add(sub, x_sub, v)
            out.depth = max(out.depth, v + sub.depth)
            width = max(width, x_sub + sub.width)
        out.width = width + 0.03 * size
        return out

    def value_bar(self, node: Scripts, ctx: Context, before: Box | None = None) -> Box:
        """F(x)|₀¹ — qiymat qo'yish chizig'i: oldidagi ifoda balandligida, chegaralari uchlarida."""
        size = ctx.size
        out = Box(height=0.95 * size, depth=0.35 * size)
        if before is not None:
            out.height = max(out.height, before.height + 0.08 * size)
            out.depth = max(out.depth, before.depth + 0.08 * size)
        out.prims.append(Rule(0.09 * size, -out.height, 0.08 * size, out.depth, self.rule))
        right = 0.16 * size
        for row, top in ((node.sup, True), (node.sub, False)):
            if row is None:
                continue
            box = self.row(row, self._script_ctx(ctx, not top))
            out.add(box, 0.2 * size, box.height * 0.8 - out.height if top else out.depth)
            right = max(right, 0.2 * size + box.width)
        out.depth += 0.05 * size
        out.width = right + 0.03 * size
        return out

    def limits(self, op: Box, node: Scripts, ctx: Context) -> Box:
        """lim, ∑, ∏ — chegaralar belgining ostida va ustida."""
        sup = self.row(node.sup, self._script_ctx(ctx, ctx.cramped)) if node.sup else None
        sub = self.row(node.sub, self._script_ctx(ctx, True)) if node.sub else None
        gap = 0.12 * ctx.size
        width = max(op.width, sup.width if sup else 0.0, sub.width if sub else 0.0)
        out = Box(width=width, height=op.height, depth=op.depth, tall=True)
        out.add(op, (width - op.width) / 2)
        if sup is not None:
            y = -(op.height + gap + sup.depth)
            out.add(sup, (width - sup.width) / 2, y)
            out.height = -y + sup.height
        if sub is not None:
            y = op.depth + gap + sub.height
            out.add(sub, (width - sub.width) / 2, y)
            out.depth = y + sub.depth
        return out

    def bigop(self, node: BigOp, ctx: Context) -> Box:
        if node.word:
            box = self.text(node.symbol, Context(ctx.size))
            box.width += 0.06 * ctx.size
            return box
        size = ctx.size * (node.scale if not ctx.script else 1.0)
        box = self.symbol(node.symbol, Context(size))
        box.single = False
        # Belgi o'q atrofida markazlanadi.
        center = (box.depth - box.height) / 2
        box.shift(-self.axis(ctx.size) - center)
        box.width += 0.1 * ctx.size
        return box

    # -- kasr

    def frac(self, node: Frac, ctx: Context) -> Box:
        size = ctx.size
        if ctx.grid and not node.bar:
            # Katak daftarda \binom ustun kabi yoziladi: qatorlar katak chiziqlarida.
            return self.array(Array([[node.num], [node.den]], ["c"]), ctx)
        if ctx.grid:
            child = Context(size, grid=True)
        else:
            child = Context(
                max(self.S * 0.45, size * (0.9 if not ctx.script else 0.8)), ctx.script, ctx.cramped
            )
        num = self.row(node.num, child)
        den = self.row(node.den, Context(child.size, child.script, True, child.grid))
        rule = self.rule if node.bar else 0.0
        axis = self.axis(size)

        if ctx.grid:
            cell = self.cell
            width = max(num.width, den.width, cell)
            width = math.ceil(width / cell - 0.05) * cell
            num_y = -axis - max(0.14 * cell, num.depth + 0.18 * cell)
            den_y = -axis + max(0.86 * cell, den.height + 0.12 * cell)
            pad = 0.0
        else:
            gap = 0.16 * size
            num_y = -(axis + rule / 2 + gap + num.depth)
            den_y = -axis + rule / 2 + gap + den.height
            pad = 0.07 * size
            width = max(num.width, den.width) + 2 * pad

        out = Box(width=width, tall=True)
        out.add(num, (width - num.width) / 2, num_y)
        out.add(den, (width - den.width) / 2, den_y)
        if node.bar:
            inset = 0.08 * self.cell if ctx.grid else pad * 0.25
            out.prims.append(Rule(inset, -axis, width - inset, -axis, rule))
        out.height = max(-num_y + num.height, axis + rule)
        out.depth = max(den_y + den.depth, 0.0)
        return out

    # -- ildiz

    def sqrt(self, node: Sqrt, ctx: Context) -> Box:
        size = ctx.size
        body = self.row(node.body, Context(size, ctx.script, True, ctx.grid))
        rule = self.rule
        clearance = 0.14 * size
        top = max(body.height, self.digit_em * size * 0.95) + clearance
        bottom = max(body.depth, 0.0) + 0.06 * size
        hook = 0.42 * size
        lead = 0.0
        index = None
        if node.index is not None and node.index.items:
            index = self.row(node.index, Context(max(self.S * 0.4, size * 0.5), script=True))
            lead = max(0.0, index.width - 0.2 * size)

        x0 = lead
        points = (
            (x0, -0.32 * size),
            (x0 + 0.1 * size, -0.4 * size),
            (x0 + 0.24 * size, bottom),
            (x0 + hook, -top),
            (x0 + hook + body.width + 0.12 * size, -top),
        )
        out = Box(tall=body.tall)
        out.prims.append(Curve(points, rule))
        out.add(body, x0 + hook + 0.06 * size)
        if index is not None:
            out.add(index, x0 + 0.17 * size - index.width, -0.5 * size - index.depth)
        out.width = x0 + hook + body.width + 0.1 * size
        out.height = max(top + rule, (0.5 * size + index.height + index.depth) if index else 0.0)
        out.depth = max(bottom, body.depth)
        if self.cell > 0 and ctx.grid:
            out.width = math.ceil(out.width / self.cell - 0.1) * self.cell
        return out

    # -- qavslar

    def delimiter(self, ch: str, height: float, depth: float, size: float, left: bool) -> Box:
        """Ifoda balandligiga moslashgan qavs: past bo'lsa — shrift belgisi, baland — qalam chizig'i."""
        if ch in (".", ""):
            return Box(width=0.05 * size)
        axis = self.axis(size)
        normal = self.digit_em * size * 0.62
        center = (depth - height) / 2
        extent = (height + depth) / 2
        if max(height - axis, depth + axis) <= normal * 1.05 and self.glyphs.has(ch):
            box = self.symbol(ch, Context(size))
            box.single = False
            return box

        extent = max(extent + 0.12 * size, normal)
        y0, y1 = center - extent, center + extent
        ch = _OPENING.get(ch, ch)
        total = y1 - y0
        w = min(0.5 * size, 0.24 * size + 0.04 * total)
        mid = (y0 + y1) / 2
        rule = self.rule * 1.05
        pts: list[tuple[float, float]]
        smooth = True
        if ch == "(":
            pts = [(w * 0.95, y0), (w * 0.15, mid), (w * 0.95, y1)]
        elif ch == "[":
            pts, smooth = [(w * 0.9, y0), (w * 0.25, y0), (w * 0.25, y1), (w * 0.9, y1)], False
        elif ch == "{":
            pts = [
                (w * 0.95, y0),
                (w * 0.5, y0 + total * 0.06),
                (w * 0.5, mid - total * 0.08),
                (w * 0.1, mid),
                (w * 0.5, mid + total * 0.08),
                (w * 0.5, y1 - total * 0.06),
                (w * 0.95, y1),
            ]
        elif ch in ("⟨", "<"):
            pts, smooth = [(w * 0.9, y0), (w * 0.15, mid), (w * 0.9, y1)], False
        elif ch in ("⌊", "⌈"):
            pts, smooth = (
                ([(w * 0.25, y0), (w * 0.25, y1), (w * 0.9, y1)] if ch == "⌊"
                 else [(w * 0.9, y0), (w * 0.25, y0), (w * 0.25, y1)]),
                False,
            )  # fmt: skip
        elif ch == "‖":
            box = Box(width=w * 0.9, height=-y0, depth=y1)
            box.prims += [Rule(w * 0.25, y0, w * 0.25, y1, rule), Rule(w * 0.6, y0, w * 0.6, y1, rule)]
            return box
        else:  # | va noma'lumlari
            w = 0.3 * size
            box = Box(width=w, height=-y0, depth=y1)
            box.prims.append(Rule(w * 0.5, y0, w * 0.5, y1, rule))
            return box

        if not left:
            pts = [(w - x, y) for x, y in pts]
        box = Box(width=w, height=-y0, depth=y1)
        box.prims.append(Curve(tuple(pts), rule, smooth))
        return box

    def fenced(self, node: Fenced, ctx: Context) -> Box:
        body = self.row(node.body, Context(ctx.size, ctx.script, ctx.cramped))
        return self._fence(body, node.left, node.right, ctx.size)

    def _fence(self, body: Box, left: str, right: str, size: float) -> Box:
        open_box = self.delimiter(left, body.height, body.depth, size, left=True)
        close_box = self.delimiter(right, body.height, body.depth, size, left=False)
        pad = (0.12 if open_box.width > 0.1 * size else 0.04) * size
        out = Box(tall=body.tall)
        out.add(open_box)
        out.add(body, open_box.width + pad)
        out.add(close_box, open_box.width + pad + body.width + pad)
        out.width = open_box.width + body.width + close_box.width + 2 * pad
        out.height = max(open_box.height, body.height, close_box.height)
        out.depth = max(open_box.depth, body.depth, close_box.depth)
        return out

    # -- matritsa, sistema, jadval

    def array(self, node: Array, ctx: Context) -> Box:
        size = ctx.size
        grid = ctx.grid and self.cell > 0
        cell_ctx = Context(size, ctx.script, ctx.cramped, grid)
        cells = [[self.row(c, cell_ctx) for c in row] for row in node.rows]
        if node.kind == "table":
            return self._table(node, cells, size, grid)

        n_rows, n_cols = len(cells), len(cells[0])
        col_w = [max(cells[r][c].width for r in range(n_rows)) for c in range(n_cols)]
        gap = {"matrix": 0.8, "aligned": 0.1}.get(node.kind, 0.6) * size
        grid = grid and node.kind != "stack"
        if grid:
            col_w = [math.ceil(w / self.cell - 0.1) * self.cell for w in col_w]
            gap = self.cell
        heights = [max(c.height for c in row) for row in cells]
        depths = [max(c.depth for c in row) for row in cells]

        # Qatorlar o'q atrofida markazlanadi. Katak daftarda qatorlar oralig'i 2 katak va
        # asosiy chiziqlar katak chizig'ida (markazdan ±1 katak).
        if grid:
            tallest = max((depths[i] + heights[i + 1] for i in range(n_rows - 1)), default=0.0)
            pitch = max(2, math.ceil((tallest + 0.12 * size) / self.cell)) * self.cell
            first = -(n_rows - 1) * pitch / 2
        else:
            loose = 0.8 if node.kind == "stack" else 1.25
            pitch = max([loose * size, *(depths[i] + heights[i + 1] + 0.3 * size for i in range(n_rows - 1))])
            if node.kind == "stack":
                pitch = max(
                    [0.75 * size, *(depths[i] + heights[i + 1] + 0.1 * size for i in range(n_rows - 1))]
                )
            first = -(n_rows - 1) * pitch / 2 - self.axis(size) + self.x_height_em * size * 0.5
        baselines = [first + r * pitch for r in range(n_rows)]

        out = Box()
        x = 0.0
        for c in range(n_cols):
            align = node.align[c] if c < len(node.align) else "c"
            for r in range(n_rows):
                box = cells[r][c]
                dx = {"l": 0.0, "r": col_w[c] - box.width}.get(align, (col_w[c] - box.width) / 2)
                out.add(box, x + dx, baselines[r])
            x += col_w[c] + (gap if c < n_cols - 1 else 0.0)
        out.width = x
        out.height = -(baselines[0] - max(heights[0], 0.7 * size))
        out.depth = baselines[-1] + max(depths[-1], 0.25 * size)
        for column in node.vlines:
            if 0 < column < n_cols:
                bar = sum(col_w[:column]) + gap * (column - 0.5)
                out.prims.append(Rule(bar, -out.height, bar, out.depth, self.rule))
        if node.left != "." or node.right != ".":
            return self._fence(out, node.left, node.right, size)
        return out

    def _table(self, node: Array, cells: list[list[Box]], size: float, grid: bool) -> Box:
        """Chiziqli jadval. Katak daftarda chiziqlar katak chiziqlarida, chiziqli daftarda
        qatorlar qog'oz chiziqlari orasida; yozuv katak o'rtasida. Jadval joriy qatordan pastga o'sadi."""
        n_rows, n_cols = len(cells), len(cells[0])
        pad = 0.3 * size
        # Birlashgan katak o'zi egallagan ustun va qatorlarning bittasini kengaytirmaydi.
        wide = {at for at, (_, columns) in node.spans.items() if columns > 1}
        high = {at for at, (rows, _) in node.spans.items() if rows > 1}
        col_w = [
            max((cells[r][c].width for r in range(n_rows) if (r, c) not in wide), default=0.0) + 2 * pad
            for c in range(n_cols)
        ]
        heights = [max((b.height for c, b in enumerate(row) if (r, c) not in high), default=0.0)
                   for r, row in enumerate(cells)]  # fmt: skip
        depths = [max((b.depth for c, b in enumerate(row) if (r, c) not in high), default=0.0)
                  for r, row in enumerate(cells)]  # fmt: skip

        extents = [h + d for h, d in zip(heights, depths, strict=True)]
        # `line` — qog'oz chiziqlari orasi: jadval chiziqlari daftar chizig'i ustidan yuradi.
        line, below = 0.0, 0.0
        if grid:
            line = 2 * self.cell
            col_w = [math.ceil(w / self.cell - 0.1) * self.cell for w in col_w]
        for r, c in sorted(wide):
            columns = range(c, c + node.spans[r, c][1])
            lack = (cells[r][c].width + 2 * pad - sum(col_w[i] for i in columns)) / len(columns)
            for i in columns if lack > 0 else ():
                col_w[i] += math.ceil(lack / self.cell - 0.1) * self.cell if grid else lack
        if grid:
            pass
        elif self.ruled_pitch > 0:
            line, below = self.ruled_pitch, self.ruled_offset
        if line > 0:
            # Oddiy yozuv bitta oraliqqa sig'adi; faqat baland ifoda (kasr) turgan qator kengayadi.
            pitches = [max(1, math.ceil((e + 0.06 * size) / line - 0.05)) * line for e in extents]
        else:
            pitches = [max(extents) + 0.5 * size] * n_rows
            below = max(depths[0], 0.25 * size) + 0.2 * size
        for r, c in sorted(high):
            last = r + node.spans[r, c][0] - 1
            lack = cells[r][c].height + cells[r][c].depth + 0.1 * size - sum(pitches[r : last + 1])
            if lack > 0:
                pitches[last] += math.ceil(lack / line) * line if line > 0 else lack

        edges_y = [below - pitches[0]]
        for pitch in pitches:
            edges_y.append(edges_y[-1] + pitch)
        edges_x = [0.0]
        for w in col_w:
            edges_x.append(edges_x[-1] + w)

        out = Box()
        for r in range(n_rows):
            center = (edges_y[r] + edges_y[r + 1]) / 2
            baseline = center + (heights[r] - depths[r]) / 2
            if pitches[r] > line > 0:
                # Baland qator ichidan qog'oz chizig'i o'tadi: yozuv uning ustida turadi.
                on_rule = round(baseline / line) * line
                if on_rule - heights[r] >= edges_y[r] and on_rule + depths[r] <= edges_y[r + 1]:
                    baseline = on_rule
            for c in range(n_cols):
                box = cells[r][c]
                align = node.align[c] if c < len(node.align) else "c"
                rows, columns = node.spans.get((r, c), (1, 1))
                left, right = edges_x[c], edges_x[c + columns]
                if rows > 1:
                    middle = (edges_y[r] + edges_y[r + rows]) / 2
                    out.add(box, (left + right - box.width) / 2, middle + (box.height - box.depth) / 2)
                    continue
                if align == "l":
                    dx = left + pad
                elif align == "r":
                    dx = right - pad - box.width
                else:
                    dx = (left + right - box.width) / 2
                out.add(box, dx, baseline)

        width = edges_x[-1]
        hlines = node.hlines or ({0, n_rows} if node.vlines else set())
        pencil = self.rule * 0.9
        inside_h, inside_v = _covered_edges(node.spans)
        for r in sorted(hlines):
            y = edges_y[min(r, n_rows)]
            for a, b in _runs(n_cols, {c for c in range(n_cols) if (r, c) in inside_h}):
                out.prims.append(Rule(edges_x[a], y, edges_x[b], y, pencil, drawing=True))
        for c in sorted(node.vlines):
            xv = edges_x[min(c, n_cols)]
            for a, b in _runs(n_rows, {r for r in range(n_rows) if (r, c) in inside_v}):
                out.prims.append(Rule(xv, edges_y[a], xv, edges_y[b], pencil, drawing=True))
        out.width = width if grid else width + 0.1 * size
        out.height = -edges_y[0]
        out.depth = edges_y[-1]
        return out

    # -- ustki belgilar

    def accent(self, node: Accent, ctx: Context) -> Box:
        size = ctx.size
        # Ustki belgi harflarning o'z kengligida: katakka bo'linmaydi.
        body = self.row(node.body, Context(size, ctx.script, True))
        out = Box(width=body.width, height=body.height, depth=body.depth, tall=body.tall)
        out.add(body)
        top = max(body.height, self.x_height_em * size) + 0.12 * size
        w = max(body.width, 0.35 * size)
        x0 = (body.width - w) / 2
        line = self.rule * 0.9
        kind = node.kind
        if kind in ("overline", "bar"):
            out.prims.append(Rule(x0, -top, x0 + w, -top, line))
            out.height = top + line
        elif kind == "underline":
            y = body.depth + 0.1 * size
            out.prims.append(Rule(x0, y, x0 + w, y, line))
            out.depth = y + line
        elif kind in ("vec", "overrightarrow", "overleftarrow"):
            head = 0.13 * size
            tip, back = (x0, head) if kind == "overleftarrow" else (x0 + w, -head)
            out.prims.append(Rule(x0, -top, x0 + w, -top, line))
            wings = ((tip + back, -top - head * 0.7), (tip, -top), (tip + back, -top + head * 0.7))
            out.prims.append(Curve(wings, line))
            out.height = top + head
        elif kind in ("arc", "overparen", "wideparen"):
            h = 0.17 * size
            pts = tuple(
                (x0 + w * t, -top + 0.03 * size - h * math.sin(math.pi * t))
                for t in (0, 0.2, 0.4, 0.6, 0.8, 1)
            )
            out.prims.append(Curve(pts, line, smooth=True))
            out.height = top + h
        elif kind in ("overbrace", "underbrace"):
            h = 0.2 * size
            y, turn = (-top, -1) if kind == "overbrace" else (body.depth + 0.12 * size, 1)
            m = body.width / 2
            b = min(0.12 * size, m / 3)
            shape = (
                (0, 0),
                (b, 0.5),
                (m - b, 0.5),
                (m, 1.0),
                (m + b, 0.5),
                (body.width - b, 0.5),
                (body.width, 0),
            )
            # Ikki yarmi alohida chiziladi: o'rtadagi uchi o'tkir qoladi.
            for half in (shape[:4], shape[3:]):
                out.prims.append(Curve(tuple((px, y + turn * h * py) for px, py in half), line, smooth=True))
            if kind == "overbrace":
                out.height = top + h
            else:
                out.depth = y + h
            out.tall = True
        elif kind in ("boxed", "fbox"):
            pad = 0.22 * size
            up, low = body.height + pad, body.depth + pad
            out = Box(width=body.width + 2 * pad, height=up, depth=low, tall=body.tall)
            out.add(body, pad)
            corners = [(0.0, -up), (out.width, -up), (out.width, low), (0.0, low)]
            for a, b2 in zip(corners, corners[1:] + corners[:1], strict=True):
                out.prims.append(Rule(*a, *b2, line))
        elif kind in ("cancel", "bcancel"):
            ends = (body.depth, -body.height) if kind == "cancel" else (-body.height, body.depth)
            out.prims.append(Rule(-0.04 * size, ends[0], body.width + 0.04 * size, ends[1], line))
        elif kind == "check":
            h = 0.14 * size
            out.prims.append(
                Curve(((x0 + w * 0.2, -top - h), (x0 + w / 2, -top), (x0 + w * 0.8, -top - h)), line)
            )
            out.height = top + h
        elif kind in ("hat", "widehat"):
            h = 0.16 * size
            out.prims.append(
                Curve(((x0 + w * 0.15, -top), (x0 + w / 2, -top - h), (x0 + w * 0.85, -top)), line)
            )
            out.height = top + h
        elif kind in ("tilde", "widetilde"):
            h = 0.06 * size
            pts = tuple((x0 + w * t, -top - h * math.sin(t * math.tau)) for t in (0.0, 0.25, 0.5, 0.75, 1.0))
            out.prims.append(Curve(pts, line, smooth=True))
            out.height = top + 2 * h
        elif kind in ("dot", "ddot"):
            r = 0.035 * size
            xs = (
                [body.width / 2]
                if kind == "dot"
                else [body.width / 2 - 0.1 * size, body.width / 2 + 0.1 * size]
            )
            for xd in xs:
                out.prims.append(Curve(((xd - r * 0.3, -top), (xd + r * 0.3, -top)), r * 2.4))
            out.height = top + r
        return out

    def stack(self, node: Stack, ctx: Context) -> Box:
        """Belgi ustida va ostida kichik yozuv; `arrow` — yozuv kengligiga cho'zilgan strelka."""
        size = ctx.size
        over = self.row(node.over, self._script_ctx(ctx, False)) if node.over else None
        under = self.row(node.under, self._script_ctx(ctx, True)) if node.under else None
        widest = max(over.width if over else 0.0, under.width if under else 0.0)
        if node.arrow:
            left = isinstance(node.base.items[0], Sym) and node.base.items[0].ch == "←"
            width, y, head = max(widest + 0.4 * size, 0.9 * size), -self.axis(size), 0.13 * size
            base = Box(width=width, height=-y + head, depth=0.0)
            tip, back = (0.0, head) if left else (width, -head)
            base.prims.append(Rule(0.0, y, width, y, self.rule))
            wings = ((tip + back, y - head * 0.8), (tip, y), (tip + back, y + head * 0.8))
            base.prims.append(Curve(wings, self.rule))
            low = y
        else:
            base = self.row(node.base, Context(size, ctx.script, ctx.cramped))
            low = base.depth
        width = max(base.width, widest)
        out = Box(width=width, height=base.height, depth=base.depth, tall=True)
        out.add(base, (width - base.width) / 2)
        gap = 0.1 * size
        if over is not None:
            y = -(base.height + gap + over.depth)
            out.add(over, (width - over.width) / 2, y)
            out.height = -y + over.height
        if under is not None:
            y = low + gap + under.height
            out.add(under, (width - under.width) / 2, y)
            out.depth = max(base.depth, y + under.depth)
        return out
