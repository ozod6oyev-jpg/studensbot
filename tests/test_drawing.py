"""Qo'lda chizilgan ko'rinish: nomlar bosmada, sonlar yaxlit, chiziqlar qog'oz chizig'i ustida, o'rta varaq."""

from __future__ import annotations

import numpy as np
import pytest
import skia

from daftar.engine import NotebookStyle, Paper
from daftar.engine.fonts import is_print_form, resolve_font
from daftar.engine.ink import Pen
from daftar.engine.layout import Builder, Kind
from daftar.engine.math import Glyph, Rule, parse
from daftar.engine.paper import geometry, ruling
from daftar.engine.render import layout_for
from daftar.engine.rng import Rng
from daftar.engine.shapes import draw_shape, parse_shape
from daftar.notebook import write
from daftar.notebook.pages import side_photo
from daftar.notebook.writer import Position
from daftar.photo import scene
from daftar.photo.scene import Spread
from daftar.store import Prefs, Store

LINED = NotebookStyle(font="husnixat")
GRID = NotebookStyle(font="husnixat", paper=Paper.GRID)


def builder(style: NotebookStyle) -> Builder:
    primary, secondary, _ = resolve_font(style.font)
    return Builder(style, primary, secondary)


def printed_letters(text: str, style: NotebookStyle = LINED) -> str:
    return "".join(chr(ord(ch) - 0xE000) for ch in builder(style).printed(text) if is_print_form(ch))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("AB", "AB"),
        ("ABC,", "ABC"),
        ("ABning", "AB"),
        ("(BC)", "BC"),
        ("A", "A"),
        ("U", ""),  # olmosh
        ("A.", ""),  # ism bosh harfi
        ("Alisher", ""),
        ("O'Z", ""),
        ("SHahar", ""),
        ("MAVZU", ""),
    ],
)
def test_names_are_printed_and_words_stay_cursive(text: str, expected: str):
    assert printed_letters(text) == expected


def test_print_letters_only_replace_cursive_fonts():
    assert printed_letters("AB", NotebookStyle(font="patrickhand")) == ""


@pytest.mark.parametrize("style", [LINED, GRID])
def test_formula_and_shape_names_are_printed(style: NotebookStyle):
    b = builder(style)
    formula = b.typesetter.formula(parse("AB^2"))
    shape = draw_shape(parse_shape("[uchburchak ABC AB=6 BC=10 AC=8]"), b, b.size, 24.0)
    for box, count in ((formula, 2), (shape, 3)):
        letters = [p.text for p in box.prims if isinstance(p, Glyph) and is_print_form(p.text[0])]
        assert len(letters) == count


@pytest.mark.parametrize("src", ["100", "36,5", "1441"])
def test_digits_of_a_number_sit_close_on_grid_paper(src: str):
    b = builder(GRID)
    xs = [p.x for p in b.typesetter.formula(parse(src)).prims if isinstance(p, Glyph)]
    assert max(np.diff(xs)) < b.cell * 0.85


def test_number_inside_a_sentence_is_written_like_a_word():
    layout, _ = layout_for("Kesma uzunligi 10 sm", GRID)
    assert {atom.kind for _, atom in layout.lines[0].atoms} == {Kind.WORD, Kind.SPACE}
    layout, _ = layout_for("Javob: 12 + 5 = 17", GRID)
    assert any(atom.kind in (Kind.CELL, Kind.MATH) for _, atom in layout.lines[0].atoms)


# ---------------------------------------------------------------- chiziqlar


@pytest.mark.parametrize(
    "line", ["[uchburchak ABC AB=6 BC=10 AC=8]", "[to'g'rito'rtburchak ABCD a=8 b=5]", "[kub a=5]"]
)
@pytest.mark.parametrize("style", [LINED, GRID])
def test_shape_sides_lie_on_paper_lines(line: str, style: NotebookStyle):
    b = builder(style)
    pitch = b.typesetter.ruled_pitch or b.cell
    box = draw_shape(parse_shape(line), b, b.size, b.cell or style.row_gap / 2, b.typesetter.ruled_pitch)
    long = [p for p in box.prims if isinstance(p, Rule) and p.y1 == p.y2 and abs(p.x2 - p.x1) > 2 * pitch]
    assert long
    for rule in long:
        assert rule.y1 / pitch == pytest.approx(round(rule.y1 / pitch), abs=1e-6)


def ink_centers(points: list[tuple[float, float]]) -> np.ndarray:
    """Chizilgan gorizontal chiziqning har ustundagi o'rta balandligi (varaq pikselida)."""
    surface = skia.Surface(1600, 400)
    canvas = surface.getCanvas()
    canvas.clear(skia.ColorWHITE)
    canvas.scale(4, 4)
    Pen(canvas, LINED, Rng(5), 0).sketch(points, 2.2)
    dark = 255 - surface.makeImageSnapshot().toarray()[:, 120:1480, 0].astype(float)
    return (dark * np.arange(400)[:, None]).sum(axis=0) / dark.sum(axis=0) / 4


def test_drawn_line_follows_the_ruling_but_is_not_ruler_straight():
    centers = ink_centers([(20, 50), (380, 50)])
    assert np.abs(centers - 50).max() < 3  # qog'oz chizig'i yonidan ketmaydi
    assert np.ptp(centers) > 0.5  # chizg'ichda tortilgandek ham emas


def test_grid_continues_across_the_fold():
    geo = geometry(GRID)
    left, right = (ruling(geo, GRID, verso) for verso in (True, False))
    gap = (geo.width - left.columns[-1]) + right.columns[0]
    assert gap == pytest.approx(GRID.grid_cell)
    for verso in (True, False):
        start = geo.text_left_for(verso)
        assert min(abs(start - x) for x in ruling(geo, GRID, verso).columns) < 1e-6
        assert start + geo.text_width < geo.width


# ---------------------------------------------------------------- o'rta varaq


def test_only_the_middle_spread_is_one_sheet():
    page = skia.Surface(4, 4).makeImageSnapshot()
    assert Spread(page, page, "left", (4, 4), 6, 6).middle
    assert not Spread(page, page, "left", (4, 4), 5, 7).middle
    assert not Spread(None, page, "right", (4, 4), 0, 12).middle


@pytest.mark.parametrize(("sheets", "expected"), [(12, True), (36, False)])
def test_middle_sheet_shows_staples(tmp_path, monkeypatch, sheets: int, expected: bool):
    """12 varaqli daftarning 12-beti qoq o'rtada, 36 varaqliniki — hali emas."""
    drawn: list[bool] = []
    original = scene._draw_staples
    monkeypatch.setattr(scene, "_draw_staples", lambda *args: drawn.append(True) or original(*args))
    store = Store(tmp_path / "db.sqlite3")
    notebook = store.create_notebook(1, sheets, Paper.LINED)
    for _ in range(12):
        write(store, store.notebook(notebook.id), Prefs(), "Salom", Position(new_side=True))
    side_photo(store.notebook(notebook.id), 11, Prefs(), 300)
    assert bool(drawn) is expected
