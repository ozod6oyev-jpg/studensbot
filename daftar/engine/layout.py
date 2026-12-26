"""Matnni varaqlarga joylash: so'zlar → atomlar → qatorlar → betlar.

Atom — qatordagi eng kichik bo'lak (so'z, bo'shliq, katakli ifoda, formula).
Har atom kengligi va balandligini biladi hamda o'zini `Pen` bilan chiza oladi.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from enum import Enum
from functools import lru_cache

import skia

from daftar.engine.fonts import (
    PRINT_FONT_ID,
    Font,
    greek_font,
    hand_font,
    is_greek,
    is_print_form,
    print_form,
)
from daftar.engine.ink import CONNECTED_CATEGORIES, Pen, WordFrame
from daftar.engine.math import (
    Box,
    Curve,
    Exact,
    Glyph,
    Rule,
    Typesetter,
    index_letters,
    math_spans,
    parse,
)
from daftar.engine.math.nodes import Array, Cls, Node, Row, Space, Sym, Text
from daftar.engine.math.typeset import DIGIT_PITCH, MARK_PITCH, number_span
from daftar.engine.math.units import CAPITALS, HEADING, is_compound, unit_node
from daftar.engine.math.units import SYMBOLS as UNIT_SYMBOLS
from daftar.engine.paper import Geometry, geometry
from daftar.engine.problem import Problem, read_problem, solution_length
from daftar.engine.shapes import draw_shape, parse_shape
from daftar.engine.style import NotebookStyle, Paper
from daftar.engine.symbols import SYMBOLS, Symbol, fitted

ALIASES = {
    "ʻ": "'",  # oʻ, gʻ dagi tutuq belgisi
    "ʼ": "'",
    "‘": "'",
    "’": "'",
    "ʾ": "'",
    "“": '"',
    "”": '"',
    "«": '"',
    "»": '"',
    "−": "-",
    "–": "-",
    "—": "-",
    " ": " ",
    "△": "∆",
    "⟂": "⊥",
    "⩽": "≤",
    "⩾": "≥",
    "⟶": "→",
    "⟹": "⇒",
    "⟺": "⇔",
    "⟵": "←",
    "•": "·",
    "∙": "·",
    "⋅": "·",
    "∶": ":",
    "∣": "|",
    "~": "∼",
    "⁄": "/",
    "∕": "/",
    "ϕ": "φ",
    "ϵ": "ε",
    "∆": "Δ",
    "µ": "μ",
    "ː": ":",
    "ɡ": "g",
    "ɛ": "ε",
    "✔": "✓",
    "☑": "✓",
    "✕": "✗",
    "✖": "✗",
    "✘": "✗",
}
"""Shriftda bo'lmasa, ma'nosi bir xil belgi bilan almashtiriladi."""


def _stroke_width(path: skia.Path, length: float) -> float:
    """Shtrix qalinligi: yuzasi / uzunligi. Qiya chiziqda ham to'g'ri (balandligi esa qalinlikdan katta)."""
    measure, area = skia.PathMeasure(path, True), 0.0
    while True:
        steps = 160
        points = [measure.getPosTan(measure.getLength() * i / steps)[0] for i in range(steps)]
        area += (
            sum(a.x() * b.y() - b.x() * a.y() for a, b in zip(points, points[1:] + points[:1], strict=True))
            / 2
        )
        if not measure.nextContour():
            return abs(area) / max(length, 1e-3)


@lru_cache(64)
def _matching_symbols(font: Font) -> dict[str, Symbol]:
    """Qalam belgilari shu shrift harflarining yirikligi va qalinligida."""
    if not all(font.has(ch) for ch in "xH+-"):
        return SYMBOLS
    paths = {ch: font.path(font.shape(ch)[0].gid) for ch in "xH+-"}
    bounds = {ch: path.computeTightBounds() for ch, path in paths.items()}
    axis = -(bounds["+"].top() + bounds["+"].bottom()) / 2
    # Qalinligi o'lchanmagan shriftda qalam — chiziqchaning (`-`) qalinligi.
    pen = font.nib or min(0.1, max(0.03, _stroke_width(paths["-"], bounds["-"].width())))
    x_height, cap_height = max(0.25, -bounds["x"].top()), min(0.8, -bounds["H"].top())
    return {ch: fitted(symbol, x_height, cap_height, max(0.16, axis), pen) for ch, symbol in SYMBOLS.items()}


OWN_SIGNS = frozenset("əæðŋʒʃʌɒɔɜʊɪɑˈˌ✓✗")
"""Transkripsiya va belgilash belgilari: asosiy shriftda bo'lmasa, zaxira shriftdan emas, shu qalamda chiziladi."""
STICK_ONE = frozenset(
    [
        "architectsdaughter",
        "kalam",
        "gloriahallelujah",
        "nothingyoucoulddo",
        "shadowsintolight",
        "shadowsintolighttwo",
        "coveredbyyourgrace",
        "reeniebeanie",
    ]
)
"""Bu shriftlarda `1` tayoqcha bo'lib, `I` va `l` dan farq qilmaydi — ilmoqli qilib yoziladi."""

SHRINK_BEFORE_BREAK = 0.78
"""Uzun formula shu nisbatgacha kichraytiriladi, undan uzuni qatorlarga bo'linadi."""
BREAK_BEFORE = frozenset("=≈<>≤≥≠+-−±")
PENCIL = re.compile(r"\\qalam\{([^{}\n]*)\}")
r"""`\qalam{matn}` — shu so'zlar oddiy qalamda yoziladi."""
UNDERLINE = re.compile(r"(?<!_)__(?=[^\s_])([^\n]*?)(?<=[^\s_])__(?!_)")
"""`__so'z__`, `com__pu__ter` — tagiga chiziladi. `____` esa to'ldiriladigan bo'sh joy."""
_OPEN, _CLOSE = "\uf8f0", "\uf8f1"
"""Matn ichida tagiga chizish boshi va oxiri (uzunligi `__` bilan bir xil — o'rinlar siljimaydi)."""
_GAP = re.compile(r"_{3,}")


def _marked(text: str) -> str:
    return UNDERLINE.sub(lambda m: _OPEN * 2 + m[1] + _CLOSE * 2, text)


class Kind(Enum):
    WORD = "word"
    SPACE = "space"
    INDENT = "indent"
    """Xat boshi chekinishi (paragraf boshidagi tab) — qator boshida ham saqlanadi."""
    CELL = "cell"
    """Katak daftarda har belgisi o'z katagiga yoziladigan bo'lak (raqam, amal)."""
    MATH = "math"


DrawFn = Callable[[Pen, float, float], None]
"""(qalam, x, asosiy chiziq) → chizadi."""


@dataclass
class Atom:
    kind: Kind
    width: float
    ascent: float
    descent: float
    draw: DrawFn = field(repr=False)
    after_comma: bool = False
    start: int = -1
    """Matndagi o'rni (normalize qilingan matn bo'yicha) — betni qator chegarasidan bo'lish uchun."""
    plain: Atom | None = field(default=None, repr=False)
    """Katakdagi sonning gap ichida, oddiy so'z kabi yozilgan ko'rinishi."""


@dataclass
class Line:
    atoms: list[tuple[float, Atom]]
    """(qator boshidan x, atom)."""

    @property
    def words(self) -> int:
        return sum(1 for _, atom in self.atoms if atom.kind != Kind.SPACE)

    @property
    def empty(self) -> bool:
        return not self.atoms


@dataclass
class Layout:
    source: str
    """Joylangan matn (`normalize` dan o'tgan) — `Atom.start` shu matndagi o'rin."""
    geometry: Geometry
    lines: list[Line]
    pages: list[list[Line]]
    warnings: list[str]


# ---------------------------------------------------------------------------- belgilarni topish


@dataclass(frozen=True)
class Run:
    """Bir shriftda (yoki qalam belgisi bilan) yoziladigan belgilar ketma-ketligi."""

    font: Font | None
    """None — qalam harakatlari bilan chiziladigan belgi (`text` bitta belgi)."""
    text: str


