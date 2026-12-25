"""Ombor (SQLite), eski ma'lumotlarni ko'chirish, sozlamalar va kirish ro'yxati."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from daftar.config import Access, load
from daftar.engine.style import Paper
from daftar.store import Prefs, SideChange, Store
from daftar.store.legacy import import_legacy
from daftar.store.models import MAX_EDIT_HISTORY


@pytest.fixture
def store(tmp_path: Path) -> Store:
    return Store(tmp_path / "db.sqlite3")


def test_notebooks_crud_and_default_titles(store: Store):
    a = store.create_notebook(1, 12, Paper.LINED)
    b = store.create_notebook(1, 36, Paper.GRID)
    assert (a.title, b.title) == ("1-daftar", "2-daftar")
    assert [n.id for n in store.notebooks(1)] == [a.id, b.id]
    assert store.notebooks(2) == []
    assert store.rename(a.id, "  Algebra   uy  ishi ") and store.notebook(a.id).title == "Algebra uy ishi"  # type: ignore[union-attr]
    assert not store.rename(a.id, "   ")
    store.set_active(1, b.id)
    assert store.delete(b.id) and store.active_id(1) is None


def test_invalid_sheets_rejected(store: Store):
    with pytest.raises(ValueError):
        store.create_notebook(1, 13, Paper.LINED)


def test_apply_and_undo_restore_exact_state(store: Store):
    nb = store.create_notebook(1, 12, Paper.LINED)
    store.apply(nb.id, [SideChange(0, "bir", {"ink": "blue"})], "yozuv")
    store.apply(nb.id, [SideChange(0, "bir ikki", {"ink": "red"}), SideChange(1, "uch", None)], "yozuv")
    assert [s.text for s in store.notebook(nb.id).sides] == ["bir ikki", "uch"]  # type: ignore[union-attr]
    edit = store.undo(nb.id)
    assert edit is not None and edit.added_sides == 1
    sides = store.notebook(nb.id).sides  # type: ignore[union-attr]
    assert [(s.text, s.style) for s in sides] == [("bir", {"ink": "blue"})]
    store.undo(nb.id)
    assert store.notebook(nb.id).sides == []  # type: ignore[union-attr]
    assert store.undo(nb.id) is None


def test_history_is_capped(store: Store):
    nb = store.create_notebook(1, 12, Paper.LINED)
    for i in range(MAX_EDIT_HISTORY + 5):
        store.apply(nb.id, [SideChange(0, f"v{i}", None)], "yozuv")
    undone = 0
    while store.undo(nb.id) is not None:
        undone += 1
    assert undone == MAX_EDIT_HISTORY


def test_capacity_and_contiguous_sides(store: Store):
    nb = store.create_notebook(1, 12, Paper.LINED)
    assert not store.apply(nb.id, [SideChange(i, "x", None) for i in range(25)], "yozuv")
    with pytest.raises(ValueError):
        store.apply(nb.id, [SideChange(3, "x", None)], "yozuv")


def test_prefs_are_sanitized(store: Store):
    store.save_prefs(1, Prefs(font_size=34, ink="red"))
    assert store.prefs(1).ink == "red"
    bad = Prefs.from_json(
        {"ink": "rainbow", "font": "nope", "font_size": 999, "wobble": "x", "send_as": "fax"}
    )
    assert (bad.ink, bad.font, bad.font_size, bad.wobble, bad.send_as) == (
        "blue",
        "husnixat",
        52.0,
        0.55,
        "photo",
    )


def test_legacy_import(tmp_path: Path, store: Store):
    old = tmp_path / "old"
    old.mkdir()
    (old / "settings.json").write_text(
        json.dumps(
            {"77": {"notebookId": "nbold", "font": "marckscript", "fontSize": 38, "seed": 9, "asFile": True}}
        )
    )
    (old / "notebooks.json").write_text(
        json.dumps(
            {
                "version": 1,
                "notebooks": [
                    {
                        "id": "nbold",
                        "chatId": 77,
                        "sheets": 12,
                        "paper": "grid",
                        "title": "Eski",
                        "createdAt": 1762600000000,
                        "sides": [
                            {
                                "text": "birinchi",
                                "createdAt": 1762600000000,
                                "style": {"fontSize": 30, "ink": "red"},
                            },
                            {"text": "ikkinchi", "createdAt": 1762600000000},
                        ],
                        "history": [
                            {
                                "at": 1762600000000,
                                "label": "yozuv",
                                "before": [{"index": 0, "text": ""}],
                                "addedSides": 1,
                            }
                        ],
                    }
                ],
            }
        )
    )
    stats = import_legacy(old, store)
    assert stats["notebooks"] == 1 and stats["sides"] == 2
    nb = store.notebook("nbold")
    assert nb is not None and nb.paper == Paper.GRID and nb.title == "Eski"
    assert nb.created_at == pytest.approx(1762600000)
    assert nb.sides[0].style["ink"] == "red" and nb.sides[0].style["font_size"] == 30  # type: ignore[index]
    assert store.active_id(77) == "nbold"
    prefs = store.prefs(77)
    assert (prefs.font, prefs.font_size, prefs.seed, prefs.send_as) == ("marckscript", 38.0, 9, "file")
    assert store.last_edit("nbold") is not None
    assert import_legacy(old, store)["skipped"] == 1  # takroran ko'chirilmaydi


def test_access_is_closed_by_default():
    assert not Access.parse("").allows(1)
    assert Access.parse("1, 2").allows(1) and not Access.parse("1, 2").allows(3)
    assert not Access.parse("1").allows(1, 3)  # chat ruxsatli, yuboruvchi — yo'q
    assert Access.parse("*").allows(12345)


def test_config_reads_env_file(tmp_path: Path):
    env = tmp_path / ".env"
    env.write_text("# izoh\nTELEGRAM_BOT_TOKEN=1:abc\nALLOWED_CHAT_IDS=5\nMINI_APP_URL=http://insecure\n")
    config = load(env={}, env_file=env)
    assert config.token == "1:abc" and config.access.ids == {5}
    assert config.mini_app_url is None  # faqat HTTPS
    with pytest.raises(SystemExit):
        load(env={}, env_file=tmp_path / "yoq")
