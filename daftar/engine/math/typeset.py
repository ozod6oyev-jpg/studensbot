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
    Sym,
    Text,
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
        ruled_pitch: float = 0.0,
        ruled_offset: float = 0.0,
        warnings: dict[str, None] | None = None,
        nib: float = 0.0,
    ) -> None:
        self.glyphs = glyphs
        self.S = size
        self.cell = cell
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
                return self.text(node.text, ctx)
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

    def text(self, text: str, ctx: Context) -> Box:
        if not text:
            return Box()
        text = self.glyphs.printed(text)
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
            out.add(box, x)
            out.height = max(out.height, box.height)
            out.depth = max(out.depth, box.depth)
            x += box.width
            prev = cls
        out.width = x
        out.single = len(boxes) == 1 and boxes[0].single
        return out

    def _grid_row(self, nodes: list[Node], boxes: list[Box], classes: list[Cls]) -> Box:
        """Katak daftar: har bo'lak katak chegarasidan, bitta belgi — katak o'rtasida.

        Vergul/nuqta raqamdan keyin oldingi katak chetiga yoziladi; gapdagi verguldan keyin
        bitta bo'sh katak qoladi; daraja belgisi (°) va shtrix (') oldingi katakning tepasida.
        """
        cell = self.cell
        out = Box()
        x = 0.0
        previous: Node | None = None
        skip = 0
        for index, (node, box, cls) in enumerate(zip(nodes, boxes, classes, strict=True)):
            if index < skip:
                continue
            if is_digit(node) or is_capital(node):
                skip = self._group_end(nodes, classes, index)
                number = self._group(nodes[index:skip], boxes[index:skip])
                out.add(number, x)
                out.height = max(out.height, number.height)
                out.depth = max(out.depth, number.depth)
                x += number.width
                previous = nodes[skip - 1]
                continue
            if isinstance(node, Space):
                if node.em >= 0.9:
                    x += cell * round(node.em)
                continue
            after_single = isinstance(previous, Sym)
            previous = node
            if isinstance(node, Sym) and x > 0:
                if node.ch in "°'" and after_single:
                    out.add(box, x - box.width * 0.45)
                    continue
                if node.ch in ".,;" and after_single:
                    out.add(box, x - box.width * 0.55)
                    if cls == Cls.PUNCT:
                        x += cell  # gapdagi verguldan keyin bitta bo'sh katak
                    continue
            cells = max(1, math.ceil(box.width / cell - 0.12))
            width = cells * cell
            out.add(box, x + (width - box.width) / 2)
            out.height = max(out.height, box.height)
            out.depth = max(out.depth, box.depth)
            x += width
        out.width = x
        return out

    @staticmethod
    def _group_end(nodes: list[Node], classes: list[Cls], start: int) -> int:
        """Birga yoziladigan bo'lak qayerda tugaydi: son (12,5; 10²) yoki nom (AB, BC²)."""
        same = is_digit if is_digit(nodes[start]) else is_capital
        i = start + 1
        while i < len(nodes):
            node = nodes[i]
            mark = (
                isinstance(node, Sym) and node.ch in ".," and classes[i] == Cls.ORD and is_digit(nodes[i - 1])
            )
            if isinstance(node, Scripts) and same(node.base):
                return i + 1
            if not same(node) and not mark:
                break
            i += 1
        return i

    def _group(self, nodes: list[Node], boxes: list[Box]) -> Box:
        """Katak daftardagi bitta son yoki nom: belgilari yonma-yon, o'zi kataklar o'rtasida."""
        cell = self.cell
        out = Box()
        x = 0.0
        for node, box in zip(nodes, boxes, strict=True):
            base = self.node(node.base, Context(self.S)).width if isinstance(node, Scripts) else box.width
            if is_capital(nodes[0]):
                pitch = base
            elif isinstance(node, Sym) and not is_digit(node):
                pitch = MARK_PITCH * cell
            else:
                pitch = max(DIGIT_PITCH * cell, base)
            out.add(box, x + (pitch - base) / 2)
            out.height = max(out.height, box.height)
            out.depth = max(out.depth, box.depth)
            x += max(pitch, (pitch - base) / 2 + box.width)
        out.width = (max(1, math.ceil(x / cell - 0.12)) if len(nodes) == 1 else number_span(x, cell)) * cell
        shift = (out.width - x) / 2
        out.prims = [_moved(p, shift, 0.0) for p in out.prims]
        return out

    # -- daraja va indeks

    def _script_ctx(self, ctx: Context, cramped: bool) -> Context:
        return Context(max(self.S * 0.45, ctx.size * 0.7), script=True, cramped=cramped)

    def scripts(self, node: Scripts, ctx: Context) -> Box:
        base_ctx = Context(ctx.size, ctx.script, ctx.cramped)
        base = self.node(node.base, base_ctx)
        if isinstance(node.base, BigOp) and node.base.limits:
            return self.limits(base, node, ctx)

        sup = self.row(node.sup, self._script_ctx(ctx, ctx.cramped)) if node.sup else None
        sub = self.row(node.sub, self._script_ctx(ctx, True)) if node.sub else None
        size = ctx.size
        s = self._script_ctx(ctx, False).size
        x_height = self.x_height_em * size
        simple = isinstance(node.base, Sym | Text) or base.single
        integral = isinstance(node.base, BigOp) and not node.base.word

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
                    base.height - 0.45 * sup.height,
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
            num_y = -axis - 0.14 * cell
            den_y = -axis + 0.86 * cell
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
        if grid:
            col_w = [math.ceil(w / self.cell - 0.1) * self.cell for w in col_w]
            gap = self.cell
        heights = [max(c.height for c in row) for row in cells]
        depths = [max(c.depth for c in row) for row in cells]

        # Qatorlar o'q atrofida markazlanadi. Katak daftarda qatorlar oralig'i 2 katak va
        # asosiy chiziqlar katak chizig'ida (markazdan ±1 katak).
        if grid:
            pitch = 2 * self.cell
            first = -(n_rows - 1) * pitch / 2
        else:
            pitch = max([1.25 * size, *(depths[i] + heights[i + 1] + 0.3 * size for i in range(n_rows - 1))])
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
        if node.left != "." or node.right != ".":
            return self._fence(out, node.left, node.right, size)
        return out

    def _table(self, node: Array, cells: list[list[Box]], size: float, grid: bool) -> Box:
        """Chiziqli jadval. Katak daftarda chiziqlar katak chiziqlarida, chiziqli daftarda
        qatorlar qog'oz chiziqlari orasida; yozuv katak o'rtasida. Jadval joriy qatordan pastga o'sadi."""
        n_rows, n_cols = len(cells), len(cells[0])
        pad = 0.3 * size
        col_w = [max(cells[r][c].width for r in range(n_rows)) + 2 * pad for c in range(n_cols)]
        heights = [max(c.height for c in row) for row in cells]
        depths = [max(c.depth for c in row) for row in cells]

        extents = [h + d for h, d in zip(heights, depths, strict=True)]
        # `line` — qog'oz chiziqlari orasi: jadval chiziqlari daftar chizig'i ustidan yuradi.
        line, below = 0.0, 0.0
        if grid:
            line = 2 * self.cell
            col_w = [math.ceil(w / self.cell - 0.1) * self.cell for w in col_w]
        elif self.ruled_pitch > 0:
            line, below = self.ruled_pitch, self.ruled_offset
        if line > 0:
            # Oddiy yozuv bitta oraliqqa sig'adi; faqat baland ifoda (kasr) turgan qator kengayadi.
            pitches = [max(1, math.ceil((e + 0.06 * size) / line - 0.05)) * line for e in extents]
        else:
            pitches = [max(extents) + 0.5 * size] * n_rows
            below = max(depths[0], 0.25 * size) + 0.2 * size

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
                left, right = edges_x[c], edges_x[c + 1]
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
        for r in sorted(hlines):
            y = edges_y[min(r, n_rows)]
            out.prims.append(Rule(0.0, y, width, y, pencil, drawing=True))
        for c in sorted(node.vlines):
            xv = edges_x[min(c, n_cols)]
            out.prims.append(Rule(xv, edges_y[0], xv, edges_y[-1], pencil, drawing=True))
        out.width = width if grid else width + 0.1 * size
        out.height = -edges_y[0]
        out.depth = edges_y[-1]
        return out

    # -- ustki belgilar

    def accent(self, node: Accent, ctx: Context) -> Box:
        size = ctx.size
        body = self.row(node.body, Context(size, ctx.script, True, ctx.grid))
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
        elif kind in ("vec", "overrightarrow"):
            head = 0.13 * size
            out.prims.append(Rule(x0, -top, x0 + w, -top, line))
            out.prims.append(
                Curve(
                    ((x0 + w - head, -top - head * 0.7), (x0 + w, -top), (x0 + w - head, -top + head * 0.7)),
                    line,
                )
            )
            out.height = top + head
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