class Builder:
    def __init__(self, style: NotebookStyle, primary: Font, secondary: Font | None) -> None:
        self.style = style
        self.primary = primary
        self.secondary = secondary
        self.size = style.font_size * primary.size_scale
        personal = style.personal
        self.stretch = personal.stretch if personal else 1.0
        self.tracking = personal.tracking if personal else 1.0
        self.cell = style.grid_cell if style.paper == Paper.GRID else 0.0
        self.connected = bool(primary.entry and primary.entry.category in CONNECTED_CATEGORIES)
        # Ulangan yozuvda ham AB, ABC kabi nomlar bosma harfda yoziladi (boshqa shriftlar o'zi shunday).
        self.print_font = hand_font(PRINT_FONT_ID, personal) if self.connected else None
        self.symbols = _matching_symbols(primary)
        self.indexed: frozenset[str] = frozenset()
        """Matnda x1, A1 ko'rinishida raqamlangan harflar — indeks bilan yoziladi."""
        self.shouting = False
        """Hozirgi satr butunlay bosh harflarda («MAVZU») — undagi so'zlar nom emas."""
        self.warnings: dict[str, None] = {}
        self.width = geometry(style).text_width
        """Hozir to'ldirilayotgan ustun kengligi (odatda butun bet)."""
        self.row = self.step = style.row_gap
        """Yozuv qatorlari orasi va qatorlar siljiydigan eng kichik qadam (zich yozuvda — yarim qator)."""
        self.digit = self.cell
        """Son ichidagi raqamlar shu kenglikka nisbatan yonma-yon turadi."""
        self.unit = self.cell or self.row / 2
        """Chizmalardagi bitta katak."""
        self.underlined = False
        """Hozir o'qilayotgan so'z tagiga chiziladigan bo'lak ichida."""
        self.squeezed = False
        """Oxirgi formula yoki chizma shu kenglikka sig'may, kichraytirildi yoki bo'lindi."""
        self._measured: dict[str, tuple[float, float, float] | None] = {}
        self._typesetter: Typesetter | None = None

    def smaller(self) -> Iterator[Builder]:
        """Shu qo'lning tobora maydaroq yozuvi — bet oxirida joy yetmaganda.

        Qatorlar qog'ozdagi chiziqda qoladi: katakda avval kasrlar orasidagi bo'sh joy qisqaradi, keyin
        har katakka bir qator yoziladi; yo'l-yo'lda eng oxirida chiziq orasiga ham yoziladi.
        """
        if self.style.paper == Paper.PLAIN:
            for k in (0.9, 0.8, 0.7, 0.6):
                yield self._resized(k, k * self.row, k * self.row, 0.0)
            return
        half = self.row / 2
        for k in (0.88, 0.76):
            yield self._resized(k, self.row, half if self.cell else self.row, self.cell)
        yield self._resized(min(0.7, 0.88 * half / self.size), half, half, self.cell / 2)

    def _resized(self, k: float, row: float, step: float, cell: float) -> Builder:
        other = Builder(self.style.with_(font_size=self.style.font_size * k), self.primary, self.secondary)
        other.row, other.step, other.cell, other.unit = row, step, cell, self.unit * k
        other.digit = min(cell, self.cell * k)
        other.indexed, other.warnings = self.indexed, self.warnings
        return other

    # -- belgi qaysi shriftdan

    def printed(self, text: str, always: bool = False) -> str:
        """Nuqta, kesma, burchak nomlari — bosma harfda; `always` — matndagi hamma bosh harf."""
        if self.print_font is None:
            return text
        if always:
            return "".join(print_form(ch) for ch in text)
        if self.shouting:
            return text
        names = _NAME if self.style.lone_names else _LONG_NAME
        return names.sub(lambda match: "".join(print_form(ch) for ch in match.group()), text)

    def _font_for(self, ch: str) -> Font | None:
        if self.print_font is not None and is_print_form(ch):
            return self.print_font
        if ch == "1" and self.primary.id in STICK_ONE:
            return None
        if self.primary.has(ch):
            return self.primary
        if ch in OWN_SIGNS or (self.primary.nib and ch in self.symbols):
            return None  # asosiy shrift qalamida chizilgani zaxira shriftdan yaxshi mos tushadi
        if self.secondary is not None and self.secondary.has(ch):
            return self.secondary
        if is_greek(ch):
            greek = greek_font()
            if greek.has(ch):
                return greek
        return None

    def resolve(self, ch: str) -> tuple[Font | None, str] | None:
        """Belgi uchun (shrift, belgi) yoki (None, belgi) — qalam belgisi. Topilmasa None."""
        font = self._font_for(ch)
        if font is not None:
            return font, ch
        alias = ALIASES.get(ch)
        if alias is not None:
            font = self._font_for(alias)
            if font is not None:
                return font, alias
            if alias in SYMBOLS:
                return None, alias
        if ch in SYMBOLS:
            return None, ch
        self.warnings[f'Shriftda topilmadi: "{ch}"'] = None
        return None

    def runs(self, word: str) -> list[Run]:
        runs: list[Run] = []
        for ch in word:
            resolved = self.resolve(ch)
            if resolved is None:
                continue
            font, out = resolved
            if font is not None and runs and runs[-1].font is font:
                runs[-1] = Run(font, runs[-1].text + out)
            else:
                runs.append(Run(font, out))
        return runs

    def char_advance(self, ch: str) -> float:
        """Bitta belgining kengligi (px)."""
        resolved = self.resolve(ch)
        if resolved is None:
            return 0.0
        font, out = resolved
        em = font.advance(out) if font is not None else self.symbols[out].advance
        return em * self.size * self.stretch * self.tracking

    # -- atomlar

    # -- formulalar uchun belgi manbai (math.GlyphSource)

    def has(self, ch: str) -> bool:
        """Belgi shriftda bormi (qalam belgisi emas)."""
        resolved = self.resolve(ch)
        return resolved is not None and resolved[0] is not None

    def measure(self, text: str) -> tuple[float, float, float] | None:
        """(kenglik, balandlik, chuqurlik) em birligida — siyohning haqiqiy chegarasi bo'yicha."""
        if text in self._measured:
            return self._measured[text]
        advance = top = bottom = 0.0
        found = False
        for run in self.runs(text):
            found = True
            if run.font is None:
                symbol = self.symbols[run.text]
                half = max((stroke.width for stroke in symbol.strokes), default=0.075) / 2
                ys = [py for stroke in symbol.strokes for _, py in stroke.points] or [0.0]
                top = max(top, max(ys) + half)
                bottom = max(bottom, half - min(ys))
                advance += symbol.advance
                continue
            for glyph in run.font.shape(run.text):
                path = run.font.path(glyph.gid)
                if path is not None:
                    bounds = path.computeTightBounds()
                    top = max(top, -bounds.top())
                    bottom = max(bottom, bounds.bottom())
                advance += glyph.advance
        result = (advance * self.stretch, top, bottom) if found else None
        self._measured[text] = result
        return result

    def draw_text(
        self, pen: Pen, text: str, x: float, baseline: float, size: float, frame: WordFrame
    ) -> None:
        connected = self.connected and len(text) > 1
        cursor = 0.0
        for run in self.runs(text):
            if run.font is None:
                pen.symbol(self.symbols[run.text], x + cursor * size, baseline, size, frame, self.size)
                cursor += self.symbols[run.text].advance * self.stretch
                continue
            start = cursor
            for glyph in run.font.shape(run.text):
                advance = glyph.advance * size * self.stretch
                gx = x + (start + glyph.x * self.stretch) * size
                pen.glyph(run.font, glyph.gid, gx, baseline, size, frame, connected, advance)
                cursor += glyph.advance * self.stretch

    @property
    def typesetter(self) -> Typesetter:
        if self._typesetter is None:
            lined = self.style.paper == Paper.LINED
            geo = geometry(self.style)
            # Qog'oz chizig'i asosiy chiziqdan biroz pastda (yozuv chiziq ustida turadi).
            offset = (geo.rule_top - geo.first_baseline) % self.row
            self._typesetter = Typesetter(
                self,
                self.size,
                cell=self.cell,
                digit=self.digit,
                ruled_pitch=self.row if lined else 0.0,
                ruled_offset=offset if lined else 0.0,
                warnings=self.warnings,
                nib=self.primary.nib,
            )
        return self._typesetter

    @property
    def max_width(self) -> float:
        return math.floor(self.width / self.cell + 1e-6) * self.cell if self.cell > 0 else self.width

    def fitted(self, box: Box) -> Box:
        """Qatorga sig'maydigan qutini kichraytiradi."""
        if box.width <= self.max_width:
            return box
        self.squeezed = self.squeezed or box.width > 1.08 * self.max_width
        return box.scaled(self.max_width / box.width)

    def listed(self, src: str) -> list[tuple[int, str]]:
        """Qatorga sig'maydigan `R = 20 Om, U = 150 V, ...` ro'yxati: har tenglik alohida (o'rni bilan)."""
        if isinstance(src, Exact) or self.typesetter.formula(self.parsed(src)).width <= self.max_width:
            return [(0, src)]
        parts, start, depth = [], 0, 0
        for match in re.finditer(r"[([{]|[)\]}]|[,;]\s+", src):
            if match.group() in "([{)]}":
                depth += 1 if match.group() in "([{" else -1
            elif depth <= 0:
                parts.append((start, src[start : match.start() + 1]))
                start = match.end()
        parts.append((start, src[start:]))
        return parts if all(re.search(r"[=<>≈≤≥]", part) for _, part in parts) else [(0, src)]

    def math(self, src: str) -> list[Atom]:
        """Formula atomlari: LaTeX → TeX qoidalari bilan joylash → qo'lyozma bilan chizish.

        Odatda bitta atom. Qatorga sig'masa — ozgina kichraytiriladi, juda uzuni esa
        `=`, `+` kabi belgilar oldidan keyingi qatorga bo'linadi.
        """
        row = self.parsed(src)
        box = self.typesetter.formula(row)
        if len(row.items) == 1 and isinstance(row.items[0], Array) and row.items[0].kind == "table":
            return [self.block(box)] if box.prims else []
        if box.width <= self.max_width / SHRINK_BEFORE_BREAK:
            boxes = [box]
        else:
            self.squeezed = True
            boxes = [self.typesetter.formula(part) for part in self._break(row)]
        return [self.box_atom(self.fitted(b)) for b in boxes if b.prims]

    def parsed(self, src: str) -> Row:
        natural = self.style.natural and not isinstance(src, Exact)
        if _OPEN in src or _CLOSE in src:
            src = src.replace(_OPEN, "").replace(_CLOSE, "")
        return parse(src, self.warnings, natural, self.indexed)

    def spans(self, text: str, every: bool = False) -> list[tuple[int, int, str]]:
        """Matndagi formulalar; `every` — matematikaga o'xshagan har bo'lak (sistema va matritsa ichida)."""
        if not self.style.math:
            return []
        return math_spans(text, self.style.natural, self.indexed, every, equations=self.cell == 0)

    def mixed(self, text: str, every: bool = False) -> Row:
        """So'z va formula aralash yozuv — jadval katagi yoki sistema qatori: `x >= 0 bo'lsa`."""
        items: list[Node] = []
        position = 0
        text = text.strip()
        for start, end, src in [*self.spans(text, every), (len(text), len(text), "")]:
            if words := text[position:start].strip():
                if items:
                    items.append(Space(0.3))
                items.append(Text(words))
                if src:
                    items.append(Space(0.3))
            items += self.parsed(src).items if src else []
            position = end
        return Row(items)

    def rows(
        self, lines: list[str], *, head: str = "", tail: str = "", kind: str, left: str, right: str
    ) -> list[Atom]:
        """Bir necha qatorda yozilgan sistema yoki matritsa: `head` va `tail` — uning yonidagi yozuv."""
        if kind == "cases":
            cells = [self._condition(line) if head else [self.mixed(line, True)] for line in lines]
        else:
            cells = [[self.mixed(cell, True) for cell in line.split()] for line in lines]
        columns = max(len(row) for row in cells)
        grid = [row + [Row()] * (columns - len(row)) for row in cells]
        block = Array(grid, ["l" if kind == "cases" else "c"] * columns, kind=kind, left=left, right=right)
        items = [*self.mixed(head, True).items, block, *self.mixed(tail, True).items]
        box = self.fitted(self.typesetter.formula(Row(items)))
        return [self.box_atom(box)] if box.prims else []

    def _condition(self, line: str) -> list[Row]:
        """`x^2, x >= 0` — bo'lakli funksiyaning ifodasi va sharti alohida ustunda."""
        value, comma, condition = line.partition(", ")
        if not comma:
            return [self.mixed(line, True)]
        return [Row([*self.mixed(value, True).items, Sym(",", Cls.PUNCT)]), self.mixed(condition, True)]

    def _break(self, row: Row) -> list[Row]:
        pieces: list[list] = [[]]
        for item in row.items:
            if isinstance(item, Sym) and item.ch in BREAK_BEFORE and pieces[-1]:
                pieces.append([])
            pieces[-1].append(item)
        limit = self.max_width / SHRINK_BEFORE_BREAK
        rows: list[Row] = []
        for piece in pieces:
            joined = Row([*rows[-1].items, *piece]) if rows else None
            if joined is not None and self.typesetter.formula(joined).width <= limit:
                rows[-1] = joined
            else:
                rows.append(Row(piece))
        return rows

    def block(self, box: Box) -> Atom:
        """Jadval yoki shakl: pastga emas, yuqoriga o'sadi — bet pastidan chiqib ketmaydi."""
        box = self.fitted(box)
        drop = max(0, math.ceil((box.depth - 0.35 * self.row) / self.step)) * self.step
        if drop:
            box.shift(-drop)
        room = (geometry(self.style).lines_per_page - 1) * self.style.row_gap
        if box.height > room:
            box = box.scaled(room / box.height)
        return self.box_atom(box)

    def table(self, rows: list[list[str]]) -> Atom | None:
        """`| a | b |` qatorlaridan chiziqli jadval; katakda oddiy matn ham, formula ham bo'ladi.

        `<<` — katak chapdagisi bilan, `^^` — tepadagisi bilan birlashgan. Betga sig'maydigan keng
        jadvalda uzun nomlar katak ichida bir necha qatorga yoziladi.
        """
        columns = max(len(row) for row in rows)
        rows = [[UNDERLINE.sub(r"\1", cell) for cell in row] for row in rows]
        texts = [[cell.strip() for cell in row] + [""] * (columns - len(row)) for row in rows]
        spans = _merged_cells(texts)
        box = Box()
        for limit in (math.inf, 8, 6, 4.5, 3):
            node = Array(
                [
                    [
                        self._cell(text, limit * self.size * spans.get((r, c), (1, 1))[1])
                        for c, text in enumerate(row)
                    ]
                    for r, row in enumerate(texts)
                ],
                ["c"] * columns,
                kind="table",
                spans=spans,
                vlines=set(range(columns + 1)),
                hlines=set(range(len(rows) + 1)),
            )
            box = self.typesetter.formula(Row([node]))
            if box.width <= self.max_width:
                break
        return self.block(box) if box.prims else None

    def _cell(self, text: str, limit: float) -> Row:
        """Jadval katagi; `limit` dan keng yozuv so'z orasidan bo'linib, ustma-ust yoziladi."""
        if is_compound(text):
            return Row([unit_node(text)])
        heading = HEADING.match(text)
        pieces = self._pieces(heading["name"] if heading else text)
        if heading:
            unit = unit_node(heading["unit"] or heading["inside"])
            if heading["unit"]:
                pieces[-1] = pieces[-1] + "," if isinstance(pieces[-1], str) else [*pieces[-1], _COMMA]
                pieces.append([unit])
            else:
                pieces.append([Sym("(", Cls.OPEN), unit, Sym(")", Cls.CLOSE)])
        lines: list[Row] = []
        taken: list[str | list[Node]] = []
        for i in range(len(pieces)):
            joined = _joined([*taken, pieces[i]]) if i else None
            if joined is not None and self.typesetter.formula(joined).width <= limit:
                lines[-1] = joined
                taken.append(pieces[i])
            else:
                taken = [pieces[i]]
                lines.append(_joined(taken))
        if len(lines) < 2:
            return lines[0] if lines else Row()
        return Row([Array([[line] for line in lines], ["c"], kind="stack")])

    def _pieces(self, text: str) -> list[str | list[Node]]:
        """Katakdagi so'zlar va formulalar — alohida-alohida."""
        pieces: list[str | list[Node]] = []
        position = 0
        for start, end, src in [*self.spans(text), (len(text), len(text), "")]:
            pieces += text[position:start].split()
            if src:
                pieces.append(self.parsed(src).items)
            position = end
        return pieces

    def shape(self, line: str) -> Atom | None:
        spec = parse_shape(line)
        if spec is None:
            return None
        try:
            box = draw_shape(spec, self, self.size, self.unit, self.typesetter.ruled_pitch)
            box.shift(self.typesetter.ruled_offset)
        except (ValueError, SyntaxError, ArithmeticError, RecursionError):
            self.warnings[f'Shakl tushunarsiz: "{line.strip()}"'] = None
            return None
        return self.block(box) if box.prims else None

    def box_atom(self, box: Box) -> Atom:
        size = self.size
        prims = box.prims
        width = box.width

        def draw(pen: Pen, x: float, baseline: float) -> None:
            frame = pen.begin_formula(x, width, baseline, size)
            for prim in prims:
                if isinstance(prim, Glyph):
                    self.draw_text(pen, prim.text, x + prim.x, baseline + prim.y, prim.size, frame)
                elif isinstance(prim, Rule):
                    ends = [(x + prim.x1, baseline + prim.y1), (x + prim.x2, baseline + prim.y2)]
                    if prim.drawing:
                        pen.sketch(ends, prim.width)
                        continue
                    pen.line(*ends[0], *ends[1], prim.width, frame=frame, baseline=baseline)
                elif isinstance(prim, Curve):
                    points = [(x + px, baseline + py) for px, py in prim.points]
                    if prim.drawing:
                        pen.sketch(points, prim.width)
                    else:
                        pen.curve(points, prim.width, frame, prim.smooth, baseline)

        return Atom(Kind.MATH, width, box.height, box.depth, draw)

    def space(self) -> Atom:
        em = self.primary.advance(" ") if self.primary.has(" ") else 0.26
        width = max(em, 0.22) * self.size * 1.06 * self.stretch * max(1.0, self.tracking * 0.6)
        space = Atom(Kind.SPACE, width, 0.0, 0.0, _draw_nothing)
        return self.underscored(space) if self.underlined else space

    def indent(self) -> Atom:
        return Atom(Kind.INDENT, max(self.space().width * 4, self.size * 1.6), 0.0, 0.0, _draw_nothing)

    def underscored(self, atom: Atom) -> Atom:
        """Butunicha tagiga chizilgan atom (formula yoki so'zlar orasidagi bo'shliq)."""
        draw, width = atom.draw, atom.width
        drop, thickness = max(0.15 * self.size, atom.descent + 0.05 * self.size), self.typesetter.rule

        def with_line(pen: Pen, x: float, baseline: float) -> None:
            draw(pen, x, baseline)
            pen.line(x, baseline + drop, x + width, baseline + drop, thickness, baseline=baseline)

        return replace(atom, draw=with_line)

    def _underlines(self, word: str) -> tuple[str, list[tuple[int, int, float]]]:
        """Belgilarsiz so'z va undagi chiziqlar: (boshi, oxiri, asosiy chiziqdan qancha pastda — em)."""
        clean, lines, start = "", [], 0
        for ch in word:
            if ch not in (_OPEN, _CLOSE):
                clean += ch
                continue
            if self.underlined and ch == _CLOSE and len(clean) > start:
                lines.append((start, len(clean), 0.15))
            self.underlined, start = ch == _OPEN, len(clean)
        if self.underlined and len(clean) > start:
            lines.append((start, len(clean), 0.15))
        return clean, lines + [(m.start(), m.end(), 0.05) for m in _GAP.finditer(clean)]

    def word(self, word: str) -> Atom | None:
        word, lines = self._underlines(word)
        if lines:
            return self.plain_word(word, lines)
        # Inglizcha matnda yakka harf va raqam ham gapning so'zi: «Q: …», «A: …» katakka bo'linmaydi.
        if self.cell > 0 and self.style.lone_names and is_cell_token(word):
            atom = self.cell_word(word)
            if atom is not None and not _OPERATOR.search(word):
                atom.plain = self.plain_word(word)
            return atom
        return self.plain_word(word)

    def _width(self, text: str) -> float:
        """Shu yozuvning kengligi (px)."""
        ems = (
            self.symbols[r.text].advance if r.font is None else r.font.advance(r.text)
            for r in self.runs(text)
        )
        return sum(ems) * self.size * self.stretch * self.tracking

    def plain_word(self, word: str, lines: list[tuple[int, int, float]] | None = None) -> Atom | None:
        """So'z; `lines` — uning tagidagi chiziqlar (`_underlines`). `____` harf emas, bitta chiziq."""
        gaps = bool(_GAP.search(word))
        literal = bool(_ENGLISH_APOSTROPHE.search(word))
        word = self.printed(word, always=self.style.natural and _is_unit_word(word))
        size = self.size
        factor = self.stretch * self.tracking
        pieces: list[tuple[Font | None, int | str, float, float]] = []
        cursor = 0.0
        for run in self.runs(word):
            if run.font is None:
                advance = self.symbols[run.text].advance * size * factor
                pieces.append((None, run.text, cursor, advance))
                cursor += advance
                continue
            start = cursor
            for glyph in run.font.shape(run.text, literal):
                advance = glyph.advance * size * factor
                if gaps and run.text[glyph.cluster] == "_":
                    cursor += advance
                    continue
                # `glyph.x` — run boshidan (kerning va siljish bilan) hisoblangan joy.
                pieces.append((run.font, glyph.gid, start + glyph.x * size * factor, advance))
                cursor += advance
        if not pieces and not gaps:
            return None

        width = cursor
        connected = self.connected
        rules = [(self._width(word[:a]), self._width(word[:b]), drop * size) for a, b, drop in lines or ()]

        def draw(pen: Pen, x: float, baseline: float) -> None:
            frame = pen.begin_word(x, width, baseline, size, connected)
            for font, glyph, offset, advance in pieces:
                if font is None:
                    pen.symbol(self.symbols[str(glyph)], x + offset, baseline, size, frame)
                else:
                    pen.glyph(font, int(glyph), x + offset, baseline, size, frame, connected, advance)
            for a, b, drop in rules:
                y = baseline + drop
                pen.line(x + a, y, x + b, y, self.typesetter.rule, frame=frame, baseline=baseline)

        return Atom(Kind.WORD, width, 0.74 * size, 0.26 * size, draw)

    def cell_word(self, word: str) -> Atom | None:
        """Katak daftar: amal va harflar o'z katagining o'rtasida, son raqamlari esa yonma-yon."""
        cell = self.cell
        size = self.size
        pieces: list[tuple[str, float]] = []
        cells = 0
        for token in _NUMBER_OR_CHAR.findall(word):
            if len(token) > 1:
                cells += self._place_number(token, cells * cell, pieces)
                continue
            ch = self.printed(token, always=True)
            if self.resolve(ch) is None:
                continue
            advance = self.char_advance(ch)
            if ch in ".," and cells > 0:
                # Vergul va nuqta (o'nli kasr, gap oxiri) oldingi katak chetiga yoziladi.
                pieces.append((ch, cells * cell - advance * 0.55))
                continue
            pieces.append((ch, cells * cell + max(0.0, (cell - advance) / 2)))
            cells += 1
        if not pieces:
            return None
        width = max(1, cells) * cell

        def draw(pen: Pen, x: float, baseline: float) -> None:
            for ch, offset in pieces:
                resolved = self.resolve(ch)
                if resolved is None:
                    continue
                font, out = resolved
                if font is None:
                    pen.symbol(self.symbols[out], x + offset, baseline, size, None)
                    continue
                for glyph in font.shape(out):
                    advance = glyph.advance * size * self.stretch
                    pen.glyph(font, glyph.gid, x + offset, baseline, size, None, False, advance)

        return Atom(Kind.CELL, width, 0.74 * size, 0.26 * size, draw)

    def _place_number(self, number: str, start: float, pieces: list[tuple[str, float]]) -> int:
        """Ko'p xonali son: raqamlar bir-biriga yaqin, son o'z kataklari o'rtasida."""
        cell = self.cell
        slots: list[tuple[str, float, float]] = []
        x = 0.0
        for ch in number:
            advance = self.char_advance(ch)
            pitch = max(DIGIT_PITCH * self.digit, advance) if ch.isdigit() else MARK_PITCH * self.digit
            slots.append((ch, x + (pitch - advance) / 2, pitch))
            x += pitch
        cells = number_span(x, cell)
        shift = start + (cells * cell - x) / 2
        pieces += [(ch, shift + offset) for ch, offset, _ in slots]
        return cells


