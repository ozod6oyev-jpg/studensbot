"""Matnni varaqlarga joylash: so'zlar → atomlar → qatorlar → betlar.

Atom — qatordagi eng kichik bo'lak (so'z, bo'shliq, katakli ifoda, formula).
Har atom kengligi va balandligini biladi hamda o'zini `Pen` bilan chiza oladi.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

from daftar.engine.fonts import Font
from daftar.engine.ink import CONNECTED_CATEGORIES, Pen
from daftar.engine.paper import Geometry, geometry
from daftar.engine.style import NotebookStyle, Paper
from daftar.engine.symbols import SYMBOLS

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
}
"""Shriftda bo'lmasa, ma'nosi bir xil belgi bilan almashtiriladi."""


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
        self.warnings: dict[str, None] = {}

    # -- belgi qaysi shriftdan

    def _font_for(self, ch: str) -> Font | None:
        if self.primary.has(ch):
            return self.primary
        if self.secondary is not None and self.secondary.has(ch):
            return self.secondary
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
        em = font.advance(out) if font is not None else SYMBOLS[out].advance
        return em * self.size * self.stretch * self.tracking

    # -- atomlar

    def space(self) -> Atom:
        em = self.primary.advance(" ") if self.primary.has(" ") else 0.26
        width = max(em, 0.22) * self.size * 1.06 * self.stretch * max(1.0, self.tracking * 0.6)
        return Atom(Kind.SPACE, width, 0.0, 0.0, _draw_nothing)

    def indent(self) -> Atom:
        return Atom(Kind.INDENT, max(self.space().width * 4, self.size * 1.6), 0.0, 0.0, _draw_nothing)

    def word(self, word: str) -> Atom | None:
        if self.cell > 0 and is_cell_token(word):
            return self.cell_word(word)

        size = self.size
        factor = self.stretch * self.tracking
        pieces: list[tuple[Font | None, int | str, float, float]] = []
        cursor = 0.0
        for run in self.runs(word):
            if run.font is None:
                advance = SYMBOLS[run.text].advance * size * factor
                pieces.append((None, run.text, cursor, advance))
                cursor += advance
                continue
            start = cursor
            for glyph in run.font.shape(run.text):
                advance = glyph.advance * size * factor
                # `glyph.x` — run boshidan (kerning va siljish bilan) hisoblangan joy.
                pieces.append((run.font, glyph.gid, start + glyph.x * size * factor, advance))
                cursor += advance
        if not pieces:
            return None

        width = cursor
        connected = self.connected

        def draw(pen: Pen, x: float, baseline: float) -> None:
            frame = pen.begin_word(x, width, baseline, size, connected)
            for font, glyph, offset, advance in pieces:
                if font is None:
                    pen.symbol(str(glyph), x + offset, baseline, size, frame)
                else:
                    pen.glyph(font, int(glyph), x + offset, baseline, size, frame, connected, advance)

        return Atom(Kind.WORD, width, 0.74 * size, 0.26 * size, draw)

    def cell_word(self, word: str) -> Atom | None:
        """Katak daftar: har belgi o'z katagining o'rtasida."""
        cell = self.cell
        size = self.size
        pieces: list[tuple[str, float]] = []
        cells = 0
        for ch in word:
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
                    pen.symbol(out, x + offset, baseline, size, None)
                    continue
                for glyph in font.shape(out):
                    advance = glyph.advance * size * self.stretch
                    pen.glyph(font, glyph.gid, x + offset, baseline, size, None, False, advance)

        return Atom(Kind.CELL, width, 0.74 * size, 0.26 * size, draw)


def _draw_nothing(pen: Pen, x: float, baseline: float) -> None:
    return None


# ---------------------------------------------------------------------------- katak daftar

_CELL_CHARS = re.compile(r"^[0-9a-zA-Z+\-−=×·:÷.,()<>%≤≥≠]+$")


def is_cell_token(word: str) -> bool:
    """Raqamlar, amallar va qisqa ifodalar (`5x`, `2a`) — har belgi alohida katakka."""
    if not _CELL_CHARS.match(word):
        return False
    if re.search(r"[a-zA-Z]{2,}", word):
        return False  # ichida so'z bor: «5-misol», «Javob:»
    if re.search(r"[0-9+\-−=×·:÷<>%≤≥≠()]", word):
        return True
    return len(word.replace(".", "").replace(",", "")) <= 1


SNAPPED = frozenset({Kind.CELL, Kind.MATH})
"""Katak daftarda katak chegarasidan boshlanadigan atomlar."""


def snap_to_cells(atoms: list[Atom], cell: float) -> list[Atom]:
    """Katak daftar: raqam/formula kengligi katakka karrali; ular orasidagi bo'shliq katak olmaydi.

    «125 + 37 = 162» ketma-ket kataklarga yoziladi; verguldan keyin — bitta bo'sh katak.
    Oddiy so'zlar tabiiy kengligida qoladi (so'zlar orasida ortiqcha keng joy qolmasin).
    """
    out: list[Atom] = []
    for i, atom in enumerate(atoms):
        if atom.kind == Kind.SPACE:
            prev = atoms[i - 1].kind if i > 0 else None
            nxt = atoms[i + 1].kind if i + 1 < len(atoms) else None
            if prev in SNAPPED and nxt in SNAPPED:
                width = cell if atom.after_comma else 0.0
                out.append(Atom(Kind.SPACE, width, 0, 0, atom.draw, atom.after_comma))
                continue
            out.append(atom)
            continue
        if atom.kind in SNAPPED:
            cells = max(1, math.ceil(atom.width / cell - 0.12))
            out.append(Atom(atom.kind, cells * cell, atom.ascent, atom.descent, atom.draw))
            continue
        out.append(atom)
    return out


# ---------------------------------------------------------------------------- paragraf → qatorlar


def build_atoms(paragraph: str, builder: Builder) -> list[Atom]:
    atoms: list[Atom] = []
    word = ""
    last_word = ""

    def flush() -> None:
        nonlocal word, last_word
        if word:
            atom = builder.word(word)
            if atom is not None:
                atoms.append(atom)
            last_word = word
            word = ""

    def push_space() -> None:
        if not atoms or atoms[-1].kind == Kind.SPACE:
            return
        space = builder.space()
        space.after_comma = last_word.endswith((",", ";"))
        atoms.append(space)

    for ch in paragraph:
        if ch == "\t":
            flush()
            if not atoms:
                atoms.append(builder.indent())
                continue
            for _ in range(4):
                push_space()
            continue
        if ch == " ":
            flush()
            push_space()
            continue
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


def normalize(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("­", "").replace(" ", " ")


def layout_text(text: str, style: NotebookStyle, primary: Font, secondary: Font | None) -> Layout:
    geo = geometry(style)
    builder = Builder(style, primary, secondary)
    all_lines: list[Line] = []

    for paragraph in normalize(text).split("\n"):
        if not paragraph.strip():
            all_lines.append(Line([]))  # bo'sh qator — daftarda tashlab ketilgan joy
            continue
        atoms = build_atoms(paragraph, builder)
        if builder.cell > 0:
            atoms = snap_to_cells(atoms, builder.cell)
        lines = wrap(atoms, geo.text_width, builder.cell)
        if not lines:
            all_lines.append(Line([]))
            continue
        # Baland ifoda (matritsa, sistema, ko'p qavatli kasr) bir necha qatorni egallaydi.
        for line in lines:
            ascent = max((atom.ascent for _, atom in line.atoms), default=0.0)
            descent = max((atom.descent for _, atom in line.atoms), default=0.0)
            above = max(0, math.ceil((ascent - style.line_gap * 0.98) / style.line_gap))
            below = max(0, math.ceil((descent - style.line_gap * 0.3) / style.line_gap))
            all_lines.extend(Line([]) for _ in range(above))
            all_lines.append(line)
            all_lines.extend(Line([]) for _ in range(below))

    per_page = geo.lines_per_page
    pages = [all_lines[i : i + per_page] for i in range(0, len(all_lines), per_page)] or [[]]
    return Layout(geo, all_lines, pages, list(builder.warnings))
