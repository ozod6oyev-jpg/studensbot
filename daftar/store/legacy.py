"""Eski (TypeScript) bot ma'lumotlarini ko'chirish: `settings.json` va `notebooks.json` → SQLite.

    uv run python -m daftar.store.legacy /var/lib/daftar-bot data/daftar.sqlite3

Takroran ishga tushirilsa, allaqachon ko'chirilgan daftarlar o'tkazib yuboriladi.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from daftar.engine.style import Paper
from daftar.store.models import SHEET_CHOICES, Edit, Prefs, SideChange
from daftar.store.repo import Store

_STYLE_KEYS = {
    "ink": "ink",
    "font": "font",
    "fontSize": "font_size",
    "lineGap": "line_gap",
    "marginLeft": "margin_left",
    "wobble": "wobble",
    "mathMode": "math",
    "seed": "seed",
}


def _style(raw: Any, seed: int) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    converted = {new: raw[old] for old, new in _STYLE_KEYS.items() if old in raw}
    converted.setdefault("seed", seed)
    clean = Prefs.from_json(converted).to_json()
    return {
        key: clean[key]
        for key in ("ink", "font", "font_size", "line_gap", "margin_left", "wobble", "math", "seed")
    }


def _seconds(value: Any) -> float:
    number = float(value or 0)
    return number / 1000 if number > 1e11 else number  # eski bazada millisekund


def import_legacy(source: Path, store: Store) -> dict[str, int]:
    stats = {"chats": 0, "notebooks": 0, "sides": 0, "edits": 0, "skipped": 0}
    settings_path = source / "settings.json"
    notebooks_path = source / "notebooks.json"
    settings: dict[str, Any] = json.loads(settings_path.read_text("utf-8")) if settings_path.exists() else {}
    seeds: dict[int, int] = {}

    for key, raw in settings.items():
        chat_id = int(key)
        converted = {new: raw[old] for old, new in _STYLE_KEYS.items() if old in raw}
        converted["send_as"] = "file" if raw.get("asFile") is True else "photo"
        prefs = Prefs.from_json(converted)
        store.save_prefs(chat_id, prefs)
        seeds[chat_id] = prefs.seed
        stats["chats"] += 1

    data = json.loads(notebooks_path.read_text("utf-8")) if notebooks_path.exists() else {"notebooks": []}
    for raw in data.get("notebooks", []):
        if store.notebook(raw["id"]) is not None:
            stats["skipped"] += 1
            continue
        chat_id = int(raw["chatId"])
        seed = seeds.get(chat_id, Prefs().seed)
        sheets = raw["sheets"] if raw.get("sheets") in SHEET_CHOICES else 12
        paper = raw.get("paper") if raw.get("paper") in {p.value for p in Paper} else Paper.LINED.value
        store.create_notebook(
            chat_id,
            sheets,
            Paper(paper),
            raw.get("title"),
            notebook_id=raw["id"],
            created_at=_seconds(raw.get("createdAt")),
        )
        sides = [
            SideChange(i, side.get("text", ""), _style(side.get("style"), seed))
            for i, side in enumerate(raw.get("sides", []))
        ]
        if sides:
            store.apply(raw["id"], sides, "ko'chirish")
            store.conn.execute("DELETE FROM edits WHERE notebook_id = ?", (raw["id"],))
        history = [
            Edit(
                0,
                _seconds(item.get("at")),
                item.get("label", "yozuv"),
                [
                    SideChange(b["index"], b.get("text", ""), _style(b.get("style"), seed))
                    for b in item.get("before", [])
                ],
                int(item.get("addedSides", 0)),
            )
            for item in raw.get("history", [])
        ]
        store.import_history(raw["id"], history)
        stats["notebooks"] += 1
        stats["sides"] += len(sides)
        stats["edits"] += len(history)

    for key, raw in settings.items():
        active = raw.get("notebookId")
        if active and store.notebook(active) is not None:
            store.set_active(int(key), active)
    return stats


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    store = Store(Path(argv[1]))
    try:
        stats = import_legacy(Path(argv[0]), store)
    finally:
        store.close()
    print(", ".join(f"{k}: {v}" for k, v in stats.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