_OPTION = re.compile(r"(?:^\s*|(?<=\s))([A-Ea-eАБВГ])\)\s*(?=\S)")
_COMMA = Sym(",", Cls.PUNCT)


def _joined(pieces: list[str | list[Node]]) -> Row:
    """Katakdagi bo'laklar bitta qatorda: yonma-yon so'zlar bitta yozuv, formulalar orasida bo'shliq."""
    items: list[Node] = []
    for piece in pieces:
        last = items[-1] if items else None
        if isinstance(piece, str) and isinstance(last, Text) and not last.capitals:
            items[-1] = Text(f"{last.text} {piece}")
            continue
        if items:
            items.append(Space(0.3))
        items += [Text(piece)] if isinstance(piece, str) else piece
    return Row(items)


def _merged_cells(texts: list[list[str]]) -> dict[tuple[int, int], tuple[int, int]]:
    """`<<` va `^^` belgilari qaysi katakka qo'shilishini topadi (belgilarning o'zi o'chiriladi)."""
    spans: dict[tuple[int, int], tuple[int, int]] = {}
    for r, row in enumerate(texts):
        for c, text in enumerate(row):
            if text in ("<<", "^^"):
                continue
            wide = 1
            while c + wide < len(row) and row[c + wide] == "<<":
                wide += 1
            high = 1
            while r + high < len(texts) and texts[r + high][c] == "^^":
                high += 1
            if wide > 1 or high > 1:
                spans[r, c] = (high, wide)
    for row in texts:
        row[:] = ["" if text in ("<<", "^^") else text for text in row]
    return spans


