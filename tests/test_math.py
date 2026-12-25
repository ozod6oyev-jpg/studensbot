"""Matematika dvigateli: parser, formulani topish, joylash qoidalari va chizish."""

from __future__ import annotations

import pytest

from daftar.engine import NotebookStyle, Paper, render_notebook
from daftar.engine.fonts import resolve_font
from daftar.engine.layout import Builder, Kind
from daftar.engine.math import Curve, Glyph, Rule, math_spans, parse
from daftar.engine.math.nodes import Array, BigOp, Fenced, Frac, Scripts, Sqrt, Sym, Text
from daftar.engine.render import layout_for


def builder(style: NotebookStyle | None = None) -> Builder:
    style = style or NotebookStyle()
    primary, secondary, _ = resolve_font(style.font)
    return Builder(style, primary, secondary)


def typeset(src: str, style: NotebookStyle | None = None):
    b = builder(style)
    return b.typesetter, b.typesetter.formula(parse(src))


# ---------------------------------------------------------------- parser


def test_parse_fraction_and_sqrt_index():
    (frac,) = parse(r"\frac{a+b}{2}").items
    assert isinstance(frac, Frac)
    assert [type(n).__name__ for n in frac.num.items] == ["Sym", "Sym", "Sym"]
    (root,) = parse(r"\sqrt[3]{27}").items
    assert isinstance(root, Sqrt) and root.index is not None


def test_parse_scripts_and_unicode_superscript():
    (node,) = parse("x^2_1").items
    assert isinstance(node, Scripts) and node.sup and node.sub
    (node,) = parse("x²").items
    assert isinstance(node, Scripts) and node.sup.items[0].ch == "2"  # type: ignore[union-attr]


def test_parse_limits_functions_and_bare_names():
    nodes = parse(r"\lim_{x \to 0} \sin x").items
    assert isinstance(nodes[0], Scripts) and isinstance(nodes[0].base, BigOp)
    assert isinstance(nodes[1], Text) and nodes[1].text == "sin"
    assert isinstance(parse("sin x").items[0], Text)


def test_parse_environments():
    (matrix,) = parse(r"\begin{pmatrix} 1 & 2 \\ 3 & 4 \end{pmatrix}").items
    assert isinstance(matrix, Array) and len(matrix.rows) == 2 and matrix.left == "("
    (cases,) = parse(r"\begin{cases} x+y=5 \\ x-y=1 \end{cases}").items
    assert isinstance(cases, Array) and cases.kind == "cases" and cases.align == ["l"]
    (table,) = parse(r"\begin{tabular}{|c|c|} \hline a & b \\ \hline \end{tabular}").items
    assert isinstance(table, Array) and table.kind == "table" and table.vlines == {0, 1, 2}


def test_parse_left_right_and_units():
    (fenced,) = parse(r"\left( \frac{a}{b} \right)").items
    assert isinstance(fenced, Fenced) and fenced.right == ")"
    row = parse(r"\SI{9,8}{m/s^2}")
    assert any(isinstance(n, Frac) for n in row.items[0].items)  # type: ignore[attr-defined]


def test_parse_minus_becomes_math_minus_and_unknown_warns():
    warnings: dict[str, None] = {}
    nodes = parse(r"a - \foo", warnings).items
    assert isinstance(nodes[1], Sym) and nodes[1].ch == "−"
    assert any("foo" in w for w in warnings)


@pytest.mark.parametrize(
    "src",
    [r"\frac{", r"\sqrt[", r"\left(", r"\begin{pmatrix}", "^", "_{", r"\SI{", "$", "}}}", r"\right)", "x^^2"],
)
def test_parse_never_fails_on_broken_input(src: str):
    parse(src)
    render_notebook(f"a {src} b", NotebookStyle())


# ---------------------------------------------------------------- formulani topish


def test_spans_merge_neighbouring_math_tokens():
    text = "Tenglama: x^2 - 5x + 6 = 0, javob"
    ((start, end, src),) = math_spans(text)
    assert src == "x^2 - 5x + 6 = 0,"
    assert text[start:end] == src


def test_spans_keep_words_and_blanks_as_text():
    assert math_spans("Gapni to'ldiring: ____ va ____") == []
    spans = math_spans(r"\frac{1}{2} va \frac{1}{3}")
    assert [src for _, _, src in spans] == [r"\frac{1}{2}", r"\frac{1}{3}"]


def test_spans_dollar_and_grouped_spaces():
    assert [src for *_, src in math_spans("ifoda $a + b$ shu")] == ["a + b"]
    src = r"\begin{pmatrix} 1 & 2 \\ 3 & 4 \end{pmatrix}"
    assert [s for *_, s in math_spans(f"A = {src}")] == [f"A = {src}"]


def test_unclosed_dollar_does_not_hang():
    math_spans("narx 5$ va x^2")


# ---------------------------------------------------------------- joylash


def glyph_y(box, text: str) -> float:
    return next(p.y for p in box.prims if isinstance(p, Glyph) and p.text == text)


def test_fraction_sits_on_math_axis():
    ts, box = typeset(r"\frac{1}{2}")
    (bar,) = [p for p in box.prims if isinstance(p, Rule)]
    assert bar.y1 == pytest.approx(-ts.axis(ts.S))
    assert glyph_y(box, "1") < bar.y1 < glyph_y(box, "2")


