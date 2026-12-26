"""Yonma-yon belgilardan butun ifoda yig'ish: odam chatda yozganini daftarda qanday yozishi.

  * `(x+1)/(x-2)` — kasr chizig'i bilan; bo'shliqsiz yozilgan bo'lak butunicha surat yoki maxraj bo'ladi;
  * `(1 2; 3 4)`, `|1 2; 3 4|`, `[1 2 | 5; 3 4 | 6]` — matritsa va determinant;
  * `|x - 3|` — modul: chap va o'ng chiziq ajratiladi (`{x | x > 0}` dagi chiziq esa ajratkich);
  * ichida kasr yoki matritsa turgan qavs shu balandlikkacha cho'ziladi.

Ma'nosi ikki xil bo'lishi mumkin bo'lgan joyda (sana, `m/s`) yozuv qanday bo'lsa, shunday qoladi.
"""

from __future__ import annotations

from dataclasses import dataclass, field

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
    Stack,
    Sym,
    Text,
)
from daftar.engine.math.tables import BARE_FUNCTIONS, RATE_BOTTOM, RATE_TOP

_PAIRS = {"(": ")", "[": "]", "{": "}", "⟨": "⟩", "⌊": "⌋", "⌈": "⌉"}
_BARS = frozenset("|‖")
WORD_GAP = 0.2
"""Ko'paytuvchilar orasida ataylab qoldirilgan bo'shliq (em)."""


@dataclass
class _Group(Node):
    """Vaqtinchalik tugun: qavs ichidagi bo'lak."""

    left: Sym
    items: list[Node]
    gaps: list[bool]
    right: Sym
    outer: Scripts | None = None
    """Yopuvchi qavsga yozilgan daraja: `(a+b)^2`."""
    cls: Cls = field(default=Cls.INNER)


def compose(items: list[Node], gaps: list[bool], natural: bool) -> list[Node]:
    """`gaps[i]` — i-bo'lakdan oldin bo'shliq bormi. `natural` — chat yozuvi (kasr va matritsa yig'iladi)."""
    if not items:
        return items
    items = _pair_bars(items, gaps)
    if not natural:
        gaps = [False] * len(items)  # LaTeX da bo'shliqning ma'nosi yo'q
    return _flatten(*_shape(*_tree(items, gaps), natural))


# ---------------------------------------------------------------------------- modul chiziqlari


def _core(node: Node) -> Node:
    return node.base if isinstance(node, Scripts) else node


def _is(node: Node, *classes: Cls) -> bool:
    return isinstance(node, Sym) and node.cls in classes


def _operand(node: Node) -> bool:
    core = _core(node)
    if isinstance(core, Sym):
        return core.cls in (Cls.ORD, Cls.CLOSE)
    return not (isinstance(core, Text | BigOp) and core.cls == Cls.OP)


def _pair_bars(items: list[Node], gaps: list[bool]) -> list[Node]:
    opened: list[int] = []
    for i, node in enumerate(items):
        bar = _core(node)
        if not isinstance(bar, Sym) or bar.ch not in _BARS:
            continue
        after_operand = i > 0 and _operand(items[i - 1])
        wide = gaps[i] and (i + 1 >= len(items) or gaps[i + 1])
        if opened and items[opened[-1]].ch == bar.ch and after_operand:  # type: ignore[attr-defined]
            items[opened.pop()].cls = Cls.OPEN  # type: ignore[attr-defined]
            bar.cls = Cls.CLOSE
        elif isinstance(node, Scripts) and after_operand:
            bar.cls = Cls.CLOSE  # F(x)|_0^1 — qiymat qo'yish chizig'i
        elif isinstance(node, Sym) and not (after_operand and wide):
            opened.append(i)
        else:
            bar.cls = Cls.REL
    for i in opened:
        items[i].cls = Cls.REL  # type: ignore[attr-defined]
    return items