def _is_unit_word(word: str) -> bool:
    """`mkC,`, `kV/m`, `Pa` — bosh harfi bor birlik: matnda ham bosma harf bilan."""
    parts = re.split(r"[/·]", word.strip(".,;:!?()"))
    return parts[0] in CAPITALS or (len(parts) > 1 and all(part in UNIT_SYMBOLS for part in parts))


def _draw_nothing(pen: Pen, x: float, baseline: float) -> None:
    return None


# ---------------------------------------------------------------------------- katak daftar

_LONG = r"[A-Z]{2,4}(?=(?:ning|ni|ga|da|dan|li|lar\w*)?(?![\w'ʻʼ‘’`]))"
_LONG_NAME = re.compile(rf"(?<![\w'ʻʼ‘’`]){_LONG}")
_NAME = re.compile(rf"(?<![\w'ʻʼ‘’`])(?:{_LONG}|[A-TV-Z](?![\w'ʻʼ‘’`.\-]))")
"""Matndagi nomlar: AB, ABC, ABning yoki yakka harf (`A nuqta`). «U» — olmosh, «A.» — ism bosh harfi."""

_ENGLISH_APOSTROPHE = re.compile(r"[ogOG]['’](?:s|d|ll|ve|re)\b|\b[oO]['’]clock\b|\bO['’][A-Z][a-z]+")
"""Inglizcha apostrof: dog's, who'll, o'clock — bu yerda o', g' o'zbekcha harf emas."""