def test_superscript_is_raised_and_smaller():
    ts, box = typeset("x^2")
    two = next(p for p in box.prims if isinstance(p, Glyph) and p.text == "2")
    assert two.y < -0.2 * ts.S
    assert two.size < ts.S


def test_operator_spacing_is_wider_than_ordinary():
    _, plus = typeset("a+b")
    _, plain = typeset("ab")
    assert plus.width > plain.width + 0.3 * typeset("a")[0].S


def test_decimal_comma_has_no_space():
    ts, decimal = typeset("9,8")
    _, listing = typeset("9, 8")
    _, digits = typeset("98")
    assert listing.width > decimal.width + 0.1 * ts.S  # «1, 2, 3» — ro'yxat, verguldan keyin bo'shliq
    assert decimal.width < digits.width + 0.35 * ts.S  # «9,8» — o'nli kasr, bo'shliqsiz


def test_right_delimiter_mirrors_left():
    _, box = typeset(r"\left( \frac{a}{b} \right)")
    curves = [p for p in box.prims if isinstance(p, Curve)]
    assert len(curves) == 2
    left, right = curves
    # Chap qavsning o'rtasi chapga, o'ng qavsniki o'ngga bukilgan.
    assert left.points[1][0] < left.points[0][0]
    assert right.points[1][0] > right.points[0][0]


def test_delimiter_grows_with_content():
    _, small = typeset(r"\left( x \right)")
    _, tall = typeset(r"\left( \frac{\frac{a}{b}}{c} \right)")
    assert tall.height + tall.depth > (small.height + small.depth) * 1.5


def test_grid_fraction_bar_lies_on_grid_line():
    style = NotebookStyle(paper=Paper.GRID)
    ts, box = typeset(r"\frac{3}{4} + 1", style)
    (bar,) = [p for p in box.prims if isinstance(p, Rule)]
    assert bar.y1 == pytest.approx(0)  # so'zlar yozilgan chiziqning o'zi
    assert box.width / ts.cell == pytest.approx(round(box.width / ts.cell))


def test_lined_table_rows_sit_between_paper_rules():
    style = NotebookStyle()
    ts, box = typeset(r"\begin{tabular}{|c|c|} \hline a & b \\ \hline c & d \\ \hline \end{tabular}", style)
    ys = sorted({round(p.y1, 3) for p in box.prims if isinstance(p, Rule) and p.y1 == p.y2})
    assert [y2 - y1 for y1, y2 in zip(ys, ys[1:], strict=False)] == pytest.approx(
        [style.row_gap] * 2, abs=0.01
    )
    assert ys[1] == pytest.approx(ts.ruled_offset)


@pytest.mark.parametrize("font", ["husnixat", "caveat"])
@pytest.mark.parametrize("size", [26, 34, 42, 52])
def test_lined_table_text_is_not_struck_by_paper_rules(font, size):
    """Oddiy jadval qatori bitta chiziq orasida: qog'oz chizig'i yozuv ustidan o'tmaydi."""
    style = NotebookStyle(font=font, font_size=size)
    src = (
        r"\begin{tabular}{|c|c|} \hline \text{t, s} & 0 \\ \hline \text{v, m/s} & 11 \\ \hline \end{tabular}"
    )
    _, box = typeset(src, style)
    ys = sorted({round(p.y1, 3) for p in box.prims if isinstance(p, Rule) and p.y1 == p.y2})
    assert ys[-1] - ys[0] == pytest.approx(style.row_gap * 2, abs=0.01)


def test_tall_table_row_stands_on_a_paper_rule():
    style = NotebookStyle(font_size=42)
    src = r"\begin{tabular}{|c|c|} \hline \frac{a}{b} & x \\ \hline \end{tabular}"
    _, box = typeset(src, style)
    ys = sorted({round(p.y1, 3) for p in box.prims if isinstance(p, Rule) and p.drawing and p.y1 == p.y2})
    assert ys[-1] - ys[0] > style.row_gap * 1.5
    x = max((p for p in box.prims if isinstance(p, Glyph)), key=lambda p: p.x)
    assert x.y / style.row_gap == pytest.approx(round(x.y / style.row_gap), abs=0.01)


# ---------------------------------------------------------------- chizish


def test_math_text_renders_without_warnings():
    text = r"""x^2 - 5x + 6 = 0
\frac{3}{4} + \frac{1}{2} = \frac{5}{4}, \sqrt[3]{27} = 3
\lim_{x \to 0} \frac{\sin x}{x} = 1, \int_0^1 x^2\,dx, \sum_{i=1}^{n} i
\begin{pmatrix} 1 & 2 \\ 3 & 4 \end{pmatrix}, \begin{cases} x + y = 5 \\ x - y = 1 \end{cases}
\SI{9,8}{m/s^2}, \vec{F} = m\vec{a}, \alpha + \beta = 90°"""
    for paper in Paper:
        result = render_notebook(text, NotebookStyle(paper=paper))
        assert result.warnings == [], (paper, result.warnings)


def test_tall_formulas_get_room():
    layout, _ = layout_for(r"\lim_{x \to 0} \frac{1}{x}" + "\n" + r"\int_0^1 x\,dx", NotebookStyle())
    assert [line.empty for line in layout.lines].count(True) >= 1


def test_math_off_keeps_latex_literal():
    layout, _ = layout_for(r"\frac{1}{2}", NotebookStyle(math=False))
    assert all(atom.kind != Kind.MATH for _, atom in layout.lines[0].atoms)