# ---------------------------------------------------------------------------- qavslar daraxti


def _tree(items: list[Node], gaps: list[bool]) -> tuple[list[Node], list[bool]]:
    stack: list[tuple[Sym | None, bool, list[Node], list[bool]]] = [(None, False, [], [])]
    for node, gap in zip(items, gaps, strict=True):
        core = _core(node)
        _, _, inside, inside_gaps = stack[-1]
        if isinstance(node, Sym) and node.cls == Cls.OPEN:
            stack.append((node, gap, [], []))
            continue
        if isinstance(core, Sym) and core.cls == Cls.CLOSE and _closes(stack[-1][0], core):
            left, left_gap, _, _ = stack.pop()
            outer = node if isinstance(node, Scripts) else None
            assert left is not None
            stack[-1][2].append(_Group(left, inside, inside_gaps, core, outer))
            stack[-1][3].append(left_gap)
            continue
        inside.append(node)
        inside_gaps.append(gap)
    while len(stack) > 1:  # yopilmagan qavs — oddiy belgi
        left, left_gap, inside, inside_gaps = stack.pop()
        assert left is not None
        stack[-1][2].extend([left, *inside])
        stack[-1][3].extend([left_gap, *inside_gaps])
    return stack[0][2], stack[0][3]


def _closes(left: Sym | None, right: Sym) -> bool:
    if left is None:
        return False
    if left.ch in _BARS or right.ch in _BARS:
        return left.ch == right.ch
    # Yarim ochiq oraliq: `[7; +∞)`.
    return right.ch == _PAIRS.get(left.ch) or {left.ch, right.ch} <= set("()[]")


# ---------------------------------------------------------------------------- matritsa va kasr


def _shape(items: list[Node], gaps: list[bool], natural: bool) -> tuple[list[Node], list[bool]]:
    out: list[Node] = []
    for node in items:
        if isinstance(node, _Group):
            matrix = _matrix(node, natural) if natural else None
            if matrix is not None:
                out.append(Scripts(matrix, node.outer.sub, node.outer.sup) if node.outer else matrix)
                continue
            node.items, node.gaps = _shape(node.items, node.gaps, natural)
        out.append(node)
    return _fractions(out, gaps) if natural else (out, gaps)


def _split(items: list[Node], gaps: list[bool], marks: str) -> list[tuple[list[Node], list[bool]]]:
    parts: list[tuple[list[Node], list[bool]]] = [([], [])]
    for node, gap in zip(items, gaps, strict=True):
        if isinstance(node, Sym) and node.ch in marks and (node.ch != "," or node.spaced):
            parts.append(([], []))
            continue
        parts[-1][0].append(node)
        parts[-1][1].append(gap)
    return parts


def _matrix(group: _Group, natural: bool) -> Array | None:
    rows: list[list[Row]] = []
    bars: set[int] | None = None
    for items, gaps in _split(group.items, group.gaps, ";"):
        cells: list[tuple[list[Node], list[bool]]] = []
        lines: set[int] = set()
        for part, part_gaps in _split(items, gaps, ","):
            for i, (node, gap) in enumerate(zip(part, part_gaps, strict=True)):
                if isinstance(node, Sym) and node.ch == "|":
                    lines.add(len(cells))
                    continue
                if i == 0 or gap or (i > 0 and isinstance(part[i - 1], Sym) and part[i - 1].ch == "|"):  # type: ignore[attr-defined]
                    cells.append(([], []))
                cells[-1][0].append(node)
                cells[-1][1].append(gap and i > 0)
        if any(len(c[0]) == 1 and _is(c[0][0], Cls.BIN, Cls.REL) for c in cells):
            return None  # `(x + 1; y - 2)` — matritsa emas, oddiy ifoda
        if bars is not None and lines != bars:
            return None
        bars = lines
        rows.append([Row(_flatten(*_shape(*cell, natural))) for cell in cells])
    if len(rows) < 2 or len(rows[0]) < 2 or any(len(row) != len(rows[0]) for row in rows):
        return None
    align = ["c"] * len(rows[0])
    return Array(rows, align, left=group.left.ch, right=group.right.ch, vlines=bars or set())


