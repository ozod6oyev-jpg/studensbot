"""Qalam harakatlari bilan chiziladigan belgilar (shriftda yo'q matematik belgilar uchun).

Koordinatalar "em" qutisida: x — 0 (belgi boshi) dan advance gacha,
y — 0 asosiy chiziq, yuqoriga musbat. Kichik harf balandligi ≈ 0.5.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

_DATA = Path(__file__).with_name("data") / "symbols.json"

DEFAULT_PEN = 0.075
"""Qalam uchi qalinligi (em)."""


@dataclass(frozen=True)
class Stroke:
    points: tuple[tuple[float, float], ...]
    width: float = DEFAULT_PEN
    closed: bool = False


@dataclass(frozen=True)
class Symbol:
    advance: float
    strokes: tuple[Stroke, ...]


def _load() -> dict[str, Symbol]:
    raw = json.loads(_DATA.read_text("utf-8"))
    return {
        ch: Symbol(
            advance=item["advance"],
            strokes=tuple(
                Stroke(
                    points=tuple((p[0], p[1]) for p in stroke["points"]),
                    width=stroke.get("width", DEFAULT_PEN),
                    closed=stroke.get("closed", False),
                )
                for stroke in item["strokes"]
            ),
        )
        for ch, item in raw.items()
    }


SYMBOLS: dict[str, Symbol] = _load()


def has_symbol(ch: str) -> bool:
    return ch in SYMBOLS
