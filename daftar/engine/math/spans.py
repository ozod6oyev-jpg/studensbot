"""Matn ichidagi formulalarni topish.

Formula deb hisoblanadi:
  * `$...$`, `$$...$$`, `\\(...\\)`, `\\[...\\]` ichidagi hamma narsa — aniq LaTeX (`Exact`);
  * bo'shliqsiz bo'lak (qavslar, `\\begin..\\end`, `\\left..\\right` ichidagi bo'shliqlar
    hisobga olinmaydi), agar unda LaTeX buyrug'i (`\\frac`), daraja/indeks (`x^2`, `a_1`),
    `√` yoki ²/₁ kabi belgilar bo'lsa;
  * `natural` — chatda oddiy yozilgan matematika: `1/2`, `x >= 5`, `|x - 3|`, `sin(2x)`, `∠ABC = 90°`.
Oddiy so'zlar, ro'yxat raqamlari (`a)`, `1)`), chiziqchali gaplar va `____` formulaga aylanmaydi.
"""

from __future__ import annotations

import re

from daftar.engine.math.tables import (
    BARE_FUNCTIONS,
    BIG_SIGNS,
    COMBINING,
    GREEK_WORDS,
    LIMIT_WORDS,
    SUBSCRIPTS,
    SUPERSCRIPTS,
    UNITS,
    VULGAR,
    WRAPPERS,
)
from daftar.engine.math.units import SYMBOLS, is_compound, needs_setting, without_units


class Exact(str):
    """`$...$` ichidagi formula: chat yozuvi qoidalarisiz, aniq LaTeX sifatida o'qiladi."""

    __slots__ = ()


_OPENERS = re.compile(r"\\(begin|left)(?![a-zA-Z])")
_CLOSERS = re.compile(r"\\(end|right)(?![a-zA-Z])")
_COMMAND = re.compile(r"\\([a-zA-Z]+|[,;:!{}|])")
_SCRIPT = re.compile(r"[^\s_^][\^_](?=[^\s_^])")
_DISPLAY = re.compile(r"\\\((.+?)\\\)|\\\[(.+?)\\\]")
_SPECIAL = frozenset("√") | frozenset(SUPERSCRIPTS) | frozenset(SUBSCRIPTS)
_MATHISH = re.compile(r"[0-9a-zA-Z+\-−=<>≤≥≠≈±×·÷:/().,!|'°%]+")
_WORD = re.compile(r"[a-zA-Z]{2,}")