def _plain(node: Node) -> str | None:
    """Oddiy yozuvli bo'lakning matni (birlik va sanani tanish uchun)."""
    if isinstance(node, Sym | Text):
        return node.ch if isinstance(node, Sym) else node.text
    return None


def _word(nodes: list[Node]) -> str | None:
    texts = [_plain(node) for node in nodes]
    return None if any(t is None for t in texts) else "".join(texts)  # type: ignore[arg-type]


def _is_digits(nodes: list[Node]) -> bool:
    word = _word(nodes)
    return word is not None and word.isdigit()


def _breaks(node: Node) -> bool:
    """Kasr bo'lagi shu belgida tugaydi (`2 + x/3` da surat — faqat `x`)."""
    core = _core(node)
    if not isinstance(core, Sym):
        return False
    if isinstance(node, Scripts):
        return core.ch in _BARS  # x^3/3|_0^1 — chiziq butun kasrga tegishli
    return core.cls in (Cls.BIN, Cls.REL, Cls.OPEN, Cls.CLOSE) or core.ch in ";,/"


def _left(items: list[Node], gaps: list[bool], slash: int) -> int:
    i = slash
    while i > 0 and not (i < slash and gaps[i]):
        if _breaks(items[i - 1]) and not _decimal(items, i - 1):
            break
        i -= 1
    # `sin x/cos x`: funksiya argumenti bilan birga suratda.
    if 0 < i < slash and gaps[i]:
        name = _core(items[i - 1])
        if isinstance(name, Text) and name.text in BARE_FUNCTIONS:
            i -= 1
    return i


def _decimal(items: list[Node], i: int) -> bool:
    """`2,5` dagi vergul."""
    node = items[i]
    return (
        isinstance(node, Sym)
        and node.ch == ","
        and not node.spaced
        and 0 < i < len(items) - 1
        and _is_digits([items[i - 1]])
        and _is_digits([_core(items[i + 1])])
    )


def _right(items: list[Node], gaps: list[bool], start: int, number: bool) -> int:
    """Maxraj oxiri. Suratda faqat son bo'lsa, maxraj ham faqat son: `1/2mv^2` — ½·mv²."""
    i = start
    if i + 1 < len(items) and _is(items[i], Cls.BIN) and items[i].ch in "+−" and not gaps[i + 1]:  # type: ignore[attr-defined]
        i += 1
    first = i
    while i < len(items) and not (i > first and gaps[i]):
        if _breaks(items[i]) and not _decimal(items, i):
            break
        i += 1
    if number and i > first and _is_digits([_core(items[first])]):
        i = first
        while i < len(items) and not (i > first and gaps[i]):
            if not _is_digits([_core(items[i])]) and not _decimal(items, i):
                break
            i += 1
            if isinstance(items[i - 1], Scripts):
                break
        return i
    # `1/cos^2 x`: funksiya argumenti ham maxrajda.
    last = _core(items[i - 1]) if i > first else None
    if isinstance(last, Text) and last.text in BARE_FUNCTIONS and i < len(items) and not _breaks(items[i]):
        i += 1
        while i < len(items) and not gaps[i] and not _breaks(items[i]):
            i += 1
    return i


def _unwrapped(nodes: list[Node]) -> Row:
    """Surat yoki maxraj butunicha qavsda bo'lsa, qavs yozilmaydi — uning o'rnini kasr chizig'i bosadi."""
    if len(nodes) == 1 and isinstance(nodes[0], _Group):
        group = nodes[0]
        if group.left.ch == "(" and group.right.ch == ")" and group.outer is None and group.items:
            return Row(_flatten(group.items, group.gaps))
    return Row(_flatten(nodes, [False] * len(nodes)))


