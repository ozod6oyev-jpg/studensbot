"""Har kishi va har daftarning o'z qo'li: shrift o'sha, yozilishi ozgina o'zgacha."""

from __future__ import annotations

import pytest

from daftar.engine import NotebookStyle, Paper, PersonalStyle, render_notebook
from daftar.engine.fonts import LIBRARY, hand_font, load_font
from daftar.engine.hand import hand_for, read_outlines
from daftar.engine.render import layout_for, render_pdf_parts
from daftar.notebook import style_for, write
from daftar.notebook.pages import side_image
from daftar.store import Prefs, Store

LETTERS = "abdefghijklmnopqrstuvxyzABDEGHKMNOQRSTUVXYZ0123456789"


def bounds(font, ch):
    return font.path(font.shape(ch)[0].gid).computeTightBounds()


def test_the_same_person_and_notebook_always_write_the_same():
    assert hand_for(1, "a") == hand_for(1, "a")
    hands = {hand_for(person, book) for person in range(20) for book in "ab"}
    assert len(hands) == 40


def test_notebooks_differ_less_than_people():
    people = [hand_for(person, "a").slant for person in range(60)]
    books = [hand_for(1, book).slant for book in range(60)]
    assert max(books) - min(books) < 0.6 * (max(people) - min(people))


@pytest.mark.parametrize("person", range(6))
def test_letters_change_only_a_little(person: int):
    own, base = hand_font("husnixat", hand_for(person, "x")), load_font("husnixat")
    changed = 0
    for ch in LETTERS:
        a, b = bounds(own, ch), bounds(base, ch)
        moved = [abs(getattr(a, side)() - getattr(b, side)()) for side in ("left", "right", "top", "bottom")]
        assert max(moved) < 0.2, ch
        changed += max(moved) > 0.004
        assert own.advance(ch) == base.advance(ch)
    assert changed > 0.8 * len(LETTERS)


@pytest.mark.parametrize("person", range(6))
def test_joined_letters_stay_joined(person: int):
    """Harfning keyingisiga ulanadigan uchi joyidan qimirlamaydi — faqat bo'yi hamma harfda birdek o'zgaradi."""
    hand = PersonalStyle(forms=hand_for(person, "x").forms)
    own, base = (read_outlines(font.data) for font in (hand_font("husnixat", hand), load_font("husnixat")))
    assert own is not None and base is not None
    gids = {load_font("husnixat").shape(ch)[0].gid for ch in "aeinmustlhkdxz"}
    seen = 0
    for i, gid in enumerate(base.simple.tolist()):
        if gid not in gids:
            continue
        a, b = base.first[i], base.first[i + 1]
        x, width = base.x[a:b] / base.upem, base.advance[gid] / base.upem
        ends = (x < 0.06 * width) | (x > 0.94 * width)
        shift = abs(own.x[a:b] - base.x[a:b])[ends] / base.upem
        assert (shift < 0.006).all()
        seen += int(ends.any())
    assert seen > 8


def test_a_heavier_hand_draws_thicker_lines():
    def height(weight: float) -> float:
        return bounds(hand_font("husnixat", PersonalStyle(weight=weight, forms=(1, 2))), "-").height()

    assert height(0.85) < height(1.0) < height(1.15) < 1.3 * height(1.0)


def test_every_font_takes_a_hand():
    for font_id in LIBRARY:
        font = hand_font(font_id, hand_for(3, "y"))
        assert font.advance("salom") == load_font(font_id).advance("salom")
        assert not font.path(font.shape("n")[0].gid).isEmpty()


def test_signs_keep_their_shape():
    own, base = hand_font("caveat", PersonalStyle(forms=(5, 6))), load_font("caveat")
    for ch in "-=+":
        assert bounds(own, ch).height() == pytest.approx(bounds(base, ch).height(), abs=0.02)


def test_pdf_stays_small_with_a_hand():
    text = "\n".join(["Tekis tezlanuvchan harakat"] * 18)
    style = NotebookStyle(font="husnixat")
    plain, own = (
        len(render_pdf_parts([(text, style.with_(personal=hand))]))
        for hand in (None, PersonalStyle(weight=1.15, forms=(1, 2)))
    )
    assert own < 2 * plain


def test_pages_of_two_people_and_two_notebooks_differ(tmp_path):
    store = Store(tmp_path / "d.sqlite3")
    prefs = Prefs(font="husnixat")
    images = []
    for chat, title in ((1, "Fizika"), (1, "Tarix"), (2, "Fizika")):
        notebook = store.create_notebook(chat, 12, Paper.GRID, title)
        assert write(store, notebook, prefs, "Bir xil matn").ok
        notebook = store.notebook(notebook.id)
        first, again = (side_image(notebook, 0, prefs).png() for _ in range(2))
        assert first == again
        images.append(first)
    assert len(set(images)) == 3


def test_written_pages_always_fit_their_side(tmp_path):
    store = Store(tmp_path / "d.sqlite3")
    prefs = Prefs(font="husnixat")
    text = "Tekis tezlanuvchan harakatda tezlik vaqt o'tishi bilan bir xil ortadi. " * 25
    for chat in range(8):
        notebook = store.create_notebook(chat, 12, Paper.LINED, "Fizika")
        assert write(store, notebook, prefs, text).ok
        sides = store.notebook(notebook.id).sides
        assert len(sides) > 1
        for side in sides:
            layout, _ = layout_for(side.text, style_for(notebook, side.idx, side.style, prefs))
            assert len(layout.pages) == 1
        assert " ".join(side.text for side in sides).split() == text.split()


def test_shuffle_changes_the_hand():
    from daftar.store import Notebook

    notebook = Notebook("n1", 5, "Fizika", 12, Paper.GRID, 0.0)
    a, b = (style_for(notebook, 0, None, Prefs(seed=seed)) for seed in (7, 8))
    assert a.personal != b.personal and a.seed != b.seed
    assert render_notebook("x", a).pages[0].png() != render_notebook("x", b).pages[0].png()
