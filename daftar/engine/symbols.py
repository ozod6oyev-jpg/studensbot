"""Qalam harakatlari bilan chiziladigan belgilar (shriftda yo'q matematik belgilar uchun).

Koordinatalar "em" qutisida: x — 0 (belgi boshi) dan advance gacha,
y — 0 asosiy chiziq, yuqoriga musbat. Kichik harf balandligi 0.5, bosh harfniki 0.7,
matematik o'q 0.32 deb chizilgan; `fitted` belgini shriftning haqiqiy o'lchamiga keltiradi.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path

_DATA = Path(__file__).with_name("data") / "symbols.json"

DEFAULT_PEN = 0.075
"""Qalam uchi qalinligi (em)."""

X_HEIGHT, CAP_HEIGHT, AXIS = 0.5, 0.7, 0.32
"""Belgilar shu o'lchamdagi shrift uchun chizilgan."""

Point = tuple[float, float]


@dataclass(frozen=True)
class Stroke:
    points: tuple[Point, ...]
    width: float = DEFAULT_PEN
    closed: bool = False


@dataclass(frozen=True)
class Symbol:
    advance: float
    strokes: tuple[Stroke, ...]
    fit: str = "op"
    """Nimaga qarab kattalashadi: x — kichik harf, cap — bosh harf, op — amal belgisi, set — amaldan yirikroq."""

    def scaled(self, k: float, pen: float) -> Symbol:
        strokes = tuple(
            replace(
                stroke,
                points=tuple((x * k, y * k) for x, y in stroke.points),
                width=stroke.width / DEFAULT_PEN * pen,
            )
            for stroke in self.strokes
        )
        return replace(self, advance=self.advance * k, strokes=strokes)


def fitted(symbol: Symbol, x_height: float, cap_height: float, axis: float, pen: float) -> Symbol:
    """Belgi shu shrift harflari bilan bir xil yiriklikda va bir xil qalam qalinligida."""
    k = {
        "x": x_height / X_HEIGHT,
        "cap": cap_height / CAP_HEIGHT,
        "op": axis / AXIS,
        "set": 1.2 * axis / AXIS,
    }[symbol.fit]
    return symbol.scaled(k, pen)


def _smooth(points: list[Point], closed: bool) -> tuple[Point, ...]:
    """Nazorat nuqtalarining o'zidan o'tadigan silliq egri (Katmull–Rom)."""
    n = len(points)
    if n < 3:
        return tuple(points)

    def at(i: int) -> Point:
        return points[i % n] if closed else points[min(max(i, 0), n - 1)]

    out: list[Point] = [points[0]]
    for i in range(n if closed else n - 1):
        a, b, c, d = at(i - 1), at(i), at(i + 1), at(i + 2)
        for step in range(1, 7):
            t = step / 6
            weights = (
                -0.5 * t + t * t - 0.5 * t**3,
                1 - 2.5 * t * t + 1.5 * t**3,
                0.5 * t + 2 * t * t - 1.5 * t**3,
                -0.5 * t * t + 0.5 * t**3,
            )
            out.append(
                (
                    sum(w * p[0] for w, p in zip(weights, (a, b, c, d), strict=True)),
                    sum(w * p[1] for w, p in zip(weights, (a, b, c, d), strict=True)),
                )
            )
    return tuple(out)


def _stroke(data: dict) -> Stroke:
    points = [(p[0], p[1]) for p in data["points"]]
    closed = data.get("closed", False)
    return Stroke(
        points=_smooth(points, closed) if data.get("smooth") else tuple(points),
        width=data.get("width", DEFAULT_PEN),
        closed=closed,
    )


def _load() -> dict[str, Symbol]:
    raw = json.loads(_DATA.read_text("utf-8"))
    return {
        ch: Symbol(item["advance"], tuple(_stroke(s) for s in item["strokes"]), item.get("fit", "op"))
        for ch, item in raw.items()
    }


SYMBOLS: dict[str, Symbol] = _load()


def has_symbol(ch: str) -> bool:
    return ch in SYMBOLS
