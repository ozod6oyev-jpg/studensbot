"""Fizika daftari: birliklar, masala ustunlari, laboratoriya jadvallari va chizmalar."""

from __future__ import annotations

import math
import random

import pytest

from daftar.engine import NotebookStyle, Paper, render_notebook
from daftar.engine.circuit import _measure, _read
from daftar.engine.layout import Kind, Layout, layout_text
from daftar.engine.math import Glyph, Rule
from daftar.engine.math.units import pretty
from daftar.engine.physics import PHYSICS
from daftar.engine.problem import read_problem, solution_length
from daftar.engine.render import layout_for
from daftar.engine.shapes import draw_shape, parse_shape
from daftar.engine.sketch import Sketch
from daftar.notebook import write
from daftar.store import Prefs, Store
from tests.test_drawing import builder
from tests.test_writing import shown

GRID = NotebookStyle(font="husnixat", paper=Paper.GRID)

UNITS = [
    ("g = 9,8 m/s2", "⟦g=9,8 ‹m/s›^[2]⟧"),
    ("tezlanish 9,8 m/s2 ga teng", "tezlanish ⟦9,8 ‹m/s›^[2]⟧ ga teng"),
    ("ρ=8,8*10^3 kg/m3", "⟦ρ=8,8·10^[3] ‹kg/m›^[3]⟧"),
    ("c = 4200 J/(kg*K)", "⟦c=4200 ‹J/(kg·K)›⟧"),
    ("k = 9*10^9 N*m2/C2", "⟦k=9·10^[9] «‹N·m›^[2]‹/C›^[2]»⟧"),
    ("σ = 5,67*10^-8 W/(m^2*K^4)", "⟦σ=5,67·10^[−8] «‹W/(m›^[2]‹·K›^[4]‹)›»⟧"),
    ("n = 3*10^25 m^-3", "⟦n=3·10^[25] ‹m›^[−3]⟧"),
    ("a = (0,91 +- 0,12) m/s2", "⟦a=(0,91±0,12) ‹m/s›^[2]⟧"),
    ("A = 10/2 m/s", "⟦A=[10÷2] ‹m/s›⟧"),
    ("[a] = m/s2", "⟦[a]=‹m/s›^[2]⟧"),
    ("N = kg*m/s2", "⟦N=‹kg·m/s›^[2]⟧"),
    ("Q = 5 kVt*soat", "⟦Q=5 ‹kVt·soat›⟧"),
    ("ε0 = 8,85*10^-12 F/m", "⟦ε_[0]=8,85·10^[−12] ‹F/m›⟧"),
    ("4piε0, 2π2", "⟦4πε_[0],2π2⟧"),
    ("t_o'rt = 0,608 s", "⟦t_[‹o'rt›]=0,608 ‹s›⟧"),
    ("a = 2S/t^2 = const", "⟦a=[2S÷t^[2]]=‹const›⟧"),
    ("v^2 = 2as", "⟦v^[2]=2as⟧"),
]


@pytest.mark.parametrize(("typed", "expected"), UNITS)
def test_units_and_indices(typed: str, expected: str):
    assert shown(typed) == (expected, [])


@pytest.mark.parametrize(
    "typed",
    [
        "F = 5 N, p = 2 Pa",
        "v = 72 km/soat = 20 m/s",
        "2m + 3 = 7",
        "x = 5 ga teng",
        "T/r",
        "5 ta olma, 3 kun",
        "R = 20 Om",
    ],
)
def test_simple_units_stay_like_words(typed: str):
    assert shown(typed) == (typed, [])


def test_numbered_quantities_are_indices_beside_the_plain_letter():
    assert shown("R = R1 + R2") == ("⟦R=R_[1]+R_[2]⟧", [])
    assert shown("m = m1 + m2, v1 = 2") == ("⟦m=m_[1]+m_[2],v_[1]=2⟧", [])
    assert shown("R1 = 4, R = R1 + R23") == ("⟦R_[1]=4,R=R_[1]+R_[23]⟧", [])
    assert shown("x2 - 5x + 6 = 0, x1 = 2")[1], "bu yerda x2 kvadrat ham bo'lishi mumkin — so'raladi"