_GREEK = "α-ωΑ-Ω"
_SIGNS = (
    "∓∗∙≡≢≅≃≪≫∼∝∞∈∉∋⊂⊃⊄⊆⊇∪∩∅∀∃∄∧∨¬∠∡∟⊥⟂∥∦△∆∇∂ℝℕℤℚℂℙ→←↔↦⇒⇐⇔⟶⟹⟺∘⊕⊗⊙□…⋯⋮⋱‖⟨⟩⌊⌋⌈⌉√∛∜′″‴ℓℏ"
    + "".join(BIG_SIGNS)
    + "".join(VULGAR)
    + "".join(COMBINING)
)
_EXTRA = _SIGNS + "≤≥≠≈±×·÷"
_NATURAL = re.compile(
    rf"[0-9a-zA-Z{_GREEK}+\-−–—=<>:/().,;!|'’°%*^_\[\]{{}}~{re.escape(_EXTRA)}{''.join(SUPERSCRIPTS)}{''.join(SUBSCRIPTS)}]+"
)
_NATURAL_SIGN = re.compile(rf"[{_GREEK}{re.escape(_SIGNS)}]")
_LIST_MARK = re.compile(r"\(?\w{1,3}\)[.,]?")
_APOSTROPHE_WORD = re.compile(r"[a-zA-Z]['’ʻ‘`][a-zA-Z]")
_KNOWN = frozenset(
    BARE_FUNCTIONS
    | LIMIT_WORDS
    | set(GREEK_WORDS)
    | set(WRAPPERS)
    | {"sqrt", "cbrt", "root", "abs", "int", "const"}
)
_CALL = re.compile(
    rf"(?<![a-zA-Z])(?:{'|'.join(sorted(_KNOWN | {'sum', 'prod'}, key=len, reverse=True))})\s*[\d(_^\[]"
)
_FUNCTION = re.compile(
    rf"(?<![a-zA-Z])(?:{'|'.join(sorted(BARE_FUNCTIONS, key=len, reverse=True))})[xyzt]?(?![a-zA-Z])"
)
_TYPED = re.compile(r"[<>!=~]=|=[<>]|->|\+-|\+/-|_\|_|(?<=\s)\|\|(?=\s)|\*|\d!|[a-zA-Z)]!(?=\s*[=/·(+\-]|$)")
_PRIME = re.compile(r"(?<![a-zA-Z])[a-zA-Z]['’]{1,3}(?=\s*[(=+\-)]|$)")
_DASH = re.compile(r"[\w)\]°%]\s*[–—]\s*[\d(√a-zA-Z\\]")
_SLASH = re.compile(rf"[\w)\]{_GREEK}!'’°]\s*/\s*[\w(√\-−{_GREEK}\\]")
_BARS = re.compile(r"\|[^|]+\|")
_BRACES = re.compile(r"\{[^{}]*\}")
_ROWS = re.compile(r"[(\[|][^()\[\]|;]*\S\s+[^()\[\];]*;[^()\[\]]*[)\]|]")
_EQUATION = re.compile(r"[=<>+]")
_RATE = re.compile(r"\d\s*(?:[a-zA-Z]{1,3})/(?:[a-zA-Z]{1,4})(?:\^?[23²³])?[.,;)]*$")

_LITERAL = re.compile(r"[(]?(?:[TtNn]/[Rr]|n/a)[.,;:)]*")
"""Kasr emas, qisqartma: T/r — tartib raqami."""

STOP_WORDS = frozenset(
    [
        "a",
        "agar",
        "all",
        "an",
        "ana",
        "and",
        "are",
        "as",
        "asr",
        "at",
        "ayt",
        "ber",
        "bet",
        "bil",
        "bir",
        "biz",
        "bo",
        "bob",
        "bor",
        "bu",
        "bunda",
        "but",
        "by",
        "da",
        "dan",
        "dars",
        "deb",
        "do",
        "edi",
        "ekan",
        "esa",
        "et",
        "for",
        "ga",
        "gap",
        "go",
        "goh",
        "hafta",
        "ham",
        "har",
        "he",
        "hech",
        "her",
        "his",
        "if",
        "ikkala",
        "ikki",
        "in",
        "is",
        "ish",
        "it",
        "its",
        "kel",
        "kim",
        "ko",
        "kun",
        "mana",
        "men",
        "ming",
        "misol",
        "my",
        "nega",
        "ni",
        "nima",
        "no",
        "nol",
        "non",
        "not",
        "nur",
        "of",
        "ol",
        "on",
        "or",
        "ot",
        "our",
        "oy",
        "per",
        "qani",
        "qism",
        "qol",
        "sen",
        "she",
        "shu",
        "siz",
        "sm2",
        "so",
        "soat",
        "son",
        "suv",
        "ta",
        "the",
        "to",
        "tog",
        "tom",
        "top",
        "u",
        "uch",
        "ul",
        "unda",
        "unga",
        "uni",
        "uy",
        "uz",
        "va",
        "via",
        "was",
        "we",
        "ya",
        "yana",
        "yes",
        "yil",
        "yo",
        "yoki",
        "yoq",
        "you",
        "yoz",
        "yuz",
        "zero",
    ]
)
"""Formulaga qo'shilmaydigan qisqa so'zlar (o'zbek, ingliz). Qolgan 2–3 harfli bo'laklar
(`ad`, `bc`, `ma`, `mv`) formula yonida o'zgaruvchilar ko'paytmasi deb olinadi."""


