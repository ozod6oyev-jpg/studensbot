"""Shakl, grafik, jadval, qalam, sarlavha va uzun formulalar."""

from __future__ import annotations

import pytest

from daftar.engine import NotebookStyle, Paper, render_notebook
from daftar.engine.layout import Kind
from daftar.engine.render import layout_for
from daftar.engine.shapes import _CONTENT, SHAPES, compile_function, parse_shape

GRID = NotebookStyle(paper=Paper.GRID)


@pytest.mark.parametrize("name", sorted(set(SHAPES) - set(_CONTENT) - {"grafik"}))
@pytest.mark.parametrize("paper", list(Paper))
def test_every_shape_draws(name: str, paper: Paper):
    result = render_notebook(f"[{name} a=5 h=4 r=3]", NotebookStyle(paper=paper))
    assert result.warnings == []
    assert [a.kind for line in result.layout.lines for _, a in line.atoms] == [Kind.MATH]


def test_apostrophe_variants_name_the_same_shape():
    assert parse_shape("[toʻrtburchak a=2]").name == parse_shape("[to'rtburchak a=2]").name  # type: ignore[union-attr]


def test_ordinary_brackets_stay_text():
    assert parse_shape("[1; 5] oraliqda") is None and parse_shape("[izoh: muhim]") is None


@pytest.mark.parametrize(
    "line",
    [
        "[grafik y=x^2-2 x=-3..3]",
        "[grafik y=1/x]",
        "[grafik S=2sin(t) t=0..6 o'qlar=t,S]",
        "[grafik (0,0) (1,2)]",
    ],
)
def test_graphs_draw(line: str):
    assert render_notebook(line, GRID).warnings == []


@pytest.mark.parametrize(
    "line", ["[grafik y=__import__('os')]", "[grafik y=x.real]", "[grafik]", "[grafik y=9^9^9^9]"]
)
def test_bad_graph_warns_and_never_runs_code(line: str):
    assert render_notebook(line, GRID).warnings


def test_function_syntax():
    assert compile_function("2x^2 - 3(x+1)")(2) == pytest.approx(-1)
    with pytest.raises(SyntaxError):
        compile_function("open(x)")


def test_markdown_table_is_one_block():
    layout, warnings = layout_for("| № | Yo'l |\n|---|---|\n| 1 | 0,2 |\n| 2 | x^2 |\noddiy matn", GRID)
    assert warnings == []
    assert [len(line.atoms) for line in layout.lines if line.atoms] == [1, 3]


@pytest.mark.parametrize("paper", list(Paper))
def test_long_formula_never_leaves_the_page(paper: Paper):
    fraction = r"$a=\frac{1.081+1.019+0.992+0.939+0.770+0.690+1.2+1.3}{6}=0.915$"
    chain = "$a=" + "+".join(map(str, range(10, 60))) + "=1725$"
    layout, _ = layout_for(f"{fraction}\n{chain}", NotebookStyle(paper=paper))
    for line in layout.lines:
        for x, atom in line.atoms:
            assert x + atom.width <= layout.geometry.text_width + 1


def test_heading_is_centered():
    layout, _ = layout_for("# Mavzu", NotebookStyle())
    (x, atom) = layout.lines[0].atoms[0]
    assert x == pytest.approx((layout.geometry.text_width - atom.width) / 2)


def test_pencil_text_differs_from_pen():
    pen = render_notebook("salom", NotebookStyle())
    pencil = render_notebook(r"\qalam{salom}", NotebookStyle())
    assert pencil.warnings == [] and pen.pages[0].png() != pencil.pages[0].png()
