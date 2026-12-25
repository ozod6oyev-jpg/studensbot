"""Daftar surati: unikallik, takrorlanuvchanlik, kunduz/kech va PDF."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import skia

from daftar.engine.style import Paper
from daftar.notebook import book_pdf, side_files, side_jpeg, write
from daftar.notebook.pages import side_photo
from daftar.photo import book_look, shot_for
from daftar.store import Notebook, Prefs, Store


@pytest.fixture
def store(tmp_path: Path) -> Store:
    return Store(tmp_path / "db.sqlite3")


def book(store: Store, paper: Paper = Paper.GRID, sheets: int = 12, text: str = "Salom") -> Notebook:
    notebook = store.create_notebook(1, sheets, paper)
    write(store, notebook, Prefs(), text)
    return store.notebook(notebook.id)  # type: ignore[return-value]


def brightness(image) -> tuple[float, float]:  # type: ignore[no-untyped-def]
    rgb = image.toarray(colorType=skia.ColorType.kRGBA_8888_ColorType)[:, :, :3].astype(float)
    return float(rgb.mean()), float(rgb[:, :, 0].mean() / rgb[:, :, 2].mean())


def test_same_page_gives_same_photo(store: Store):
    notebook = book(store)
    assert side_jpeg(notebook, 0, Prefs(), 500) == side_jpeg(notebook, 0, Prefs(), 500)


def test_every_notebook_looks_different():
    looks = [book_look(f"daftar-{i}") for i in range(40)]
    assert len({(k.tones, k.surface, k.cover, k.curl) for k in looks}) == 40
    assert len({k.surface for k in looks}) >= 4 and len({k.cover for k in looks}) >= 5


def test_shots_of_one_day_share_table_but_not_angle():
    first, second = (shot_for("d", i, "matn", 20000) for i in (0, 1))
    assert (first.table, first.light) == (second.table, second.light)
    assert (first.tilt, first.roll) != (second.tilt, second.roll)


@pytest.mark.parametrize("book_id", ["a", "b", "c", "d"])
def test_evening_is_darker_and_warmer(store: Store, book_id: str):
    notebook = book(store)
    notebook.id = book_id  # ko'rinish ID ga bog'liq — tasodifiy bo'lmasin
    day = brightness(side_photo(notebook, 0, Prefs(light="day"), 500))
    evening = brightness(side_photo(notebook, 0, Prefs(light="evening"), 500))
    assert evening[0] < day[0] - 15 and evening[1] > day[1] + 0.1


@pytest.mark.parametrize("paper", list(Paper))
def test_first_and_last_sides_render(store: Store, paper: Paper):
    notebook = book(store, paper)
    side = notebook.sides[0]
    notebook.sides = [type(side)(i, "x", side.style, side.created_at) for i in range(notebook.capacity)]
    for idx in (0, 1, notebook.capacity - 1):
        image = side_photo(notebook, idx, Prefs(), 400)
        assert max(image.width(), image.height()) == 400
        assert np.asarray(image.toarray()).std() > 5


def test_photo_pdf_has_a_page_per_side_and_scan_stays_vector(store: Store):
    notebook = book(store, text="\n".join(f"{i}-qator" for i in range(85)))
    assert len(notebook.sides) >= 4  # parallel yo'l ham sinaladi
    pdf = book_pdf(notebook, Prefs())
    assert pdf.count(b"DCTDecode") == len(notebook.sides)
    assert b"DCTDecode" not in book_pdf(notebook, Prefs(view="scan"))


def test_scan_view_keeps_png_file(store: Store):
    ((data, extension),) = side_files(book(store), [0], Prefs(view="scan", send_as="file"))
    assert extension == "png" and data.startswith(b"\x89PNG")
