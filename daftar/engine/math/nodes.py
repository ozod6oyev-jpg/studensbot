"""Formula daraxti (AST): parser shu tugunlarni quradi, typeset ularni joylaydi."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Cls(StrEnum):
    """TeX belgi sinflari — ular orasidagi bo'shliq shu sinflarga qarab qo'yiladi."""

    ORD = "ord"
    OP = "op"
    BIN = "bin"
    REL = "rel"
    OPEN = "open"
    CLOSE = "close"
    PUNCT = "punct"
    INNER = "inner"


class Node:
    cls: Cls = Cls.ORD


@dataclass
class Sym(Node):
    """Bitta belgi: harf, raqam, amal, munosabat yoki qavs."""

    ch: str
    cls: Cls = Cls.ORD
    spaced: bool = False
    """Manbada belgidan keyin bo'shliq bor edi (`1, 2` — ro'yxat; `9,8` — o'nli kasr)."""


@dataclass
class Text(Node):
    """Tik yoziladigan so'z: funksiya nomi (sin, log), \\text{...}, birlik."""

    text: str
    cls: Cls = Cls.ORD
    capitals: bool = False
    """Fizik birlik (kV, Pa): bosh harflari doim bosmada."""


@dataclass
class Unit(Node):
    """Bir necha darajali birlik (`N·m²/C²`) — kataklarga bo'linmay, yaxlit yoziladi."""

    body: Row
    cls: Cls = Cls.ORD


@dataclass
class Space(Node):
    em: float
    cls: Cls = Cls.ORD


@dataclass
class Row(Node):
    items: list[Node] = field(default_factory=list)
    cls: Cls = Cls.ORD


@dataclass
class Frac(Node):
    num: Row
    den: Row
    bar: bool = True
    cls: Cls = Cls.INNER


@dataclass
class Sqrt(Node):
    body: Row
    index: Row | None = None


@dataclass
class BigOp(Node):
    """Katta operator: ∑, ∏, ∫ yoki lim/max/min. `limits` — chegaralar ostida va ustida."""

    symbol: str
    limits: bool
    scale: float = 1.0
    word: bool = False
    """True — lim, max kabi so'z; False — ∑, ∫ kabi belgi."""
    cls: Cls = Cls.OP


@dataclass
class Scripts(Node):
    base: Node
    sub: Row | None = None
    sup: Row | None = None
    auto: bool = False
    """Indeks `x1` dan olingan: ortidan `^2` kelsa, shu tugunga qo'shiladi."""

    @property
    def cls(self) -> Cls:  # type: ignore[override]
        return self.base.cls


@dataclass
class Fenced(Node):
    """\\left( ... \\right) — qavslar ichidagi ifoda balandligiga moslashadi. "." — qavs yo'q."""

    left: str
    body: Row
    right: str
    cls: Cls = Cls.INNER


@dataclass
class Array(Node):
    """Matritsa, sistema yoki jadval."""

    rows: list[list[Row]]
    align: list[str]
    """Har ustun: "l", "c" yoki "r"."""
    kind: str = "matrix"
    """matrix | cases | table | aligned"""
    left: str = "."
    right: str = "."
    spans: dict[tuple[int, int], tuple[int, int]] = field(default_factory=dict)
    """Birlashgan jadval kataklari: (qator, ustun) → (nechta qator, nechta ustun)."""
    vlines: set[int] = field(default_factory=set)
    """Vertikal chiziq turadigan ustun chegaralari (0 — chap chet)."""
    hlines: set[int] = field(default_factory=set)
    """Gorizontal chiziq turadigan qator chegaralari (0 — tepa)."""
    cls: Cls = Cls.INNER


@dataclass
class Accent(Node):
    """Ustki/ostki belgi: overline, vec, hat, tilde, dot, ddot, underline."""

    kind: str
    body: Row


@dataclass
class Stack(Node):
    """Belgining ustida/ostida yozuv: \\overset, \\underset, \\xrightarrow (`arrow` — cho'ziladigan strelka)."""

    base: Row
    over: Row | None = None
    under: Row | None = None
    arrow: bool = False
    cls: Cls = Cls.ORD
