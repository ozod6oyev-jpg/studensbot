"""Dvigatel yadrosi: joylash, chizish, takrorlanuvchanlik va eksport."""

from __future__ import annotations

import numpy as np
import pytest

from daftar.engine import NotebookStyle, Paper, Side, render_notebook, render_pdf
from daftar.engine.fonts import FALLBACK_FONT_ID, LIBRARY, load_font
from daftar.engine.layout import Kind, is_cell_token
from daftar.engine.paper import PAPER_RGB
from daftar.engine.render import layout_for

TEXT = "Oʻzbekiston — Markaziy Osiyodagi davlat. Gʻalla, paxta va meva yetishtiriladi."


def ink_pixels(page) -> int:
    rgb = page.rgba()[:, :, :3].astype(int)
    blue = np.array([0x1B, 0x3E, 0x8F])
    return int((np.abs(rgb - blue).sum(axis=2) < 90).sum())


def test_library_fonts_all_load():
    for font_id in LIBRARY:
        font = load_font(font_id)
        assert font.upem > 0
        assert font.has("a"), font_id


def test_render_is_deterministic():
    first = render_notebook(TEXT, NotebookStyle(seed=11))
    second = render_notebook(TEXT, NotebookStyle(seed=11))
    assert first.pages[0].png() == second.pages[0].png()


def test_seed_changes_handwriting():
    a = render_notebook(TEXT, NotebookStyle(seed=1)).pages[0].png()
    b = render_notebook(TEXT, NotebookStyle(seed=2)).pages[0].png()
    assert a != b


def test_ink_is_drawn_inside_text_area():
    result = render_notebook(TEXT, NotebookStyle())
    page = result.pages[0]
    assert ink_pixels(page) > 2000
    assert result.warnings == []


def test_shaping_keeps_word_width_close_to_font_advance():
    """HarfBuzz kerningi: so'z kengligi belgilar yig'indisidan juda farq qilmaydi."""
    layout, _ = layout_for("Mustaqil", NotebookStyle())
    ((x, atom),) = layout.lines[0].atoms
    font = load_font(FALLBACK_FONT_ID)
    naive = sum(font.advance(ch) for ch in "Mustaqil") * NotebookStyle().font_size * font.size_scale
    assert atom.kind == Kind.WORD
    assert abs(atom.width - naive) / naive < 0.08


def test_long_text_splits_into_pages_and_sides_alternate():
    text = "\n".join(f"{i}-qator: daftarga yozilgan matn" for i in range(60))
    result = render_notebook(text, NotebookStyle())
    assert len(result.pages) >= 2
    assert result.pages[0].side == Side.RECTO
    assert result.pages[1].side == Side.VERSO


def test_red_margin_is_on_the_outer_edge():
    text = "\n" * 25 + "ikkinchi bet"
    result = render_notebook(text, NotebookStyle())
    recto, verso = result.pages[0].rgba(), result.pages[1].rgba()
    geo = result.layout.geometry
    red = np.array([214, 85, 106])

    def reddest_column(img) -> int:
        row = img[geo.height // 2, :, :3].astype(int)
        return int(np.argmin(np.abs(row - red).sum(axis=1)))

    assert reddest_column(recto) > geo.width / 2
    assert reddest_column(verso) < geo.width / 2


def test_paragraph_indent_survives_line_start():
    layout, _ = layout_for("\tXat boshi", NotebookStyle())
    kinds = [atom.kind for _, atom in layout.lines[0].atoms]
    assert kinds[0] == Kind.INDENT


@pytest.mark.parametrize(
    ("token", "expected"),
    [("125", True), ("5x", True), ("+", True), ("Javob:", False), ("5-misol", False), ("a", True)],
)
def test_cell_tokens(token: str, expected: bool):
    assert is_cell_token(token) is expected


def test_grid_numbers_start_on_cell_boundaries():
    style = NotebookStyle(paper=Paper.GRID)
    layout, _ = layout_for("Misol: 125 + 37 = 162", style)
    cell = style.grid_cell
    for x, atom in layout.lines[0].atoms:
        if atom.kind == Kind.CELL:
            assert abs(x / cell - round(x / cell)) < 1e-6
            assert abs(atom.width / cell - round(atom.width / cell)) < 1e-6


def test_missing_glyph_warns():
    result = render_notebook("salom ☃", NotebookStyle())
    assert any("☃" in warning for warning in result.warnings)


def test_unknown_font_falls_back():
    result = render_notebook("salom", NotebookStyle(font="yoq-shrift"))
    assert any("topilmadi" in warning for warning in result.warnings)


def test_scale_doubles_resolution():
    one = render_notebook("salom", NotebookStyle()).pages[0]
    two = render_notebook("salom", NotebookStyle(), scale=2).pages[0]
    assert (two.width, two.height) == (one.width * 2, one.height * 2)


def test_plain_paper_has_no_rules():
    page = render_notebook("", NotebookStyle(paper=Paper.PLAIN)).pages[0]
    rgb = page.rgba()[:, :, :3]
    assert (rgb == np.array(PAPER_RGB)).all()


def test_pdf_is_vector_document():
    pdf = render_pdf(TEXT, NotebookStyle())
    assert pdf.startswith(b"%PDF")
    assert b"/Type /Page" in pdf or b"/Type/Page" in pdf


@pytest.mark.parametrize("line_gap", [40, 56, 80])
def test_lined_notebook_has_23_lines_8_mm_apart(line_gap):
    """Maktab daftari standarti (GOST 12063-89): sozlamadagi qator oralig'i chiziqlarni o'zgartirmaydi."""
    result = render_notebook("", NotebookStyle(line_gap=line_gap))
    page = result.pages[0].rgba()
    column = page[:, page.shape[1] // 2, :3].astype(int).sum(axis=1) < 690
    rules = np.flatnonzero(np.diff(column.astype(int)) == 1) + 1
    mm = page.shape[0] / 205
    assert len(rules) == 23
    assert np.diff(rules) / mm == pytest.approx([8.0] * 22, abs=0.2)
    assert rules[0] / mm == pytest.approx(16, abs=0.4)
    assert 205 - rules[-1] / mm == pytest.approx(13, abs=0.4)


@pytest.mark.parametrize("size", [26, 34, 42, 52])
@pytest.mark.parametrize("font", ["husnixat", "caveat", "monsieurladoulaise"])
def test_plain_text_uses_every_line(font, size):
    text = "\n".join(["Jismning tezligi yo'nalishi bo'yicha"] * 6)
    layout, _ = layout_for(text, NotebookStyle(font=font, font_size=size))
    assert not any(line.empty for line in layout.lines)


def test_tall_formula_still_gets_room():
    layout, _ = layout_for("matn\n$\\frac{a}{b}$\nmatn", NotebookStyle(font="husnixat"))
    assert len(layout.lines) > 3