def is_mathish(token: str, natural: bool = False) -> bool:
    """Formula yonidagi oddiy bo'lak: `-`, `5x`, `=`, `0,`, `ad` — u ham formulaga qo'shiladi."""
    if not (_NATURAL if natural else _MATHISH).fullmatch(token):
        return False
    if natural and (_APOSTROPHE_WORD.search(token) or not token.strip("_")):
        return False
    if natural and _LITERAL.fullmatch(token):
        return False
    if natural and is_compound(token.strip(".,;:")):
        return not token.strip(".,;:").endswith(("/soat", "/min", "/kun"))
    if natural and not token.strip(".,;:!'’"):
        return token.strip(",;") == "..."  # a₁, a₂, ..., aₙ
    for word in _WORD.findall(token):
        if word in BARE_FUNCTIONS or word in LIMIT_WORDS or (natural and (word in _KNOWN or word in UNITS)):
            continue
        if natural and word.isupper() and len(word) <= 6:
            continue
        if natural and word == "as" and re.search(r"\das", token):
            continue  # v^2 = 2as
        if natural and word[:-1] in BARE_FUNCTIONS and word[-1] in "xyzt":
            continue
        if len(word) > 3 or (word.lower() in STOP_WORDS and not (natural and word == "an")):
            return False
    return True


def is_math(token: str) -> bool:
    if _COMMAND.search(token) or _SCRIPT.search(token):
        return True
    return any(ch in _SPECIAL for ch in token)


def _reads_as_math(text: str, indexed: frozenset[str], every: bool) -> bool:
    """Chat yozuvidagi bo'lak formula bo'lib chizilishi kerakmi (`2x + 3 = 7` esa kataklarga shundoq yoziladi)."""
    if (
        every
        or _NATURAL_SIGN.search(text)
        or _TYPED.search(text)
        or _PRIME.search(text)
        or _CALL.search(text)
        or needs_setting(text)
    ):
        return True
    if _FUNCTION.search(text) and len(text.split()) > 1:
        return True
    if _SLASH.search(text) and _SLASH.search(without_units(_RATE.sub("0", text))):
        return True
    if _DASH.search(text) or _BRACES.search(text) or _ROWS.search(text) or _BARS.search(text):
        return True
    return any(re.search(rf"(?<![a-z]){re.escape(letter)}\d", text) for letter in indexed)


Token = tuple[int, int, str]


def math_spans(
    text: str,
    natural: bool = False,
    indexed: frozenset[str] = frozenset(),
    every: bool = False,
    equations: bool = False,
) -> list[tuple[int, int, str]]:
    """(boshi, oxiri, formula matni) ro'yxati — matndagi tartibda.

    `x^2 - 5x + 6 = 0` bitta formula bo'ladi: formula yonidagi `-`, `5x`, `=` kabi
    bo'laklar unga qo'shiladi (aks holda minus qisqa chiziq bo'lib, bo'shliqlar notekis chiqadi).
    `natural` — chat yozuvi ham taniladi; `equations` — `2x + 3 = 7` ham formula (kataksiz qog'ozda);
    `every` — matematikaga o'xshagan har bo'lak (sistema, matritsa va jadval kataklarida).
    """
    tokens = _tokens(text, natural)
    spans: list[tuple[int, int, str]] = []
    i = 0
    while i < len(tokens):
        start, end, kind = tokens[i]
        if kind == "exact":
            shown = text[start:end]
            marker = 2 if shown.startswith(("$$", "\\")) else 1
            spans.append((start, end, Exact(shown[marker:-marker])))
            i += 1
            continue
        if kind == "text":
            i += 1
            continue
        j = i
        while j < len(tokens) and tokens[j][2] in ("math", "ish"):
            j += 1
        for group in _groups(text, tokens[i:j], tokens, i) if natural else [tokens[i:j]]:
            source = text[group[0][0] : group[-1][1]]
            solid = any(kind == "math" for _, _, kind in group)
            equation = equations and len(group) > 1 and _EQUATION.search(source) is not None
            if solid or (natural and (equation or _reads_as_math(source, indexed, every))):
                spans.append((group[0][0], group[-1][1], source))
        i = max(j, i + 1)
    return spans


