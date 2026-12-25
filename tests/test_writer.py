"""Daftarga yozish: betlarga taqsimlash, so'z yo'qolmasligi, formulalar bo'linmasligi."""

from __future__ import annotations

from pathlib import Path

import pytest

from daftar.engine.style import Paper
from daftar.notebook import Position, plan, side_image, write
from daftar.store import Prefs, Store

SENTENCE = "Daftarga yozilgan matnning har bir so'zi o'z o'rnida qolishi kerak."


@pytest.fixture
def store(tmp_path: Path) -> Store:
    return Store(tmp_path / "db.sqlite3")


def test_short_text_goes_to_first_side(store: Store):
    nb = store.create_notebook(1, 12, Paper.LINED)
    result = write(store, nb, Prefs(), "Salom, daftar!")
    assert result.changed == [0] and not result.leftover
    assert store.notebook(nb.id).sides[0].text == "Salom, daftar!"  # type: ignore[union-attr]


def test_overflow_keeps_every_word_in_order(store: Store):
    nb = store.create_notebook(12, 12, Paper.LINED)
    text = " ".join([SENTENCE] * 50)
    result = write(store, nb, Prefs(), text)
    assert len(result.changed) >= 2
    sides = store.notebook(nb.id).sides  # type: ignore[union-attr]
    assert " ".join(" ".join(s.text.split()) for s in sides) == " ".join(text.split())
    for side in sides:  # har bet aynan bitta varaqqa sig'adi
        assert side_image(store.notebook(nb.id), side.idx, Prefs()).total == 1  # type: ignore[arg-type]


def test_next_write_continues_under_previous(store: Store):
    nb = store.create_notebook(1, 12, Paper.LINED)
    write(store, nb, Prefs(), "birinchi")
    write(store, store.notebook(nb.id), Prefs(), "ikkinchi")  # type: ignore[arg-type]
    assert store.notebook(nb.id).sides[0].text == "birinchi\nikkinchi"  # type: ignore[union-attr]


def test_formula_is_never_split(store: Store):
    nb = store.create_notebook(1, 12, Paper.LINED)
    filler = "\n".join(f"{i}-qator" for i in range(17))
    matrix = r"\begin{pmatrix} 1 & 2 \\ 3 & 4 \\ 5 & 6 \end{pmatrix}"
    write(store, nb, Prefs(), filler)
    result = write(store, store.notebook(nb.id), Prefs(), f"Matritsa: {matrix}")  # type: ignore[arg-type]
    sides = store.notebook(nb.id).sides  # type: ignore[union-attr]
    assert result.ok
    assert sum(matrix in s.text for s in sides) == 1


def test_full_notebook_reports_leftover(store: Store):
    nb = store.create_notebook(1, 12, Paper.LINED)
    result = None
    for _ in range(20):  # har xabar ~2–3 bet: daftar to'lguncha yozamiz
        result = write(store, store.notebook(nb.id), Prefs(), " ".join([SENTENCE] * 55))  # type: ignore[arg-type]
        if result.full:
            break
    assert result is not None and result.full and result.leftover
    assert store.notebook(nb.id).used == 24  # type: ignore[union-attr]
    again = write(store, store.notebook(nb.id), Prefs(), "yana")  # type: ignore[arg-type]
    assert not again.ok and again.full


def test_positions_new_side_and_skip(store: Store):
    nb = store.create_notebook(1, 12, Paper.GRID)
    write(store, nb, Prefs(), "a")
    write(store, store.notebook(nb.id), Prefs(), "b", Position(skip=2))  # type: ignore[arg-type]
    write(store, store.notebook(nb.id), Prefs(), "c", Position(new_side=True))  # type: ignore[arg-type]
    assert [s.text for s in store.notebook(nb.id).sides] == ["a\n\n\nb", "c"]  # type: ignore[union-attr]


def test_empty_text_is_rejected(store: Store):
    nb = store.create_notebook(1, 12, Paper.LINED)
    changes, result = plan(nb, Prefs(), "  \n ")
    assert changes == [] and result.error


def test_heading_table_and_shape_move_to_next_side_whole(store: Store):
    block = "# Sarlavha\n| a | b |\n| 1 | 2 |\n[kub a=5]"
    for filler in range(8, 20):
        nb = store.create_notebook(1, 12, Paper.GRID)
        write(store, nb, Prefs(), "\n".join(["qator"] * filler))
        result = write(store, store.notebook(nb.id), Prefs(), block)  # type: ignore[arg-type]
        sides = store.notebook(nb.id).sides  # type: ignore[union-attr]
        joined = "\n".join(s.text for s in sides)
        assert result.ok and not result.leftover
        assert [line for line in joined.split("\n") if line and line != "qator"] == block.split("\n")
        for side in sides:
            assert side_image(store.notebook(nb.id), side.idx, Prefs()).total == 1  # type: ignore[arg-type]