_NUMBER_OR_CHAR = re.compile(r"\d+(?:[.,]\d+)*|.")
_OPERATOR = re.compile(r"[+−=×·:÷<>≤≥≠]")

_CELL_CHARS = re.compile(r"^[0-9a-zA-Z+\-−=×·:÷.,()<>%≤≥≠]+$")


def is_cell_token(word: str) -> bool:
    """Raqamlar, amallar va qisqa ifodalar (`5x`, `2a`) — har belgi alohida katakka."""
    if not _CELL_CHARS.match(word):
        return False
    if re.search(r"[a-zA-Z]{2,}", word) or re.fullmatch(r"\w{1,3}\)[.,]?", word):
        return False  # ichida so'z bor: «5-misol», «Javob:»; ro'yxat raqami: «a)», «1)»
    if re.search(r"[0-9+\-−=×·:÷<>%≤≥≠()]", word):
        return True
    return len(word.replace(".", "").replace(",", "")) <= 1


SNAPPED = frozenset({Kind.CELL, Kind.MATH})
"""Katak daftarda katak chegarasidan boshlanadigan atomlar."""


def snap_to_cells(atoms: list[Atom], cell: float) -> list[Atom]:
    """Katak daftar: raqam/formula kengligi katakka karrali; ular orasidagi bo'shliq katak olmaydi.

    «125 + 37 = 162» ketma-ket kataklarga yoziladi; verguldan keyin — bitta bo'sh katak.
    Oddiy so'zlar tabiiy kengligida qoladi (so'zlar orasida ortiqcha keng joy qolmasin).
    Gap ichidagi yolg'iz son («uzunligi 10 sm») ham so'zlar kabi yoziladi: katakka bog'lanmaydi.
    """
    solid = [atom for atom in atoms if atom.kind != Kind.SPACE]
    lone: dict[int, Atom] = {}
    for i, atom in enumerate(solid):
        around = {a.kind for a in (*solid[max(0, i - 1) : i], *solid[i + 1 : i + 2])}
        if atom.plain is not None and Kind.WORD in around and not around & SNAPPED:
            lone[id(atom)] = replace(atom.plain, start=atom.start)
    atoms = [lone.get(id(atom), atom) for atom in atoms]
    out: list[Atom] = []
    for i, atom in enumerate(atoms):
        if atom.kind == Kind.SPACE:
            prev = atoms[i - 1].kind if i > 0 else None
            nxt = atoms[i + 1].kind if i + 1 < len(atoms) else None
            if prev in SNAPPED and nxt in SNAPPED:
                out.append(replace(atom, width=cell if atom.after_comma else 0.0))
                continue
            if nxt in SNAPPED:
                # Ifoda baribir keyingi katakdan boshlanadi — bo'shliq ikki marta qo'shilmasin.
                out.append(replace(atom, width=atom.width * 0.4))
                continue
            out.append(atom)
            continue
        if atom.kind in SNAPPED:
            after = next((a.kind for a in atoms[i + 1 : i + 3] if a.kind != Kind.SPACE), None)
            if atom.kind == Kind.MATH and after == Kind.WORD:
                out.append(atom)  # keyingi so'z katakka bog'lanmaydi — orada ortiqcha joy qolmasin
                continue
            cells = max(1, math.ceil(atom.width / cell - 0.12))
            out.append(replace(atom, width=cells * cell))
            continue
        out.append(atom)
    return out


# ---------------------------------------------------------------------------- paragraf → qatorlar


