"""Matn ichidagi formulalarni topish.

Formula deb hisoblanadi:
  * `$...$` (yoki `$$...$$`) ichidagi hamma narsa;
  * bo'shliqsiz bo'lak (qavslar, `\\begin..\\end`, `\\left..\\right` ichidagi bo'shliqlar
    hisobga olinmaydi), agar unda LaTeX buyrug'i (`\\frac`), daraja/indeks (`x^2`, `a_1`),
    `√` yoki ²/₁ kabi belgilar bo'lsa.
Oddiy so'zlar va `____` (to'ldiriladigan joy) formulaga aylanmaydi.
"""

from __future__ import annotations

import re

from daftar.engine.math.tables import FUNCTIONS, LIMIT_WORDS, SUBSCRIPTS, SUPERSCRIPTS

_OPENERS = re.compile(r"\\(begin|left)(?![a-zA-Z])")
_CLOSERS = re.compile(r"\\(end|right)(?![a-zA-Z])")
_COMMAND = re.compile(r"\\([a-zA-Z]+|[,;:!{}|])")
_SCRIPT = re.compile(r"[^\s_^][\^_](?=[^\s_^])")
_SPECIAL = frozenset("√") | frozenset(SUPERSCRIPTS) | frozenset(SUBSCRIPTS)
_MATHISH = re.compile(r"[0-9a-zA-Z+\-−=<>≤≥≠≈±×·÷:/().,!|'°%]+")
_WORD = re.compile(r"[a-zA-Z]{2,}")


STOP_WORDS = frozenset(
    [
        "va",
        "bu",
        "u",
        "ul",
        "ham",
        "har",
        "bir",
        "biz",
        "siz",
        "men",
        "sen",
        "shu",
        "yo",
        "deb",
        "bor",
        "edi",
        "uni",
        "unga",
        "uch",
        "oy",
        "kun",
        "yil",
        "ot",
        "it",
        "ish",
        "uy",
        "dars",
        "son",
        "gap",
        "bob",
        "nur",
        "tog",
        "suv",
        "non",
        "kim",
        "nima",
        "the",
        "and",
        "or",
        "of",
        "to",
        "in",
        "on",
        "at",
        "by",
        "is",
        "it",
        "an",
        "as",
        "if",
        "no",
        "yes",
        "do",
        "go",
        "we",
        "he",
        "she",
        "my",
    ]
)
"""Formulaga qo'shilmaydigan qisqa so'zlar (o'zbek, ingliz). Qolgan 2–3 harfli bo'laklar
(`ad`, `bc`, `ma`, `mv`) formula yonida o'zgaruvchilar ko'paytmasi deb olinadi."""


def is_mathish(token: str) -> bool:
    """Formula yonidagi oddiy bo'lak: `-`, `5x`, `=`, `0,`, `ad` — u ham formulaga qo'shiladi."""
    if not _MATHISH.fullmatch(token):
        return False
    for word in _WORD.findall(token):
        if word in FUNCTIONS or word in LIMIT_WORDS:
            continue
        if len(word) > 3 or word.lower() in STOP_WORDS:
            return False
    return True


def is_math(token: str) -> bool:
    if _COMMAND.search(token) or _SCRIPT.search(token):
        return True
    return any(ch in _SPECIAL for ch in token)


def math_spans(text: str) -> list[tuple[int, int, str]]:
    """(boshi, oxiri, formula matni) ro'yxati — matndagi tartibda.

    `x^2 - 5x + 6 = 0` bitta formula bo'ladi: formula yonidagi `-`, `5x`, `=` kabi
    bo'laklar unga qo'shiladi (aks holda minus qisqa chiziq bo'lib, bo'shliqlar notekis chiqadi).
    """
    tokens = _tokens(text)
    spans: list[tuple[int, int, str]] = []
    i = 0
    while i < len(tokens):
        start, end, kind = tokens[i]
        if kind == "dollar":
            marker = 2 if text.startswith("$$", start) else 1
            spans.append((start, end, text[start + marker : end - marker]))
            i += 1
            continue
        if kind == "text":
            i += 1
            continue
        j = i
        while j < len(tokens) and tokens[j][2] in ("math", "ish"):
            j += 1
        group = tokens[i:j]
        if any(kind == "math" for _, _, kind in group):
            spans.append((group[0][0], group[-1][1], text[group[0][0] : group[-1][1]]))
        i = max(j, i + 1)
    return spans


def _tokens(text: str) -> list[tuple[int, int, str]]:
    """Bo'shliq bilan ajratilgan bo'laklar: (boshi, oxiri, turi) — dollar | math | ish | text."""
    out: list[tuple[int, int, str]] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "$":
            double = text.startswith("$$", i)
            marker = "$$" if double else "$"
            close = text.find(marker, i + len(marker))
            if close != -1:
                end = close + len(marker)
                out.append((i, end, "dollar"))
                i = end
                continue
        if ch.isspace():
            i += 1
            continue
        start, depth = i, 0
        while i < n:
            ch = text[i]
            if ch == "\\":
                opener = _OPENERS.match(text, i)
                closer = _CLOSERS.match(text, i) if opener is None else None
                if opener:
                    depth += 1
                    i = opener.end()
                    continue
                if closer:
                    depth -= 1
                    i = closer.end()
                    continue
                i += 2
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            elif depth <= 0 and (ch.isspace() or (ch == "$" and i > start)):
                # Yopilmagan `$` oddiy belgi bo'lib bo'lak ichida qoladi (aks holda sikl to'xtamaydi).
                break
            i += 1
        token = text[start:i]
        kind = "math" if is_math(token) else "ish" if is_mathish(token) else "text"
        out.append((start, i, kind))
    return out