_OPERATOR_END = re.compile(r"[=+\-−–—*·×:/<>≤≥≠≈±÷(\[{|→∈⊂∪∩⊥∥]$")
_NUMBER_END = re.compile(r"(?:^|[^a-zA-Z\d.,])[\d.,]*\d$")
_OPERATOR_START = re.compile(r"[=+\-−*·×/<>≤≥≠≈±÷)\]}|→∈⊂∪∩⊥∥]")


def _groups(text: str, group: list[Token], tokens: list[Token], at: int) -> list[list[Token]]:
    """Formulaga adashib qo'shilgan so'z, tire va ro'yxat raqamini ajratadi: `x = 5 ga teng`, `a) x^2`."""

    def token(k: int) -> str:
        return text[group[k][0] : group[k][1]] if 0 <= k < len(group) else ""

    parts: list[list[Token]] = [[]]
    depth = 0
    for k, item in enumerate(group):
        word = token(k)
        bare = word.strip(".,;:!")
        letters = bare.isalpha() and bare.isascii() and len(bare) > 1
        known = bare in _KNOWN or bare.isupper() or (len(bare) == 2 and bare[0] == "d")
        known = known or (bare[:-1] in BARE_FUNCTIONS and bare[-1] in "xyzt")
        unit = (bare in UNITS or bare in SYMBOLS) and _NUMBER_END.search(token(k - 1)) is not None
        if bare == "ga":  # `5 ga teng` — qo'shimcha; gektar faqat ifoda oxirida
            unit = unit and k + 1 == len(group) and at + k + 1 == len(tokens)
        joined = _OPERATOR_END.search(token(k - 1)) or (
            _OPERATOR_START.match(token(k + 1)) and not token(k + 1).startswith(("-", "–", "—"))
        )
        split = letters and not known and not unit and not joined
        split = split or (depth <= 0 and _LIST_MARK.fullmatch(word) is not None and not word.startswith("("))
        if split:
            parts.append([])
            depth = 0
            continue
        depth += sum(word.count(c) for c in "([") - sum(word.count(c) for c in ")]")
        parts[-1].append(item)
    out: list[list[Token]] = []
    for part in parts:
        # `Javob - x = 5`, `- x = 5`: so'zdan keyingi yoki qator boshidagi tire — minus emas.
        while part and text[part[0][0] : part[0][1]] in ("-", "–", "—", ":", ",", ".", "...", "...,"):
            part = part[1:]
        while part and text[part[-1][0] : part[-1][1]] in ("-", "–", "—", ":", ",", "."):
            part = part[:-1]
        if part:
            out.append(part)
    return out


def _tokens(text: str, natural: bool = False) -> list[Token]:
    """Bo'shliq bilan ajratilgan bo'laklar: (boshi, oxiri, turi) — exact | math | ish | text."""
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
                out.append((i, end, "exact"))
                i = end
                continue
        display = _DISPLAY.match(text, i) if ch == "\\" else None
        if display:
            out.append((i, display.end(), "exact"))
            i = display.end()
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
                if text.startswith(("\\(", "\\["), i) and i > start and _DISPLAY.match(text, i):
                    break
                i += 2
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            elif depth <= 0 and (ch.isspace() or (ch == "$" and i > start)):
                # Yopilmagan `$` oddiy belgi bo'lib bo'lak ichida qoladi (aks holda sikl to'xtamaydi).
                break
            elif natural and ch.isspace() and "}" not in text[i:]:
                break  # yopilmagan `{` butun qatorni yutib yubormasin
            i += 1
        token = text[start:i]
        if natural and is_mathish("".join(token.split()), True):
            kind = "math" if is_math(token) else "ish"
        else:
            kind = "math" if is_math(token) else "ish" if not natural and is_mathish(token) else "text"
        out.append((start, i, kind))
    return out