def build_atoms(paragraph: str, builder: Builder, offset: int = 0) -> list[Atom]:
    """Paragrafni atomlarga bo'ladi. `offset` — paragrafning butun matndagi boshlanishi."""
    atoms: list[Atom] = []
    word = ""
    word_start = 0
    last_word = ""

    def flush() -> None:
        nonlocal word, last_word
        if word:
            atom = builder.word(word)
            if atom is not None:
                atom.start = offset + word_start
                atoms.append(atom)
            last_word = word
            word = ""

    def push_space(at: int) -> None:
        if not atoms or atoms[-1].kind == Kind.SPACE:
            return
        space = builder.space()
        space.after_comma = last_word.endswith((",", ";"))
        space.start = offset + at
        atoms.append(space)

    spans = {start: (end, src) for start, end, src in builder.spans(paragraph)}
    i = 0
    while i < len(paragraph):
        if i in spans:
            end, src = spans[i]
            flush()
            for shift, part in builder.listed(src):
                if shift:
                    push_space(i + shift - 1)
                for atom in builder.math(part):
                    if builder.underlined or _OPEN in part:
                        atom = builder.underscored(atom)
                    atom.start = offset + i + shift
                    atoms.append(atom)
                last_word = part
                builder.underlined = _OPEN in part or (builder.underlined and _CLOSE not in part)
            i = end
            continue
        ch = paragraph[i]
        i += 1
        if ch == "\t":
            flush()
            if not atoms:
                indent = builder.indent()
                indent.start = offset + i - 1
                atoms.append(indent)
                continue
            for _ in range(4):
                push_space(i - 1)
            continue
        if ch == " ":
            flush()
            push_space(i - 1)
            continue
        if not word:
            word_start = i - 1
        word += ch
    flush()
    return atoms


def wrap(atoms: list[Atom], max_width: float, cell: float = 0.0) -> list[Line]:
    """Atomlarni qatorlarga bo'ladi: o'ng chegaradan oshsa, keyingi qatorga.

    `cell` > 0 (katak daftar) — raqam va formulalar katak chegarasidan boshlanadi.
    """
    lines: list[Line] = []
    current: list[tuple[float, Atom]] = []
    cursor = 0.0

    def push() -> None:
        nonlocal current, cursor
        while current and current[-1][1].kind == Kind.SPACE:
            current.pop()
        if current:
            lines.append(Line(current))
        current = []
        cursor = 0.0

    def start_of(atom: Atom) -> float:
        if cell > 0 and atom.kind in SNAPPED:
            return math.ceil(cursor / cell - 1e-6) * cell
        return cursor

    for atom in atoms:
        if start_of(atom) + atom.width > max_width and current:
            push()
            if atom.kind == Kind.SPACE:
                continue
        if atom.kind == Kind.SPACE and not current:
            continue
        cursor = start_of(atom)
        current.append((cursor, atom))
        cursor += atom.width
    push()
    return lines


class Spacer:
    """Qatorlarni ketma-ket qo'yadi; baland ifodalar uchun kerakli bo'sh qatorlar qoldiradi.

    Qo'shni ikki qator orasida joy yetmasa (yuqoridagining pastki qismi + pastdagining
    yuqori qismi qator oralig'idan katta) — orasiga bo'sh qator qo'shiladi. Shunda kasr,
    matritsa, limit va integral bir-biriga tegmaydi. Oddiy matn esa harf yirik bo'lsa ham
    har qatorga yoziladi: daftarda yirik yozgan odam ham chiziq tashlab ketmaydi.
    """

    TEXT_ASCENT, TEXT_DESCENT = 0.66, 0.26
    """Oddiy so'z qatordan (qator oralig'iga nisbatan) shundan ko'p joy so'ramaydi."""

    def __init__(self, line_gap: float, row: float = 0.0) -> None:
        self.gap = line_gap
        self.row = row or line_gap
        """Oddiy yozuv qatorining balandligi — qadam (`gap`) undan mayda bo'lishi mumkin."""
        self.lines: list[Line] = []
        self._last: int | None = None
        self._last_descent = 0.0

    def copy(self) -> Spacer:
        other = Spacer(self.gap, self.row)
        other.lines, other._last, other._last_descent = list(self.lines), self._last, self._last_descent
        return other

    def hanging(self, total: int) -> float:
        """Shu ustun `total` qatorli blokning oxirgi qatoridan qancha pastga chiqadi."""
        return self._last_descent - (total - 1 - self._last) * self.gap if self._last is not None else 0.0

    def new_page(self, left: int) -> None:
        self.lines += [Line([]) for _ in range(left)]
        self._last = None

    def add_block(self, lines: list[Line], hanging: float) -> None:
        """Oralari hisoblab bo'lingan qatorlar (masala ustunlari) — o'zgarishsiz qo'yiladi."""
        self.add(lines[0])
        self.lines += lines[1:]
        self._last = len(self.lines) - 1
        self._last_descent = hanging

    def _claim(self, atom: Atom, extent: float, share: float) -> float:
        return min(extent, share * self.row) if atom.kind in (Kind.WORD, Kind.CELL) else extent

    def add(self, line: Line) -> None:
        if line.empty:
            self.lines.append(line)
            return
        ascent = max(self._claim(atom, atom.ascent, self.TEXT_ASCENT) for _, atom in line.atoms)
        descent = max(self._claim(atom, atom.descent, self.TEXT_DESCENT) for _, atom in line.atoms)
        if self._last is None:
            blanks = max(0, math.ceil((ascent - self.gap * 0.98) / self.gap))
        else:
            need = max(self.row, self._last_descent + ascent + 0.08 * self.row)
            room = (len(self.lines) - self._last) * self.gap
            blanks = max(0, math.ceil((need - room) / self.gap - 1e-9))
        self.lines.extend(Line([]) for _ in range(blanks))
        self.lines.append(line)
        self._last = len(self.lines) - 1
        self._last_descent = descent


_SYSTEM_ROW = re.compile(r"^(?P<head>[^{}]*?)[{⎧⎨⎩⎪]\s*(?P<row>[^{}]+)$")
_MATRIX_ROW = re.compile(
    r"^\s*(?P<head>[^()\[\]|]*?=)?\s*(?P<left>[(\[|])(?P<row>[^()\[\]|;]+)(?P<right>[)\]|])\s*(?P<tail>[^()\[\]|]*)$"
)


@dataclass
class Block:
    """Bir necha qatorda yozilgan bitta ifoda: sistema yoki matritsa."""

    lines: list[str]
    count: int
    """Matndagi nechta qatorni egallagan."""
    kind: str
    left: str
    right: str
    head: str = ""
    tail: str = ""


def _system(lines: list[str]) -> Block | None:
    """Yopilmagan `{` bilan boshlangan qatorlar: `{ x + y = 5` / `{ x - y = 1` yoki `f(x) = { x^2, x > 0; -x, x <= 0`."""
    first = _SYSTEM_ROW.match(lines[0])
    if first is None or "\\" in first["head"] or "$" in lines[0] or not _short_head(first["head"]):
        return None
    rows = [part for part in first["row"].split(";") if part.strip()]
    count = 1
    while count < len(lines):
        match = _SYSTEM_ROW.match(lines[count])
        if match is None or match["head"].strip():
            break
        rows += [part for part in match["row"].split(";") if part.strip()]
        count += 1
    if len(rows) < 2 or not any(ch in row for row in rows for ch in "=<>≤≥≠,"):
        return None
    return Block(rows, count, "cases", "{", ".", first["head"].strip())


def _short_head(head: str) -> bool:
    """Sistema oldida faqat `f(x) =`, `1)` kabi qisqa yozuv bo'ladi, gap emas."""
    return not head.strip() or head.strip().endswith("=") or len(head.strip()) <= 4


def _matrix(lines: list[str]) -> Block | None:
    """Ustma-ust yozilgan matritsa: `A = (1 2 3)` / `(4 5 6)`; `|1 2|` / `|3 4|` — determinant."""
    matches = []
    for line in lines:
        match = _MATRIX_ROW.match(line)
        if match is None or (matches and (match["head"] or match["left"] != matches[0]["left"])):
            break
        matches.append(match)
    rows = [match["row"].split() for match in matches]
    width = len(rows[0]) if rows else 0
    if width < 2:
        return None
    count = next((i for i, row in enumerate(rows) if len(row) != width), len(rows))
    cells = [cell for row in rows[:count] for cell in row]
    if count < 2 or any(len(cell) > 12 or re.search(r"[^\W\d_]{4}", cell) or cell in "+-=" for cell in cells):
        return None
    tail = " ".join(match["tail"] for match in matches[:count] if match["tail"].strip())
    return Block(
        [" ".join(row) for row in rows[:count]],
        count,
        "matrix",
        matches[0]["left"],
        matches[0]["right"],
        matches[0]["head"] or "",
        tail,
    )


