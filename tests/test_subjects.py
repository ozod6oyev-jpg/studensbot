"""Daftar nomi → qog'oz turi: aniq fanlar katakda."""

from __future__ import annotations

from pathlib import Path

import pytest

from daftar.engine.style import Paper
from daftar.notebook import Position, paper_for, write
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


def test_plain_a4_stays_plain():
    assert paper_for("Fizika", Paper.PLAIN) == Paper.PLAIN


def test_written_notebook_keeps_its_paper(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    notebook = store.create_notebook(1, 12, Paper.LINED, "Tarix")
    write(store, notebook, Prefs(), "Salom", Position())
    assert not store.set_paper(notebook.id, Paper.GRID)
    assert store.notebook(notebook.id).paper == Paper.LINED  # type: ignore[union-attr]