def test_formula_letters_do_not_become_units():
    assert shown("F = 2m/t^2")[0] == "⟦F=[2m÷t^[2]]⟧"
    assert shown("F = m*g")[0] == "⟦F=m·g⟧"
    assert shown("F = N/m^2")[0] == "⟦F=[N÷m^[2]]⟧"


def test_unit_as_one_string():
    assert pretty("r = 1,5 m") == "r = 1,5 m"
    assert pretty("9,8 m/s^2") == "9,8 m/s²" and pretty("5 N*m2") == "5 N·m²"


# ---------------------------------------------------------------------------- masala

PROBLEM = """1-masala. Zaryadlar orasidagi ish topilsin.
Berilgan:
Q1 = 3 mkC = 3*10^-6 C
r1 = 1,5 m
r2 = 1 m
Topish kerak: A = ?
Yechish:
A = Q1/r1
A = 5 J
Javob: A = 5 J
2-masala. Keyingisi."""


def lay(text: str, style: NotebookStyle = GRID) -> Layout:
    return layout_for(text, style)[0]


def block_lines(layout: Layout, text: str) -> list:
    """Ustunlar bloki: hamma atomlari «Berilgan» so'zining o'rnini ko'rsatadi."""
    start = text.index("Berilgan")
    return [line for line in layout.lines if line.atoms and line.atoms[0][1].start == start]


def test_problem_is_read_from_plain_lines():
    problem = read_problem(PROBLEM.split("\n")[1:])
    assert problem is not None and problem.count == 6
    assert problem.given == [("Q1 = 3 mkC", "3*10^-6 C"), ("r1 = 1,5 m", ""), ("r2 = 1 m", "")]
    assert problem.find == ["Topish kerak:", "A = ?"] and problem.solve == ["Yechish:"]
    inline = read_problem(["Berilgan: m = 2 kg, v0 = 0,5 m/s", "T/k: F - ?", "Yechish: F = ma"])
    assert inline is not None and [g for g, _ in inline.given] == ["m = 2 kg", "v0 = 0,5 m/s"]
    assert inline.find == ["T/k", "F - ?"] or inline.find == ["T/k:", "F - ?"]
    assert inline.solve == ["Yechish:", "F = ma"]


@pytest.mark.parametrize(
    "text",
    [
        "Berilgan jism tinch turibdi.\nYechish:\nx",
        "Berilgan:\nm = 2 kg\nbu yerda yechish yo'q",
        "Berilgan:\nYechish:\nx = 1",
        "Berilgan:\n" + "m = 2 kg\n" * 20 + "Yechish:\nx = 1",
    ],
)
def test_other_texts_are_not_split_into_columns(text: str):
    assert read_problem(text.split("\n")) is None
    assert layout_for(text, GRID)[1] == []


@pytest.mark.parametrize("paper", list(Paper))
def test_solution_stands_beside_the_given(paper: Paper):
    layout = lay(PROBLEM, GRID.with_(paper=paper))
    rows = block_lines(layout, PROBLEM)
    assert 6 <= len(rows) <= 8, "chap ustun: sarlavha, uchta kattalik, topish kerak"
    width = layout.geometry.text_width
    assert any(x > 0.3 * width for x, _ in rows[0].atoms), "«Yechish» birinchi qatorda, o'ngda"
    for line in layout.lines:
        for x, atom in line.atoms:
            assert x + atom.width <= width + 1
    after = [line for line in layout.lines if line.atoms][-1]
    assert after.atoms[0][0] == 0 and after.atoms[0][1].start == PROBLEM.index("2-masala")


def test_long_solution_continues_across_the_whole_page():
    text = "Berilgan:\nm = 2 kg\nYechish:\n" + "\n".join(f"{i}-qadam bajarildi" for i in range(9))
    layout = lay(text)
    assert len(block_lines(layout, text)) == 2
    below = [line for line in layout.lines if line.atoms and line.atoms[0][1].start > text.index("Yechish")]
    assert len(below) == 8 and all(line.atoms[0][0] == 0 for line in below)


