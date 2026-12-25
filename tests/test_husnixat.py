"""Husnixat shrifti: maktab yozuvida harflar har qanday juftlikda ulanadi."""

import numpy as np
import pytest
import skia

from daftar.engine.fonts import LIBRARY, load_font
from daftar.engine.render import render_notebook
from daftar.engine.style import NotebookStyle, Paper

LETTERS = [*"abcdefghijklmnopqrstuvxyz", "o'", "g'"]
CAPITALS = [*"ABCDEFGHIJKLMNOPQRSTUVXYZ", "O'", "G'"]


def placed(word: str) -> list[skia.Path]:
    font = load_font("husnixat")
    paths = []
    for glyph in font.shape(word):
        path = skia.Path(font.path(glyph.gid))
        path.offset(glyph.x, -glyph.y)
        path.transform(skia.Matrix.Scale(1000, 1000))
        paths.append(path)
    return paths


def touch(a: skia.Path, b: skia.Path) -> bool:
    common = skia.Op(a, b, skia.PathOp.kIntersect_PathOp)
    return common is not None and not common.isEmpty()


@pytest.mark.parametrize("first", LETTERS)
def test_every_letter_pair_is_joined(first):
    broken = []
    for second in LETTERS:
        before, after = placed(first + second)
        if not touch(before, after):
            broken.append(first + second)
    assert broken == []


def test_capitals_join_the_next_letter():
    broken = [c + low for c in CAPITALS for low in "aeiou" if not touch(*placed(c + low))]
    assert broken == []


@pytest.mark.parametrize("mark", "'ʻʼ‘’`")
def test_o_and_g_with_any_apostrophe_are_one_letter(mark):
    font = load_font("husnixat")
    for base, letter in (("o", "õ"), ("O", "Õ"), ("g", "ḡ"), ("G", "Ḡ")):
        assert [g.gid for g in font.shape(base + mark)] == [g.gid for g in font.shape(letter)]


def test_tutuq_belgisi_stays_separate():
    assert len(load_font("husnixat").shape("ma'no")) == 5


def test_font_has_all_school_characters():
    font = load_font("husnixat")
    need = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.,:;!?-–—()«»“”\"'+=/%№"
    assert [ch for ch in need if not font.has(ch)] == []
    assert LIBRARY["husnixat"].license == "husnixat.txt"


def test_word_stays_in_one_piece_on_paper():
    """Qo'l tebranishi (harf siljishi) ulanishni uzmaydi: so'z — bitta uzluksiz chiziq."""
    style = NotebookStyle(font="husnixat", font_size=52, line_gap=80, wobble=0.85, paper=Paper.PLAIN)
    page = render_notebook("harakatlanar", style).pages[0].rgba()
    ink = page[:, :, :3].astype(int).sum(axis=2) < 560
    columns = np.flatnonzero(ink.any(axis=0))
    assert columns.size > 200
    assert np.diff(columns).max() == 1


def test_english_apostrophe_is_not_an_uzbek_letter():
    font = load_font("husnixat")
    assert len(font.shape("dog's", literal=True)) == 5
    assert len(font.shape("bog'")) == 3


def test_apostrophe_after_a_capital_is_clear_of_its_hook():
    font = load_font("husnixat")
    capital, apostrophe, _ = font.shape("I'm")
    sized = skia.Font(font.typeface, 1000)
    edge = capital.x * 1000 + sized.getBounds([capital.gid])[0].right()
    assert apostrophe.x * 1000 + sized.getBounds([apostrophe.gid])[0].left() > edge