def _fractions(items: list[Node], gaps: list[bool]) -> tuple[list[Node], list[bool]]:
    items, gaps = list(items), list(gaps)
    k = 0
    while k < len(items):
        node = items[k]
        if not (isinstance(node, Sym) and node.ch == "/"):
            k += 1
            continue
        a = _left(items, gaps, k)
        left = items[a:k]
        b = _right(items, gaps, k + 1, _is_digits([n for n in left if not _is(n, Cls.PUNCT)]))
        right = items[k + 1 : b]
        if not left or not right:
            k += 1
            continue
        if (
            b + 1 < len(items)
            and isinstance(items[b], Sym)
            and items[b].ch == "/"  # type: ignore[attr-defined]
            and _is_digits([*left, *right, items[b + 1]])
        ):
            k = b + 2  # sana: 25/12/2026
            continue
        rate = _rate(items, a, left, right)
        if rate is not None:
            keep, unit = rate
            items[a:b] = [*left[:keep], unit]
            gaps[a:b] = [*gaps[a : a + keep], True]
            k = a + keep + 1
            continue
        items[a:b] = [Frac(_unwrapped(left), _unwrapped(right))]
        gaps[a:b] = [gaps[a]]
        k = a + 1
    return items, gaps


def _rate(items: list[Node], start: int, left: list[Node], right: list[Node]) -> tuple[int, Node] | None:
    """Sondan keyingi `m/s`, `km/soat`, `kg/m^3` — birlik; (sonning uzunligi, birlik tuguni)."""
    digits = 0
    while digits < len(left) and (_plain(left[digits]) or "x")[0] in "0123456789.,":
        digits += 1
    if digits == 0 and not (start > 0 and _is_digits([_core(items[start - 1])])):
        return None
    top, bottom = _word(left[digits:]), _word([*right[:-1], _core(right[-1])])
    if top not in RATE_TOP or bottom not in RATE_BOTTOM:
        return None
    unit: Node = Text(f"{top}/{bottom}", capitals=True)
    last = right[-1]
    return digits, Scripts(unit, last.sub, last.sup) if isinstance(last, Scripts) else unit


# ---------------------------------------------------------------------------- qavs balandligi


def _tall(node: Node) -> bool:
    match node:
        case Frac() | Array() | Stack():
            return True
        case Fenced():
            return any(_tall(n) for n in node.body.items)
        case BigOp():
            return not node.word
        case Scripts():
            return _tall(node.base) or bool(node.sup and any(_tall(n) for n in node.sup.items))
        case Row():
            return any(_tall(n) for n in node.items)
        case Accent():
            return _tall(node.body)
        case _Group():
            return any(_tall(n) for n in node.items)
    return hasattr(node, "body") and any(_tall(n) for n in node.body.items)


def _flatten(items: list[Node], gaps: list[bool]) -> list[Node]:
    out: list[Node] = []
    for node, gap in zip(items, gaps, strict=True):
        if gap and out and _operand(out[-1]) and _starts_operand(node):
            out.append(Space(WORD_GAP))  # `x^2 dx`: yozganda qoldirilgan joy qog'ozda ham qoladi
        if not isinstance(node, _Group):
            out.append(node)
            continue
        inside = _flatten(node.items, node.gaps)
        if any(_tall(n) for n in inside):
            fenced = Fenced(node.left.ch, Row(inside), node.right.ch)
            out.append(Scripts(fenced, node.outer.sub, node.outer.sup) if node.outer else fenced)
        else:
            out += [node.left, *inside, node.outer or node.right]
    return out


def _starts_operand(node: Node) -> bool:
    core = _core(node)
    if isinstance(core, Sym):
        return core.cls in (Cls.ORD, Cls.OPEN) and core.ch not in ".,;:!'°"
    return not (isinstance(core, Text | BigOp) and core.cls == Cls.OP)