def test_problem_moves_to_the_next_page_as_a_whole(tmp_path):
    store = Store(tmp_path / "d.sqlite3")
    notebook = store.create_notebook(1, 12, Paper.GRID, "Fizika")
    filler = "\n".join(f"{i}-qator" for i in range(17))
    result = write(store, notebook, Prefs(font="husnixat"), f"{filler}\n{PROBLEM}")
    assert result.ok and not result.leftover and not result.warnings
    sides = [side.text for side in store.notebook(notebook.id).sides]  # type: ignore[union-attr]
    assert len(sides) == 2 and sides[1].startswith("Berilgan:") and "Berilgan" not in sides[0]
    assert "\n".join(sides) == f"{filler}\n{PROBLEM}"


SOLVED = PROBLEM.rsplit("\n", 1)[0]


@pytest.mark.parametrize("paper", list(Paper))
def test_problem_is_written_smaller_to_stay_on_the_page(paper: Paper):
    """Joy kamaygan sari masala maydalashadi, lekin butunligicha shu betda qoladi."""
    style = GRID.with_(paper=paper)
    per_page = lay("x", style).geometry.lines_per_page
    usual = len(lay(SOLVED, style).lines)
    small = 0
    for before in range(per_page):
        text = "qator\n" * before + SOLVED
        layout = lay(text, style)
        pages = {i for i, page in enumerate(layout.pages) for line in page for _, a in line.atoms
                 if a.start >= text.index("Berilgan")}  # fmt: skip
        if pages == {0} and before + usual > per_page:
            small += 1
        assert len(pages) == 1, before
        if before + usual / 2 + 1 < per_page:
            assert pages == {0}, f"{before} qatordan keyin sig'ishi kerak edi"
        for line in layout.lines:
            for x, atom in line.atoms:
                assert x + atom.width <= layout.geometry.text_width + 1
    assert small >= 2


def test_small_writing_stays_inside_the_paper():
    style = GRID
    geometry = lay("x", style).geometry
    for before in range(geometry.lines_per_page):
        layout = lay("qator\n" * before + SOLVED, style)
        for i, line in enumerate(layout.pages[0]):
            for _, atom in line.atoms:
                assert geometry.baseline(i) + atom.descent < geometry.height - 10


def test_text_after_the_answer_does_not_shrink_the_problem():
    alone = lay(SOLVED)
    longer = lay(SOLVED + "\n" + "\n".join(f"{i}-savol javobi" for i in range(16)))
    size = len(alone.lines)
    assert [len(line.atoms) for line in longer.lines[:size]] == [len(line.atoms) for line in alone.lines]
    assert solution_length(["a = 1", "", "Javob: 1", "keyingi matn"]) == 3
    assert solution_length(["a = 1", "", "boshqa matn"]) == 1


def test_columns_never_cross_the_page_edge_in_one_document():
    text = "\n".join(["qator"] * 17) + "\n" + PROBLEM
    layout = lay(text)
    start = text.index("Berilgan")
    pages = {
        i for i, page in enumerate(layout.pages) for line in page for _, a in line.atoms if a.start == start
    }
    assert pages == {1}


# ---------------------------------------------------------------------------- jadval va savollar


