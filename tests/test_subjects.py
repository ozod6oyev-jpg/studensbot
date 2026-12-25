"""Daftar nomi → qog'oz turi: aniq fanlar katakda."""

from __future__ import annotations

from pathlib import Path

import pytest

from daftar.engine.style import Paper
from daftar.notebook import Position, paper_for, style_for, write
from daftar.notebook.pages import side_photo
from daftar.store import Prefs, Store


@pytest.mark.parametrize(
    "title",
    [
        "Matematika",
        "ALGEBRA",
        "8-sinf geometriya",
        "Fizika lab",
        "kimyo",
        "Informatika",
        "Физика",
        "Математика 5",
    ],
)
def test_exact_sciences_get_grid(title: str):
    assert paper_for(title, Paper.LINED) == Paper.GRID


@pytest.mark.parametrize(
    "title", ["Ona tili", "Adabiyot", "Tarix", "Jismoniy tarbiya", "Физкультура", "", None]
)
def test_other_subjects_keep_the_chosen_paper(title: str | None):
    assert paper_for(title, Paper.LINED) == Paper.LINED
    assert paper_for(title, Paper.GRID) == Paper.GRID


def test_listed_subjects_have_their_own_paper():
    assert paper_for("Dinshunoslik 2", Paper.GRID) == Paper.LINED
    assert paper_for("ingliz tili", Paper.LINED) == Paper.GRID
    assert paper_for("Kompyuter grafikasi", Paper.LINED) == Paper.PLAIN


def test_plain_a4_stays_plain_for_other_sciences():
    assert paper_for("Kimyo", Paper.PLAIN) == Paper.PLAIN


def test_english_pages_keep_pronoun_and_article_cursive(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    english = store.create_notebook(1, 12, Paper.GRID, "Ingliz tili")
    maths = store.create_notebook(1, 12, Paper.GRID, "Matematika")
    assert not style_for(english, 0, None, Prefs()).lone_names
    assert style_for(maths, 0, None, Prefs()).lone_names


def test_written_notebook_keeps_its_paper(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    notebook = store.create_notebook(1, 12, Paper.LINED, "Tarix")
    write(store, notebook, Prefs(), "Salom", Position())
    assert not store.set_paper(notebook.id, Paper.GRID)
    assert store.notebook(notebook.id).paper == Paper.LINED  # type: ignore[union-attr]


@pytest.mark.parametrize("light", ["day", "evening"])
def test_a4_sheet_is_white_in_the_photo(tmp_path: Path, light: str):
    store = Store(tmp_path / "db.sqlite3")
    book = store.create_notebook(1, 12, Paper.PLAIN, "Kompyuter grafikasi", notebook_id="oq-varaq")
    write(store, book, Prefs(light=light), "Salom", Position())
    book = store.notebook(book.id)
    assert book is not None
    photo = side_photo(book, 0, Prefs(light=light), 700).toarray()[:, :, :3]
    height, width = photo.shape[:2]
    middle = photo[height // 2 : height * 3 // 4, width // 3 : width * 2 // 3].reshape(-1, 3).mean(0)
    assert middle.min() > 228
    assert middle.max() - middle.min() < 6
