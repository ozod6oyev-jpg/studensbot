"""Fizik birliklar: `9,8 m/s2`, `kg*m/s^2`, `8,8*10^3 kg/m3`, `J/(kg*K)`, `20 mkF`.

Birlik — o'zgaruvchilar ko'paytmasi emas: yaxlit yoziladi, darajasi ko'tariladi, kasr bo'lib
ketmaydi va katak daftarda harflari kataklarga sochilmaydi.
"""

from __future__ import annotations

import re

from daftar.engine.math.nodes import Node, Row, Scripts, Sym, Text, Unit
from daftar.engine.math.tables import SUPERSCRIPTS

_PREFIXES = ("", "G", "M", "k", "h", "d", "s", "c", "m", "mk", "μ", "n", "p")
_SCALED = (
    "m", "g", "s", "A", "N", "J", "W", "Vt", "V", "B", "Om", "Ω", "F", "C", "Kl", "T", "Tl", "Wb", "Vb", "Gn", "H",
    "Pa", "Hz", "Gs", "eV", "l", "mol", "kal", "bar", "Bk", "Gr", "Zv",
)  # fmt: skip
_SINGLE = (
    "K", "t", "min", "soat", "h", "kun", "sutka", "yil", "rad", "sr", "kd", "cd", "lm", "lk", "dptr", "atm", "ga",
    "ayl", "a.b.", "marta",
)  # fmt: skip
SYMBOLS = frozenset([p + b for p in _PREFIXES for b in _SCALED] + list(_SINGLE)) - {
    "ss",
    "cs",
    "hs",
    "dT",
    "ht",
}
"""Bitta birlik belgisi: kg, mkF, kOm, soat."""

CAPITALS = frozenset(s for s in SYMBOLS if len(s) > 1 and any("A" <= ch <= "Z" for ch in s))
"""Ichida bosh harf bor birliklar (kV, Pa, mkC) — matnda ham bosh harfi bosmada yoziladi."""

_DERIVED = frozenset(
    ["N", "J", "W", "Vt", "Pa", "V", "Om", "F", "C", "Kl", "Tl", "T", "Wb", "Vb", "Gn", "H", "Hz"]
)
_AMBIGUOUS = frozenset(["F", "V", "C", "T", "H"])
"""Kattalik nomi ham bo'ladigan birliklar: `F = N/m` — bu kuch formulasi bo'lishi mumkin."""

_NOT_BELOW = frozenset({"t", "marta", "kun", "yil"})
"""Maxrajda birlik emas, o'zgaruvchi bo'ladigan belgilar: `S/t`, `m/t`."""

_POWER = r"(?:\^?[2-4](?![\d.,]*\d)|\^[-−]?\d|\^\([-−]?\d\)|\^\{[-−]?\d\}|⁻?[¹²³⁴])"


def _one(symbols: frozenset[str]) -> str:
    names = "|".join(re.escape(s) for s in sorted(symbols, key=lambda s: (-len(s), s)))
    return rf"(?:{names})(?![a-zA-Zα-ωΩ'’]){_POWER}?"


_ANY, _BELOW = _one(SYMBOLS), _one(SYMBOLS - _NOT_BELOW)
_DOWN = rf"/(?:\({_BELOW}(?:[*·]{_BELOW})*\){_POWER}?|{_BELOW}(?:[*·]{_BELOW})*)"
SOURCE = rf"(?:{_ANY}(?:[*·]{_ANY})*(?:{_DOWN})*)(?![\w(])"
EXPRESSION = re.compile(SOURCE)

_AFTER_NUMBER = re.compile(rf"(?:\d|[)⁰¹²³⁴⁵⁶⁷⁸⁹])\s*({SOURCE})")
_RAISED = re.compile(r"[*·^²³⁴¹]|[a-zA-Zα-ωΩ][2-4]|\(")
_PIECE = re.compile(rf"(?P<text>[^\d^*⁻¹²³⁴()]+)|(?P<times>\*)|(?P<power>{_POWER})|(?P<rest>.)")