def test_merged_cells_have_no_lines_inside():
    b = builder(GRID)
    rows = [["T/r", "Vaqt, s", "<<", "a, m/s2"], ["^^", "t1", "t2", "^^"], ["1", "0,60", "0,61", "1,08"]]
    drawn: list = []
    original = b.box_atom
    b.box_atom = lambda box: (drawn.append(box), original(box))[1]  # type: ignore[method-assign]
    assert b.table([list(row) for row in rows]) is not None
    rules = [p for p in drawn[0].prims if isinstance(p, Rule) and p.drawing]
    flat = [r for r in rules if r.y1 == r.y2]
    full = max(r.x2 - r.x1 for r in flat)
    inner = [r for r in flat if r.x2 - r.x1 < full - 1]
    assert len(flat) == 4 and len(inner) == 1, "birinchi va oxirgi ustun orasidan chiziq o'tmaydi"
    upright = sorted((r for r in rules if r.x1 == r.x2), key=lambda r: r.x1)
    assert len(upright) == 5 and upright[2].y1 > upright[1].y1, "«Vaqt» katagi ichida tik chiziq yo'q"
    words = [p.text for p in drawn[0].prims if isinstance(p, Glyph)]
    assert "<<" not in words and "^^" not in words


def test_wide_lab_table_fits_and_wraps_its_headings():
    names = [
        "T/r",
        "Bosib o'tilgan yo'l S, m",
        *(f"t{i}, s" for i in range(1, 7)),
        "a, m/s2",
        "Δa, m/s2",
        "ε, %",
    ]
    text = "\n".join(f"| {' | '.join(row)} |" for row in [names, ["1", *["0,608"] * 10]])
    layout, warnings = layout_for(text, GRID)
    ((x, atom),) = next(line.atoms for line in layout.lines if line.atoms)
    assert warnings == [] and x + atom.width <= layout.geometry.text_width + 1


def test_answer_options_stand_in_columns():
    text = "A) 2 N B) 5 N C) 10 N D) 20 N"
    (line,) = lay(text).lines
    width = lay(text).geometry.text_width
    marks = [x for x, atom in line.atoms if atom.kind == Kind.WORD and atom.start == 0]
    assert max(marks) > 0.65 * width
    long = (
        "A) tezlik vaqt birligida ortadi B) tezlanish nolga teng C) kuch ta'sir qilmaydi D) jism tinch turadi"
    )
    assert 1 <= len(lay(long).lines) <= 4
    assert len(lay("a) x = 1 b) x = 2").lines) == 1


# ---------------------------------------------------------------------------- chizmalar


def drawn(line: str) -> Sketch:
    spec = parse_shape(line)
    assert spec is not None, line
    b = builder(GRID)
    sketch = Sketch(b, b.size, 28.0)
    PHYSICS[spec.name](sketch, spec)
    return sketch


def words(sketch: Sketch) -> list[str]:
    plain = lambda ch: chr(ord(ch) - 0xE000) if 0xE000 <= ord(ch) < 0xF000 else ch  # noqa: E731
    return ["".join(map(plain, p.text)) for p in sketch.prims if isinstance(p, Glyph)]


@pytest.mark.parametrize("name", sorted(set(PHYSICS) - {"zanjir", "qiya", "zaryadlar", "zaryad"}))
@pytest.mark.parametrize("paper", list(Paper))
def test_every_drawing_has_a_default(name: str, paper: Paper):
    result = render_notebook(f"[{name}]", NotebookStyle(paper=paper, font="husnixat"))
    assert result.warnings == []
    assert [a.kind for line in result.layout.lines for _, a in line.atoms] == [Kind.MATH]


@pytest.mark.parametrize(
    "line",
    [
        "[blok sxemasi]",
        "[maydon haqida]",
        "[zanjir qonunlari]",
        "[kuchlar turlari]",
        "[qiya chiziq]",
        "[linza turlari]",
    ],
)
def test_ordinary_words_in_brackets_stay_text(line: str):
    assert parse_shape(line) is None


@pytest.mark.parametrize(
    "line",
    ["[zanjir (R1 | R2]", "[zanjir R1 | R2]", "[linza F=2 d=2]", "[qiya tekislik 120]", "[zaryadlar Q1 Q2]",
     "[jarayon 1(1;4)]", "[jarayon 1(1;4) 2(3;4) 1-5]"],
)  # fmt: skip
def test_impossible_physics_is_reported(line: str):
    assert render_notebook(line, GRID).warnings


