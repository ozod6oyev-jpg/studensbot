"""Ingliz tili daftari: ulanmagan yozuv, transkripsiya, tagiga chizish va bo'sh joylar."""

from __future__ import annotations

import pytest

from daftar.engine import NotebookStyle, Paper, render_notebook
from daftar.engine.layout import STICK_ONE, Kind
from daftar.engine.render import layout_for
from daftar.notebook.gallery import ENGLISH_FONTS
from tests.test_drawing import builder

ENGLISH = NotebookStyle(font="architectsdaughter", paper=Paper.GRID, natural=False, lone_names=False)
SOUNDS = "ɪ iː e æ ɑː ɒ ɔː ʊ uː ʌ ɜː ə θ ð ʃ ʒ tʃ dʒ ŋ ˈɡɪv ˌɪn ✓ ✗ ✔ ✘"


class Recorder:
    """Qalam o'rniga: chizilgan to'g'ri chiziqlarni yozib oladi."""

    def __init__(self) -> None:
        self.lines: list[tuple[float, float]] = []
        self.glyphs = 0

    def line(self, x1, y1, x2, y2, *_args, **_kwargs) -> None:
        self.lines.append((x1, x2))

    def glyph(self, *_args, **_kwargs) -> None:
        self.glyphs += 1

    def symbol(self, *_args, **_kwargs) -> None:
        self.glyphs += 1

    def begin_word(self, *_args, **_kwargs) -> None:
        return None

    def begin_formula(self, *_args, **_kwargs) -> None:
        return None


def drawn(text: str, style: NotebookStyle = ENGLISH) -> Recorder:
    pen = Recorder()
    for line in layout_for(text, style)[0].lines:
        for x, atom in line.atoms:
            atom.draw(pen, x, 0.0)  # type: ignore[arg-type]
    return pen


@pytest.mark.parametrize("font", [*ENGLISH_FONTS, "husnixat"])
def test_every_sound_can_be_written(font: str):
    assert render_notebook(f"[{SOUNDS}]", ENGLISH.with_(font=font)).warnings == []


def test_one_is_not_the_letter_i():
    for font in ENGLISH_FONTS:
        own = builder(ENGLISH.with_(font=font))
        assert (own.resolve("1")[0] is None) == (font in STICK_ONE)  # type: ignore[index]


def test_questions_and_answers_are_plain_words():
    layout, _ = layout_for("Q: Who is he? A: I am 11, he is 7.", ENGLISH)
    assert {atom.kind for line in layout.lines for _, atom in line.atoms} == {Kind.WORD, Kind.SPACE}


def test_underlined_words_get_one_line_each():
    plain, marked = drawn("They have gone home"), drawn("They __have gone__ home")
    assert plain.lines == [] and marked.glyphs == plain.glyphs
    assert len(marked.lines) == 3, "ikki so'z va orasidagi bo'shliq"
    for (_, end), (start, _) in zip(marked.lines, marked.lines[1:], strict=False):
        assert start == pytest.approx(end, abs=0.5), "chiziq uzilmaydi"


def test_part_of_a_word_is_underlined_without_breaking_it():
    layout, _ = layout_for("com__pu__ter", ENGLISH)
    (atom,) = [atom for line in layout.lines for _, atom in line.atoms]
    ((start, end),) = drawn("com__pu__ter").lines
    assert 0.3 * atom.width < start < end < 0.8 * atom.width
    assert atom.width == pytest.approx(layout_for("computer", ENGLISH)[0].lines[0].atoms[0][1].width, abs=0.5)


def test_gap_is_a_single_line():
    pen = drawn("She ______ (go) home.")
    ((start, end),) = pen.lines
    assert end - start > 40 and pen.glyphs == len("She(go)home.")


@pytest.mark.parametrize("text", ["snake_case x_1", "a__b", "__ x __", "____", "a ____ b ____ c"])
def test_other_underscores_are_not_markup(text: str):
    assert len(drawn(text).lines) == text.count("____")


def test_positions_in_the_text_survive_underlining():
    text = "one __two three__ four com__pu__ter"
    layout, _ = layout_for(text, ENGLISH)
    starts = [atom.start for line in layout.lines for _, atom in line.atoms if atom.kind == Kind.WORD]
    assert layout.source == text
    assert starts == [0, 4, 10, 18, 23]


def test_underline_works_around_a_formula_and_in_tables():
    maths = NotebookStyle(font="husnixat", paper=Paper.GRID)
    assert render_notebook("__Javob: x = 5__ va y = 2\n| __a__ | b |\n| 1 | 2 |", maths).warnings == []
    assert len(drawn("so'z __muhim__ so'z", maths).lines) == 1


def test_answers_stand_in_columns():
    (line,) = layout_for("A) have gone B) has gone C) went D) goes", ENGLISH)[0].lines
    marks = [x for x, atom in line.atoms if atom.kind == Kind.WORD]
    assert max(marks) > 0.6 * layout_for("x", ENGLISH)[0].geometry.text_width