HEADING = re.compile(
    rf"^(?P<name>.*\S)\s*(?:,\s*(?P<unit>{SOURCE}|%|°C?|°)|(?<!/)(?P<open>[(\[])\s*(?P<inside>{SOURCE}|%|°C?)\s*[)\]]),?$"
)
"""Jadval ustuni nomi: `a, m/s2`, `U (V)`, `ε, %`."""


def match_unit(src: str, at: int, *, gap: bool, sure: bool = True) -> re.Match[str] | None:
    """`src[at:]` birlik bilan boshlansa — uni qaytaradi.

    `gap` — sondan keyin bo'shliq bormi: `2 m` — metr, `2m` esa ikki em. `sure` — oldida aniq son bor
    (qavsdan keyin bitta harf ko'paytma bo'lishi mumkin: `(a + 1) m`).
    """
    match = EXPRESSION.match(src, at)
    if match is None:
        return None
    text = match.group()
    if text in ("m*g", "m·g") or (len(text) == 1 and not (gap and sure)):
        return None
    if not gap and len(re.split(r"[*·/]", text)[0]) == 1 and "/" not in text:
        return None  # `2s2`, `3m^2` — birlik emas
    return match


def is_compound(text: str) -> bool:
    """`m/s2`, `N*m`, `m^3` — yolg'iz turganda ham birlikligi aniq yozuv."""
    return EXPRESSION.fullmatch(text) is not None and re.search(r"[*·/^²³⁴⁻]", text) is not None


def is_definition(text: str) -> bool:
    """`N = kg*m/s2`, `J = N*m` — birlikning boshqa birliklar orqali ifodasi."""
    name, equals, value = (part.strip() for part in text.partition("="))
    if not equals or name not in _DERIVED or not is_compound(value):
        return False
    return "kg" in value or (name not in _AMBIGUOUS and re.search(r"[A-Z]", value) is not None)


def needs_setting(text: str) -> bool:
    """Matnda darajali yoki ko'paytmali birlik bormi: `9,8 m/s2`, `5 N*m` (`10 m/s` esa so'z kabi yoziladi)."""
    return any(
        _RAISED.search(match[1]) and match_unit(text, match.start(1), gap=text[match.start(1) - 1].isspace())
        for match in _AFTER_NUMBER.finditer(text)
    )


def without_units(text: str) -> str:
    """`v = 10/2 m/s` → `v = 10/2`: qolgan `/` — haqiqiy kasr."""
    return _AFTER_NUMBER.sub(lambda match: match.group()[: match.start(1) - match.start()], text)


def pretty(text: str) -> str:
    """Birlik bitta satr bo'lib: `m/s^2` → `m/s²`, `N*m` → `N·m` (chizmadagi yozuvlar uchun)."""
    up = {plain: raised for raised, plain in SUPERSCRIPTS.items() if plain in "0123456789−"}

    def fix(match: re.Match[str]) -> str:
        power = re.sub(
            _POWER, lambda p: "".join(up[c] for c in _digits(p.group())), match[1].replace("*", "·")
        )
        return match.group()[: match.start(1) - match.start()] + power

    return _AFTER_NUMBER.sub(fix, text)


def _digits(power: str) -> str:
    plain = "".join(SUPERSCRIPTS.get(ch, ch) for ch in power).replace("-", "−")
    return "".join(ch for ch in plain if ch.isdigit() or ch == "−")


def unit_node(text: str) -> Node:
    """Birlik matnidan tugun: `kg/m3` → «kg/m» ustida 3; `N*m2/C2` — bir necha darajali birlik."""
    parts: list[Node] = []
    written = ""

    def flush() -> None:
        nonlocal written
        if written:
            parts.append(Text(written, capitals=True))
            written = ""

    for match in _PIECE.finditer(text):
        if match["power"]:
            power = Row([Sym(ch) for ch in _digits(match["power"])])
            flush()
            parts[-1] = Scripts(parts[-1], None, power)
        else:
            written += "·" if match["times"] else match.group()
    flush()
    return parts[0] if len(parts) == 1 else Unit(Row(parts))