_LONG_CAPS = re.compile(r"[^\W\d_]{5,}")
_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_RULE = re.compile(r"^[\s|:\-]+$")


def _pencil_atom(atom: Atom) -> Atom:
    draw = atom.draw

    def with_pencil(pen: Pen, x: float, baseline: float) -> None:
        with pen.pencil(always=True):
            draw(pen, x, baseline)

    return replace(atom, draw=with_pencil)


def _lowered(atom: Atom, dy: float) -> Atom:
    """Shu atom qator chizig'idan `dy` pastroqda (zich yozuvda ikki chiziq orasidagi qator)."""
    if dy < 0.01:
        return atom
    draw = atom.draw

    def lower(pen: Pen, x: float, baseline: float) -> None:
        draw(pen, x, baseline + dy)

    return replace(atom, draw=lower, ascent=atom.ascent - dy, descent=atom.descent + dy)


def paragraph_atoms(paragraph: str, builder: Builder, start: int) -> list[Atom]:
    r"""Paragraf atomlari; `\qalam{...}` ichidagisi qalamda yoziladi."""
    atoms: list[Atom] = []
    position = 0
    for match in PENCIL.finditer(paragraph):
        atoms += build_atoms(paragraph[position : match.start()], builder, start + position)
        if atoms and paragraph[match.start() - 1] == " " and atoms[-1].kind != Kind.SPACE:
            atoms.append(builder.space())
        inner = [_pencil_atom(a) for a in build_atoms(match.group(1), builder, start + match.start(1))]
        for atom in inner:
            atom.start = start + match.start()  # bet chegarasi buyruq ichidan o'tmasin
        atoms += inner
        position = match.end()
        if paragraph[position : position + 1] == " ":
            atoms.append(replace(builder.space(), start=start + position))
    return atoms + build_atoms(paragraph[position:], builder, start + position)