def test_forces_are_named_with_indices():
    assert words(drawn("[kuchlar N mg F Fishq]")) == ["N", "mg", "F", "ishq", "F"]
    assert "ishq" in words(drawn("[qiya tekislik 30 F_ishq]")) and "30°" in words(
        drawn("[qiya tekislik 30 N]")
    )


def test_circuit_keeps_series_and_parallel():
    b = builder(GRID)
    sketch = Sketch(b, b.size, 28.0)
    series, parallel = (_measure(sketch, _read(raw)) for raw in ("R1 R2", "(R1 | R2)"))
    assert series[0] == 8 and parallel[0] == 6 and sum(parallel[1:]) > sum(series[1:])
    shown_words = words(drawn("[zanjir ε=12 V r=1 Om R1=4 Om (R2 | R3) A]"))
    assert shown_words.count("R") == 3 and "4 Om" in shown_words and "A" in shown_words
    assert "12 V, r=1 Om" in shown_words


def test_lens_image_obeys_the_formula():
    """1/F = 1/d + 1/f: F=2, d=3 da f=6, tasvir teskari va ikki marta katta."""
    s = drawn("[linza F=2 d=3]")
    axis = [p for p in s.prims if isinstance(p, Rule) and abs(p.x1 - p.x2) < 1e-6 and p.width > s.pen * 1.25]
    thing, image = sorted((p for p in axis if abs(p.y1) < 1e-6), key=lambda p: p.x1)[:: len(axis) - 1 or 1][
        :2
    ]
    assert image.x1 / -thing.x1 == pytest.approx(2) and image.y2 / -thing.y2 == pytest.approx(2)


def test_refraction_obeys_snell():
    beta = math.degrees(math.asin(math.sin(math.radians(45)) / 1.5))
    assert f"{beta:.0f}°" in words(drawn("[sinish 45 n=1,5]"))
    assert words(drawn("[sinish 60 n1=1,5 n2=1]")).count("60°") == 2, "to'la ichki qaytish"


def test_graph_axes_carry_units():
    b = builder(GRID)
    for line in ("[grafik S=2t^2 t=0..3 o'qlar=t,s;S,m]", "[grafik (1;2) (2;4) o'qlar=t, s; S, m]"):
        spec = parse_shape(line)
        assert spec is not None
        texts = [p.text for p in draw_shape(spec, b, b.size, 28.0).prims if isinstance(p, Glyph)]
        assert "t, s" in texts and any(text.endswith(", m") for text in texts)


def test_random_physics_text_never_crashes():
    rng = random.Random(5)
    parts = ["[zanjir", "R1", "(R2", "|", "R3)", "ε,r", "C=2 mkF", "]", "[kuchlar", "N", "mg", "[linza", "F=2", "d=3", "30",
             "+Q", "-Q", "[zaryadlar", "Berilgan:", "Topish kerak:", "Yechish:", "\n", "\n", "m = 2 kg = 2000 g", "| a, m/s2 | << |",
             "| ^^ | 1 |", "9,8 m/s2", "kg*m", "10^-6 C", "A) 1", "B) 2", "C) 3", "Javob:", "ε0", "t_o'rt", "=", "/", ")"]  # fmt: skip
    for _ in range(250):
        text = " ".join(rng.choice(parts) for _ in range(rng.randint(2, 22))).replace(" \n ", "\n")
        layout = lay(text, GRID.with_(paper=rng.choice(list(Paper))))
        assert layout.source == text
        for line in layout.lines:
            for x, atom in line.atoms:
                assert x + atom.width <= layout.geometry.text_width + 1.5, text


def test_layout_does_not_depend_on_previous_text():
    """Ustun kengligi masaladan keyin asl holiga qaytadi."""
    b = builder(GRID)
    layout_text(PROBLEM, GRID, b.primary, b.secondary)
    long = "so'z " * 40
    alone, after = lay(long), lay(PROBLEM + "\n" + long)
    assert [len(line.atoms) for line in after.lines[-len(alone.lines) :]] == [
        len(x.atoms) for x in alone.lines
    ]