def normalize(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00ad", "").replace("\u00a0", " ")


class Flow:
    """Paragraflarni berilgan kenglikda qatorlarga joylaydi: butun bet yoki masalaning bitta ustuni."""

    def __init__(self, builder: Builder, width: float, per_page: int, columns: bool = False) -> None:
        self.builder = builder
        self.width = width
        self.per_page = per_page
        self.columns = columns
        """«Berilgan | Yechish» ustunlari chiziladimi (ustunning ichida — yo'q)."""
        self.spacer = Spacer(builder.step, builder.row)

    def step(self, lines: list[tuple[int, str]], n: int) -> int:
        """`lines[n]` dan boshlangan paragraf yoki blokni joylaydi; nechta qator olganini qaytaradi."""
        builder, spacer = self.builder, self.spacer
        builder.width = self.width
        start, paragraph = lines[n]
        if builder.style.math:
            count = self._problem(lines, n) if self.columns else 0
            count = count or self._system(lines, n) or self._table(lines, n)
            if count:
                return count
        builder.shouting = not any(ch.islower() for ch in paragraph) and bool(_LONG_CAPS.search(paragraph))
        shape = builder.shape(paragraph) if builder.style.math else None
        if shape is not None:
            shape.start = start
            spacer.add(Line([(0.0, shape)]))
            return 1
        options = self._options(paragraph, start) if builder.style.math else []
        for line in options:
            spacer.add(line)
        if options:
            return 1
        heading = paragraph.startswith("# ")
        rows = self._rows(paragraph[2:].strip(), start + 2) if heading else self._rows(paragraph, start)
        if not rows:
            spacer.add(Line([]))  # bo'sh qator — daftarda tashlab ketilgan joy
            return 1
        if heading:
            rows[0].atoms[0][1].start = start  # `#` belgisi sarlavha bilan birga ko'chadi
        for line in rows:
            if heading:
                shift = max(0.0, (self.width - _extent(line)) / 2)
                if builder.cell > 0:
                    shift = round(shift / builder.cell) * builder.cell
                line.atoms = [(x + shift, atom) for x, atom in line.atoms]
            spacer.add(line)
        return 1

    def _rows(self, text: str, start: int, width: float | None = None) -> list[Line]:
        """Oddiy paragraf qatorlari."""
        builder = self.builder
        width = self.width if width is None else width
        builder.width = width
        builder.underlined = False
        atoms = paragraph_atoms(_marked(text), builder, start) if text.strip() else []
        if builder.cell > 0:
            atoms = snap_to_cells(atoms, builder.cell)
        return wrap(atoms, width, builder.cell)

    def _options(self, text: str, start: int) -> list[Line]:
        """Test javoblari bir qatorda yozilgan bo'lsa (`A) 5 N B) 10 N C) 15 N`) — teng ustunlarda."""
        marks = [m for m in _OPTION.finditer(text)]
        letters = "".join(m[1] for m in marks)
        if len(marks) < 3 or marks[0].start() or letters.upper() not in ("ABC", "ABCD", "ABCDE", "АБВГ"):
            return []
        ends = [*(m.start() for m in marks[1:]), len(text)]
        parts = [text[m.start() : end].strip() for m, end in zip(marks, ends, strict=True)]
        for columns in (len(parts), 2):
            width = self.width / columns
            if self.builder.cell > 0:
                width = math.floor(width / self.builder.cell) * self.builder.cell
            cells = [self._rows(part, start, width) for part in parts]
            if all(len(rows) == 1 for rows in cells):
                lines = []
                for i in range(0, len(cells), columns):
                    row = cells[i : i + columns]
                    lines.append(
                        Line(
                            [(k * width + x, atom) for k, rows in enumerate(row) for x, atom in rows[0].atoms]
                        )
                    )
                for line in lines:
                    for _, atom in line.atoms:
                        atom.start = start
                return lines
        return []

    def _system(self, lines: list[tuple[int, str]], n: int) -> int:
        texts = [text for _, text in lines[n:]]
        block = _system(texts) or _matrix(texts)
        if block is None:
            return 0
        atoms = self.builder.rows(
            block.lines, head=block.head, tail=block.tail, kind=block.kind, left=block.left, right=block.right
        )
        for atom in atoms:
            atom.start = lines[n][0]
            self.spacer.add(Line([(0.0, atom)]))
        return block.count

    def _table(self, lines: list[tuple[int, str]], n: int) -> int:
        count = 0
        rows: list[tuple[int, list[str]]] = []
        while n + count < len(lines) and _TABLE_ROW.match(lines[n + count][1]):
            start, text = lines[n + count]
            if not _TABLE_RULE.match(text):
                rows.append((start, text.strip()[1:-1].split("|")))
            count += 1
        # Uzun jadval betga sig'adigan bo'laklarga bo'linadi.
        chunk = max(2, self.per_page - 3)
        for i in range(0, len(rows), chunk):
            part = rows[i : i + chunk]
            atom = self.builder.table([row for _, row in part])
            if atom is not None:
                atom.start = part[0][0]
                self.spacer.add(Line([(0.0, atom)]))
        return count

    def _problem(self, lines: list[tuple[int, str]], n: int) -> int:
        """Masala: «Berilgan | XBS | Yechish» ustunlari, yechimning davomi — ular ostida, butun enida.

        Bet oxirida joy yetmasa, masala boshidan javobigacha maydaroq yoziladi; eng mayda yozuvda ham
        sig'masagina keyingi betdan boshlanadi.
        """
        texts = [text for _, text in lines[n:]]
        problem = read_problem(texts[:24])
        if problem is None:
            return 0
        end = n + problem.count + solution_length(texts[problem.count :])
        usual = self._columns(problem, lines, n)
        if usual is None:
            return 0
        rows, hanging, used = usual
        starts = [self.spacer]
        if at := len(self.spacer.lines) % self.per_page:
            starts.append(self.spacer.copy())
            starts[-1].new_page(self.per_page - at)
        small: list[tuple[list[Line], float]] | None = None
        for start in starts:
            room = (len(start.lines) // self.per_page + 1) * self.per_page
            flow = Flow(self.builder, self.width, self.per_page)
            flow.spacer = start.copy()
            flow.spacer.add_block(rows, hanging)
            placed, k = flow.spacer.copy(), n + used
            while k < end and len(flow.spacer.lines) <= room:
                k += flow.step(lines, k)
            if len(flow.spacer.lines) <= room:
                self.spacer = placed
                return used
            if small is None:
                small = [
                    block for b in self.builder.smaller() if (block := self._dense(b, problem, lines, n, end))
                ]
            for block in small:
                trial = start.copy()
                trial.add_block(*block)
                if len(trial.lines) <= room:
                    self.spacer = trial
                    return end - n
        if len(rows) > self.per_page:
            return 0
        # Butun betga ham sig'maydigan uzun masala: ustunlari bo'linmaydi, davomi keyingi betga o'tadi.
        for start in starts:
            room = (len(start.lines) // self.per_page + 1) * self.per_page
            self.spacer = start.copy()
            self.spacer.add_block(rows, hanging)
            if len(self.spacer.lines) <= room:
                break
        return used

    def _dense(
        self, builder: Builder, problem: Problem, lines: list[tuple[int, str]], n: int, end: int
    ) -> tuple[list[Line], float] | None:
        """Butun masala maydaroq yozuvda: oraliq qatorlari betning oddiy qatorlariga bog'langan bitta blok."""
        flow = Flow(builder, self.width, round(self.per_page * self.builder.row / builder.step))
        block = flow._columns(problem, lines, n)
        if block is None:
            return None
        flow.spacer.add_block(block[0], block[1])
        k = n + block[2]
        while k < end:
            k += flow.step(lines, k)
        step, gap = builder.step, self.builder.row
        written = flow.spacer.lines
        total = math.floor((len(written) - 1) * step / gap + 1e-6) + 1
        rows = [Line([]) for _ in range(total)]
        for i, line in enumerate(written):
            row = math.floor(i * step / gap + 1e-6)
            rows[row].atoms += [(x, _lowered(atom, i * step - row * gap)) for x, atom in line.atoms]
        for row in rows:
            for _, atom in row.atoms:
                atom.start = lines[n][0]
        return rows, flow.spacer.hanging(len(written)) + (len(written) - 1) * step - (total - 1) * gap

    def _columns(
        self, problem: Problem, lines: list[tuple[int, str]], n: int
    ) -> tuple[list[Line], float, int] | None:
        """Ustunlar bloki: qatorlari, oxirgisidan qancha pastga chiqishi va matnning nechta qatorini olgani.

        Hammasining matndagi o'rni bir xil, shuning uchun bet chegarasi ularni bo'lmaydi.
        """
        builder, start = self.builder, lines[n][0]
        left, edges, rule = self._given(problem, start)
        pad = builder.cell or 0.35 * builder.size
        x = edges[-1] + pad
        right = Flow(builder, self.width - x, self.per_page)
        if right.width < 0.36 * self.width:
            return None
        for text in problem.solve:
            right.step([(start, text)], 0)
        used = problem.count
        end = n + used + solution_length([text for _, text in lines[n + used :]])
        while n + used < end and lines[n + used][1].strip():
            taken = self._beside(left, right, lines, n + used)
            if not taken:
                break
            used += taken
        total = max(len(left.lines), len(right.spacer.lines))
        rows = [Line([]) for _ in range(total)]
        for shift, column in ((0.0, left.lines), (x, right.spacer.lines)):
            for row, line in zip(rows, column, strict=False):
                row.atoms += [(shift + at, atom) for at, atom in line.atoms]
        rows[0].atoms.insert(0, (0.0, self._rules(edges, rule, len(left.lines))))
        for row in rows:
            for _, atom in row.atoms:
                atom.start = start
        return rows, max(left.hanging(total), right.spacer.hanging(total)), used

    def _given(self, problem: Problem, start: int) -> tuple[Spacer, list[float], int]:
        """Chap ustun qatorlari, tik chiziqlar o'rni va «topish kerak» dan oldingi qator raqami."""
        cell, size = self.builder.cell, self.builder.size
        limit = (0.32 if problem.converted else 0.44) * self.width
        si_title = "XBS:" if problem.converted else ""
        given = [
            (self._rows(text, start, limit), self._rows(si, start, limit))
            for text, si in [(problem.title, si_title), *problem.given]
        ]
        find = [(rows, []) for text in problem.find for rows in [self._rows(text, start, limit)]]

        def edge(width: float) -> float:
            return math.ceil(width / cell + 0.3) * cell if cell > 0 else width + 0.35 * size

        edges = [edge(max(_extent(line) for rows, _ in given + find for line in rows))]
        shift = edges[0] + (cell or 0.35 * size)
        if problem.converted:
            edges.append(edge(shift + max(_extent(line) for _, rows in given for line in rows)))
        spacer, rule = Spacer(self.builder.step, self.builder.row), 0
        for number, (first, second) in enumerate(given + find):
            for i in range(max(len(first), len(second))):
                atoms = list(first[i].atoms) if i < len(first) else []
                atoms += [(shift + x, atom) for x, atom in second[i].atoms] if i < len(second) else []
                spacer.add(Line(atoms))
            if number == len(given) - 1 and find:
                rule = len(spacer.lines)
        return spacer, edges, rule

    def _beside(self, left: Spacer, right: Flow, lines: list[tuple[int, str]], n: int) -> int:
        """Yechimning navbatdagi qismi o'ng ustunga yoziladi; pastda, butun enida yozgan ma'qul bo'lsa — 0."""
        builder = self.builder
        height, filled = len(left.lines), len(right.spacer.lines)
        if filled >= height:
            return 0
        saved = right.spacer.copy()
        builder.squeezed = False
        taken = right.step(lines, n)
        tight = builder.squeezed
        below = Flow(builder, self.width, self.per_page)
        builder.squeezed = False
        below.step(lines, n)
        if (tight and not builder.squeezed) or height + len(below.spacer.lines) < len(right.spacer.lines):
            right.spacer = saved
            return 0
        return taken

    def _rules(self, edges: list[float], rule: int, height: int) -> Atom:
        """Ustunlar orasidagi tik chiziqlar va «topish kerak» ustidagi yotiq chiziq."""
        builder, gap = self.builder, self.builder.step
        drop = builder.cell or builder.typesetter.ruled_offset or 0.36 * gap
        pen = builder.typesetter.rule * 0.9
        ends = [rule or height] * (len(edges) - 1) + [height]
        box = Box()
        for x, end in zip(edges, ends, strict=True):
            box.prims.append(Rule(x, drop - builder.row, x, (end - 1) * gap + drop, pen, drawing=True))
        if rule:
            y = (rule - 1) * gap + drop
            box.prims.append(Rule(0.0, y, edges[-1], y, pen, drawing=True))
        return builder.box_atom(box)


def _extent(line: Line) -> float:
    return max((x + atom.width for x, atom in line.atoms if atom.kind != Kind.SPACE), default=0.0)


def layout_text(text: str, style: NotebookStyle, primary: Font, secondary: Font | None) -> Layout:
    geo = geometry(style)
    builder = Builder(style, primary, secondary)
    source = normalize(text)
    if style.math and style.natural:
        builder.indexed = index_letters(source)
    lines: list[tuple[int, str]] = []
    offset = 0
    for paragraph in source.split("\n"):
        lines.append((offset, paragraph))
        offset += len(paragraph) + 1

    flow = Flow(builder, geo.text_width, geo.lines_per_page, columns=True)
    n = 0
    while n < len(lines):
        n += flow.step(lines, n)

    all_lines, per_page = flow.spacer.lines, geo.lines_per_page
    pages = [all_lines[i : i + per_page] for i in range(0, len(all_lines), per_page)] or [[]]
    return Layout(source, geo, all_lines, pages, list(builder.warnings))
