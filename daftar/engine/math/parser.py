"""Formulani daraxtga (AST) aylantiradi: LaTeX ham, chatda oddiy yozilgan matematika ham.

LaTeX: kasr, ildiz, daraja/indeks, limit, integral, yig'indi, matritsa, sistema, jadval,
qavslar (\\left/\\right), ustki belgilar, funksiyalar, fizik birliklar (\\SI).
Chat yozuvi (`natural`): `x^10`, `x^(n+1)`, `√(x+1)`, `sqrt(5)`, `(a+b)/c`, `lim x->0`,
`∫[0;1]`, `x1`, `>=`, `2pi`, `vec(AB)`, `½`. Xato yozilgan joyda parser to'xtamaydi —
tushunganini chizadi va ogohlantirish qoldiradi.
"""

from __future__ import annotations

import re
import unicodedata

from daftar.engine.math.compose import compose
from daftar.engine.math.nodes import (
    Accent,
    Array,
    BigOp,
    Cls,
    Fenced,
    Frac,
    Node,
    Row,
    Scripts,
    Space,
    Sqrt,
    Stack,
    Sym,
    Text,
)
from daftar.engine.math.tables import (
    ACCENTS,
    BARE_FUNCTIONS,
    BIG_OPERATORS,
    BIG_SIGNS,
    BIG_WORDS,
    COMBINING,
    DELIMITERS,
    DOUBLE_STRUCK,
    ENV_FENCES,
    FUNCTIONS,
    GREEK_WORDS,
    LIMIT_WORDS,
    NAMES,
    OPERATORS,
    SPACE_WORDS,
    SPACES,
    SUBSCRIPTS,
    SUPERSCRIPTS,
    UNITS,
    VULGAR,
    WRAPPERS,
    char_class,
)
from daftar.engine.math.units import is_compound, is_definition, match_unit, unit_node

MAX_DEPTH = 24
_NAME = re.compile(r"[a-zA-Z]+")
_IGNORED = frozenset(
    [
        "displaystyle",
        "textstyle",
        "scriptstyle",
        "hline",
        "left.",
        "mathstrut",
        "strut",
        "nonumber",
        "notag",
        "label",
        "rm",
        "bf",
        "it",
    ]
)
_STYLE_COMMANDS = frozenset(
    ["mathbf", "boldsymbol", "bm", "mathit", "mathbb", "mathcal", "mathsf", "mathfrak", "mathscr"]
)
_TEXT_COMMANDS = frozenset(["text", "mathrm", "textrm", "mbox", "textit", "textbf", "textup"])
_BIG = frozenset(
    ["big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr", "biggl", "biggr", "Biggl", "Biggr"]
)


_LIMITS = re.compile(r"\\(limits|nolimits)(?![a-zA-Z])\s*")
_POWER = re.compile(r"[+\-−]?\d+(?:\.\d+)?|[+\-−](?=[a-zA-Zα-ω(\\{])")
_INDEX_PAIR = re.compile(r"\d(?:,\d)+(?![\d,])")
_INDEX_RUN = re.compile(r"[a-zA-Z0-9]*[oOgG]'[a-zA-Z]+|[a-zA-Z0-9]+")
"""`F_ishq`, `t_o'rt` (canonical apostrofni bir xil qiladi)."""
_GREEK_INDEX = re.compile(r"(\d{1,2})(?!\d|[.,]\d)")
_ROOT_INDEX = re.compile(f"([{''.join(SUPERSCRIPTS)}]+)√")
_APPROACH = re.compile(
    r"\s*(?P<open>[(\[])?\s*(?P<var>[a-zA-Zα-ω](?:_?\w)?)\s*(?:->|→|\\to(?![a-zA-Z]))\s*(?P<to>[^\s()\[\],;]+)"
)
_LOG_BASE = re.compile(r"(\d+)(?=\s*[a-zA-Z(√α-ω]|\s+\d)")
_PIECE_END = re.compile(r"[;\n]|,(?!\d)")
_ATTACHED = re.compile(r"(\d{1,2})(?!\d|[.,]\d)")
_PRIMES = str.maketrans({"′": "'", "″": "''", "‴": "'" * 3, **dict.fromkeys("’‘ʻʼ`", "'")})
_SAME = str.maketrans(dict(zip("⟂⩽⩾⟶⟹⟺⟵•∙⋅∶∣⁄∕△ϕϵµ", "⊥≤≥→⇒⇔←···:|//∆φεμ", strict=True)))
"""Har xil klaviatura va dasturlardan kelgan bir xil ma'noli belgilar."""
_DEGREE = re.compile(r"\s*\^\s*(?:\\circ(?![a-zA-Z])|\{\s*\\circ\s*\}|[∘°]|(?<=\d\^)[oо](?![a-zA-Z]))")
"""45^\\circ, 45^o — daraja belgisi."""


_GREEK_NAMES = frozenset("αβγδεζηθικλμνξρστφχψωΦΨΩ")


def parse(
    src: str,
    warnings: dict[str, None] | None = None,
    natural: bool = False,
    indexed: frozenset[str] = frozenset(),
) -> Row:
    return Parser(src, warnings if warnings is not None else {}, 0, natural, indexed).parse()


def index_letters(text: str) -> frozenset[str]:
    """Matnda `x1`, `y0`, `a11` ko'rinishida raqamlangan harflar — bular indeks (x₁), ko'paytma emas."""
    found = re.findall(r"(?<![a-z\\^_])([A-Za-zα-ωΔ])(?:[01]|11)(?!\d|[.,]\d|[a-z]{2})", text)
    return frozenset(found)


def canonical(src: str) -> str:
    """Nusxa olib qo'yilgan matematikani bir xil yozuvga keltiradi: `𝑥` → x, `′` → ', `45^∘` → 45°."""
    plain = "".join(
        unicodedata.normalize("NFKC", ch) if "\U0001d400" <= ch <= "\U0001d7ff" else ch for ch in src
    )
    plain = plain.replace("_|_", "⊥")  # aks holda `AB _|_ CD` da `_` indeks bo'lib qoladi
    return _DEGREE.sub("°", plain).translate(_PRIMES).translate(_SAME)


class Parser:
    def __init__(
        self,
        src: str,
        warnings: dict[str, None],
        depth: int = 0,
        natural: bool = False,
        indexed: frozenset[str] = frozenset(),
    ) -> None:
        self.natural = natural
        """Chat yozuvi (False — `$...$` ichidagi aniq LaTeX)."""
        self.indexed = indexed
        self.braces = 0
        """Ochilgan, lekin guruh emas, belgi sifatida yozilgan `{` lar soni (to'plam)."""
        self.src = src if depth else canonical(src)
        self.i = 0
        self.warnings = warnings
        self.depth = depth

    # ------------------------------------------------------------------ yordamchilar

    def warn(self, message: str) -> None:
        self.warnings[message] = None

    def peek(self, offset: int = 0) -> str:
        j = self.i + offset
        return self.src[j] if j < len(self.src) else ""

    def skip_spaces(self) -> None:
        while self.i < len(self.src) and self.src[self.i] in " \t\n":
            self.i += 1

    def at_command(self, name: str) -> bool:
        if not self.src.startswith("\\" + name, self.i):
            return False
        after = self.i + 1 + len(name)
        return after >= len(self.src) or not self.src[after].isalpha()

    def read_name(self) -> str:
        """`\\` dan keyin turgan buyruq nomini o'qiydi (`\\` allaqachon o'tilgan)."""
        match = _NAME.match(self.src, self.i)
        if match:
            self.i = match.end()
            return match.group(0)
        ch = self.peek()
        self.i += 1
        return ch

    def raw_group(self) -> str | None:
        """`{...}` ichidagi xom matn (ichma-ich qavslar hisobga olinadi)."""
        self.skip_spaces()
        if self.peek() != "{":
            return None
        start = self.i + 1
        level = 0
        while self.i < len(self.src):
            ch = self.src[self.i]
            if ch == "\\":
                self.i += 2
                continue
            if ch == "{":
                level += 1
            elif ch == "}":
                level -= 1
                if level == 0:
                    self.i += 1
                    return self.src[start : self.i - 1]
            self.i += 1
        self.warn("Yopilmagan qavs: {")
        return self.src[start:]

    def sub(self, text: str) -> Row:
        """Ichki matnni alohida parser bilan o'qiydi (jadval katagi, birlik)."""
        if self.depth >= MAX_DEPTH:
            self.warn("Formula juda chuqur — bir qismi chizilmadi")
            return Row()
        return Parser(text, self.warnings, self.depth + 1, self.natural, self.indexed).parse()

    # ------------------------------------------------------------------ asosiy

    def parse(self) -> Row:
        return self.row()

    def row(self, stop: str = "", until_right: bool = False) -> Row:
        items: list[Node] = []
        gaps: list[bool] = []
        gap = False
        while self.i < len(self.src):
            ch = self.src[self.i]
            if stop and ch == stop and not self.braces:
                break
            if until_right and self.at_command("right"):
                break
            if ch in " \t\n":
                gap = True
            node = self.atom(items, gap)
            if node is None:
                continue
            items.append(self.scripts(node))
            gaps.append(gap)
            gap = False
        return Row(compose(items, gaps, self.natural))

    def group(self, stop: str) -> Row:
        """Ochilgan qavsdan keyingi ichki ifoda, yopuvchi qavs bilan birga o'qiladi."""
        saved, self.braces = self.braces, 0
        body = self.row(stop=stop)
        self.braces = saved
        if self.peek() == stop:
            self.i += 1
        else:
            self.warn(f"Yopilmagan qavs: {'{' if stop == '}' else '(' if stop == ')' else '['}")
        return body

    def arg(self) -> Row:
        """Buyruq argumenti: `{...}` guruhi yoki bitta belgi/buyruq."""
        self.skip_spaces()
        if self.peek() == "{":
            self.i += 1
            return self.group("}")
        node = None
        while node is None and self.i < len(self.src) and self.peek() not in "}":
            node = self.atom([], False)
        return Row([node]) if node is not None else Row()

    def round_group(self) -> Row | None:
        """`(...)` — faqat yopilgan bo'lsa; qavslarning o'zi natijaga kirmaydi."""
        level = 0
        for j in range(self.i, len(self.src)):
            level += {"(": 1, ")": -1}.get(self.src[j], 0)
            if level == 0:
                inside = self.src[self.i + 1 : j]
                self.i = j + 1
                return self.sub(inside)
        return None

    def script_arg(self, mark: str, base: Node) -> Row:
        """Daraja yoki indeks. Son va qavs butunicha olinadi: `x^10`, `x^(n+1)`, `10^-3`, `a_12`."""
        self.skip_spaces()
        ch = self.peek()
        if ch == "(":
            save = self.i
            body = self.round_group()
            if body is not None and body.items:
                if len(body.items) == 1:  # f^(n), y^(4) — hosila tartibi: qavs ataylab yozilgan
                    return Row([Sym("(", Cls.OPEN), *body.items, Sym(")", Cls.CLOSE)])
                return body
            self.i = save
        if mark == "^" and ch == "*":
            self.i += 1
            return Row([Sym("∗")])
        pair = _INDEX_PAIR.match(self.src, self.i) if mark == "_" else None
        if pair and self.natural:  # x_1,2 — ikkala ildiz
            self.i = pair.end()
            return self.sub(pair.group())
        match = _POWER.match(self.src, self.i)
        if match:
            self.i = match.end()
            row = self.sub(match.group())
            if match.group() in "+-−":
                row.items += self.arg().items
            return row
        run = _INDEX_RUN.match(self.src, self.i)
        exponential = isinstance(base, Sym) and base.ch == "e"
        if self.natural and run and len(run.group()) > 1 and (mark == "_" or exponential):
            after = self.src[run.end() : run.end() + 1]
            if after not in ("^", "_"):
                self.i = run.end()
                if len(run.group()) > 2 and run.group().replace("'", "").isalpha():
                    return Row([Text(run.group())])  # F_ishq, x_max
                return self.sub(run.group())
        return self.arg()

    def scripts(self, base: Node) -> Node:
        sub: Row | None = None
        sup: Row | None = None
        if isinstance(base, Scripts) and base.auto:
            base, sub = base.base, base.sub
        while self.i < len(self.src):
            save = self.i
            self.skip_spaces()
            ch = self.peek()
            limits = _LIMITS.match(self.src, self.i)
            if limits:
                self.i = limits.end()
                if isinstance(base, BigOp):
                    base.limits = limits.group(1) == "limits"
            elif ch == "^" and sup is None:
                self.i += 1
                sup = self.script_arg("^", base)
            elif ch == "_" and sub is None:
                self.i += 1
                sub = self.script_arg("_", base)
            elif ch and ch in SUPERSCRIPTS and not (self.i > save and _ROOT_INDEX.match(self.src, self.i)):
                sup = Row([*(sup.items if sup else []), *self.unicode_run(SUPERSCRIPTS)])
            elif ch and ch in SUBSCRIPTS:
                sub = Row([*(sub.items if sub else []), *self.unicode_run(SUBSCRIPTS)])
            else:
                self.i = save
                break
        if sub is None and isinstance(base, BigOp) and self.natural:
            sub, sup = self.bracket_limits(base, sup)
        if sub is None and sup is None:
            return base
        return Scripts(base, sub, sup)

    def unicode_run(self, table: dict[str, str]) -> list[Node]:
        nodes: list[Node] = []
        while self.peek() and self.peek() in table:
            ch = table[self.peek()]
            nodes.append(Sym(ch, char_class(ch)))
            self.i += 1
        return nodes

    def bracket_limits(self, base: BigOp, sup: Row | None) -> tuple[Row | None, Row | None]:
        """`∫[0;1]`, `∑[n=1;∞]` — quyi va yuqori chegara; `lim x->0`, `lim(x→∞)` — intilish."""
        if base.symbol in LIMIT_WORDS:
            match = _APPROACH.match(self.src, self.i)
            if match is None:
                return None, sup
            end = match.end()
            if match["open"]:
                tail = re.compile(r"\s*[)\]]").match(self.src, end)
                if tail is None:
                    return None, sup
                end = tail.end()
            self.i = end
            to = re.sub(r"([\d∞a-z])([+\-−])$", r"\1^{\2}", match["to"])
            return Row([*self.sub(match["var"]).items, Sym("→", Cls.REL), *self.sub(to).items]), sup
        match = re.compile(r"\[([^\[\];]+);([^\[\];]+)\]").match(self.src, self.i)
        if match is None or base.word:
            return None, sup
        self.i = match.end()
        return self.sub(match[1].strip()), self.sub(match[2].strip())

    def atom(self, before: list[Node], gap: bool) -> Node | None:
        """Navbatdagi bo'lak. `before` — shu qatordagi oldingi bo'laklar, `gap` — oldida bo'shliq bormi."""
        ch = self.src[self.i]
        if ch in " \t\n~" and not (ch == "~" and self.natural):
            self.i += 1
            return None
        if ch == "{":
            self.i += 1
            if self.natural and self.peek() not in ("}", "\\", "") and "}" in self.src[self.i :]:
                self.braces += 1  # `A = {1; 2}` — to'plam, qavs yoziladi
                return Sym("{", Cls.OPEN)
            return self.group("}")
        if ch == "}":
            self.i += 1
            if self.braces:
                self.braces -= 1
                return Sym("}", Cls.CLOSE)
            return None
        if ch == "\\":
            self.i += 1
            return self.command()
        if ch in "^_":
            # Asosi yo'q daraja: `^2` — bo'sh asosga yoziladi.
            if self.i + 1 >= len(self.src):
                self.i += 1
                return None
            return Row()
        root = _ROOT_INDEX.match(self.src, self.i)
        if root:
            index = Row(self.unicode_run(SUPERSCRIPTS))
            self.i += 1
            return Sqrt(self.radicand(), index)
        if ch in "√∛∜":
            self.i += 1
            return Sqrt(self.radicand(), Row([Sym({"∛": "3", "∜": "4"}[ch])]) if ch != "√" else None)
        if ch in VULGAR:
            self.i += 1
            top, bottom = VULGAR[ch]
            return Frac(Row([Sym(d) for d in str(top)]), Row([Sym(d) for d in str(bottom)]))
        if ch in BIG_SIGNS or (ch == "Σ" and self.peek(1) in ("_", "[")):
            self.i += 1
            symbol, limits, scale = BIG_OPERATORS[BIG_SIGNS.get(ch, "sum")]
            return BigOp(symbol, limits=limits, scale=scale)
        if ch == "&":
            self.i += 1
            return None
        if self.natural and (unit := self.unit(before, gap)) is not None:
            return unit
        if ch.isascii() and ch.isalpha():
            node = self.bare_word(before, gap)
            if node is not None:
                return node
        accent = COMBINING.get(self.peek(1))
        if accent:
            self.i += 2
            body = [Sym(ch, char_class(ch))]
            if (
                ch.isupper()
                and before
                and not gap
                and isinstance(before[-1], Sym)
                and before[-1].ch.isupper()
            ):
                body.insert(0, before.pop())  # AB⃗ — belgi ikkala harf ustida
                before.append(Accent(accent, Row(body)))
                return None
            return Accent(accent, Row(body))
        node = self.typed_operator(before, gap)
        if node is not None:
            return node
        self.i += 1
        if self.natural and ch in _GREEK_NAMES:
            return self.greek(ch)
        if ch in "-–—":
            ch = "−"
        elif ch == "~":
            ch = "∼"
        elif ch == "*":
            ch = "·"
        return Sym(ch, char_class(ch), spaced=self.peek() in (" ", "\t", "~"))

    # ------------------------------------------------------------------ chat yozuvi

    def bare_word(self, before: list[Node], gap: bool) -> Node | None:
        """Teskari chiziqsiz yozilgan so'z: `sin x`, `lim`, `2pi`, `sqrt(x+1)`, `vec(AB)`, `x1`, `5 kg`."""
        match = _NAME.match(self.src, self.i)
        assert match is not None
        word = match.group()
        after = match.end()
        if word in LIMIT_WORDS and not (word == "min" and self.after_number(before)):
            self.i = after
            return BigOp(word, limits=True, word=True)
        if not self.natural:
            if word in FUNCTIONS:
                self.i = after
                return Text(word, Cls.OP)
            return None
        follows = self.src[after : after + 1]
        if word in ("sqrt", "cbrt"):
            self.i = after
            index = Row([Sym("3")]) if word == "cbrt" else None
            if follows == "[":
                self.i += 1
                index = self.group("]")
            return Sqrt(self.radicand(), index)
        if word == "root" and (indexed := re.compile(r"(\d+)(?=\s*\()").match(self.src, after)):
            self.i = indexed.end()
            self.skip_spaces()
            return Sqrt(self.radicand(), self.sub(indexed.group()))
        if word in WRAPPERS or word == "abs":
            save, self.i = self.i, after
            self.skip_spaces()
            body = self.round_group() if self.peek() == "(" else None
            if body is not None:
                if word == "abs":
                    return Row([Sym("|", Cls.OPEN), *body.items, Sym("|", Cls.CLOSE)])
                return Accent(WRAPPERS[word], body)
            self.i = save
        if (word in UNITS or word == "min") and self.after_number(before):
            self.i = after
            return Text(word)
        if word in BIG_WORDS and (follows in ("_", "[", "^") or (word == "int" and follows == " ")):
            self.i = after
            symbol, limits, scale = BIG_OPERATORS[word]
            return BigOp(symbol, limits=limits, scale=scale)
        if word in BARE_FUNCTIONS:
            self.i = after
            base = _LOG_BASE.match(self.src, after) if word == "log" else None
            if base:  # log2 8, log2(x), log2x — asosi 2
                self.i = base.end()
                return Scripts(Text(word, Cls.OP), Row([Sym(d) for d in base[1]]), auto=True)
            return Text(word, Cls.OP)
        if word in GREEK_WORDS:
            self.i = after
            return self.greek(GREEK_WORDS[word])
        if word == "const":
            self.i = after
            return Text(word)
        # `sinx`, `lny` — funksiya va o'zgaruvchi qo'shib yozilgan.
        if len(word) > 2 and word[:-1] in BARE_FUNCTIONS and word[-1] in "xyzt":
            self.i = after - 1
            return Text(word[:-1], Cls.OP)
        return self.attached_index()

    def unit(self, before: list[Node], gap: bool) -> Node | None:
        """Sondan keyingi fizik birlik: `9,8 m/s2`, `3*10^-6 C`, `(0,91 +- 0,12) m/s^2`; `[a] = m/s^2`."""
        if not (self.src[self.i].isalpha() and before):
            return None
        last = before[-1].base if isinstance(before[-1], Scripts) else before[-1]
        if not isinstance(last, Sym):
            return None
        number = last.ch.isdigit()
        measured = len(before) > 1 and isinstance(before[-2], Sym) and before[-2].ch + last.ch == "]="
        measured = measured or (last.ch == "=" and is_definition(self.src))
        if not (number or last.ch == ")" or measured):
            return None
        match = match_unit(self.src, self.i, gap=gap, sure=number)
        if match is None or (measured and not is_compound(match.group())):
            return None
        self.i = match.end()
        return unit_node(match.group())

    def greek(self, ch: str) -> Node:
        """`ε0`, `φ1`, `λ12` — yunon harfidan keyingi raqam doim indeks (π dan tashqari)."""
        digits = _GREEK_INDEX.match(self.src, self.i) if ch in _GREEK_NAMES else None
        if digits is None or self.src[self.i - 1] in "^_":
            return Sym(ch)
        self.i = digits.end()
        return Scripts(Sym(ch), Row([Sym(d) for d in digits[1]]), auto=True)

    def attached_index(self) -> Node | None:
        """`x1 = 2`, `A1B1` → x₁, A₁B₁. Shu formulada yolg'iz `x` ham bo'lsa, `x2` noaniq — yozilganidek qoladi."""
        letter = self.src[self.i]
        digits = _ATTACHED.match(self.src, self.i + 1)
        if (
            digits is None
            or letter not in self.indexed
            or self.src[max(0, self.i - 1) : self.i] in ("\\", "^", "_")
        ):
            return None
        if digits[1][0] not in "01" and digits[1] != "11":
            bare = re.search(
                rf"(?<![A-Za-z]){letter}(?![A-Za-z0-9_])|(?<=\d){letter}(?![A-Za-z0-9_])", self.src
            )
            if bare and not self.numbered(letter, digits[1]):
                self.warn(f"«{letter}{digits[1]}» noaniq: daraja bo'lsa {letter}^{digits[1]}, "
                          f"indeks bo'lsa {letter}_{digits[1]} deb yozing")  # fmt: skip
                return None
        self.i = digits.end()
        return Scripts(Sym(letter), Row([Sym(d) for d in digits[1]]), auto=True)

    def numbered(self, letter: str, digits: str) -> bool:
        """`R = R1 + R2`: shu ifodaning o'zida `R1` bor — `R2` ham indeks. `R23` hech qachon daraja emas."""
        if letter.isupper() and len(digits) == 2:
            return True
        cuts = [0, *(m.end() for m in _PIECE_END.finditer(self.src)), len(self.src)]
        start = max(cut for cut in cuts if cut <= self.i)
        end = min(cut for cut in cuts if cut > self.i)
        return re.search(rf"(?<![A-Za-z\\^_]){letter}[01](?!\d|[.,]\d)", self.src[start:end]) is not None

    @staticmethod
    def after_number(before: list[Node]) -> bool:
        last = before[-1] if before else None
        return isinstance(last, Sym) and last.ch.isdigit()

    def radicand(self) -> Row:
        """Ildiz ostidagi ifoda: `√(x+1)`, `√16`, `√x^2`, `√{...}`; qavs yozilmaydi — ustidagi chiziq yetadi."""
        self.skip_spaces()
        ch = self.peek()
        if ch == "(":
            body = self.round_group()
            if body is not None:
                return body
        number = re.compile(r"\d+(?:[.,]\d+)?").match(self.src, self.i)
        if number:
            self.i = number.end()
            return Row([Sym(d, char_class(d)) for d in number.group()])
        if ch == "{" or not self.natural:
            return self.arg()
        node = None
        while node is None and self.i < len(self.src):
            node = self.atom([], False)
        return Row([self.scripts(node)]) if node is not None else Row()

    def typed_operator(self, before: list[Node], gap: bool) -> Node | None:
        """Klaviaturada yig'ilgan amal: `>=`, `!=`, `->`, `+-`, `||`."""
        rest = self.src[self.i : self.i + 3]
        if rest.startswith("!=") and before and not gap:
            return None  # 5!=120 — faktorial
        if rest.startswith("||") and sum(isinstance(n, Sym) and n.ch == "|" for n in before) % 2:
            return None  # |a||b| — ikkita modul
        if rest.startswith("||"):
            self.i += 2
            if gap and (not self.peek() or self.peek().isspace()):
                return Sym("∥", Cls.REL)
            return Sym("‖", Cls.REL)
        for typed, symbol in OPERATORS:
            if rest.startswith(typed):
                self.i += len(typed)
                return Sym(symbol, char_class(symbol))
        return None

    # ------------------------------------------------------------------ buyruqlar

    def command(self) -> Node | None:
        if self.i >= len(self.src):
            return None
        first = self.src[self.i]
        if not first.isalpha():
            self.i += 1
            if first in SPACES:
                return Space(SPACES[first])
            if first == "\\":
                return None  # qator ko'chishi — oddiy formulada e'tiborsiz
            if first in "()[]":
                return None  # \\( ... \\), \\[ ... \\] — formula chegarasi
            if first == "|":
                return Sym("‖", Cls.REL)
            return Sym(first, char_class(first))

        name = self.read_name()

        if name in ("frac", "dfrac", "tfrac", "cfrac"):
            return Frac(self.arg(), self.arg())
        if name in ("binom", "dbinom", "tbinom"):
            top, bottom = self.arg(), self.arg()
            return Fenced("(", Row([Frac(top, bottom, bar=False)]), ")")
        if name == "sqrt":
            return self.sqrt()
        if name == "left":
            return self.fenced()
        if name == "right":
            delim = self.delimiter()
            return Sym(delim, Cls.CLOSE) if delim not in (".", "") else None
        if name in _BIG:
            delim = self.delimiter()
            return Sym(delim, char_class(delim)) if delim not in (".", "") else None
        if name == "begin":
            return self.environment()
        if name == "end":
            self.raw_group()
            return None
        if name in ("overset", "stackrel", "underset"):
            mark, base = self.arg(), self.arg()
            if name == "underset":
                if len(base.items) == 1 and isinstance(base.items[0], BigOp):
                    base.items[0].limits = True
                    return Scripts(base.items[0], mark)
                return Stack(base, under=mark)
            if len(mark.items) == 1 and isinstance(mark.items[0], Sym) and mark.items[0].ch == "→":
                return Accent("vec", base)
            return Stack(base, over=mark)
        if name in ("xrightarrow", "xleftarrow"):
            self.skip_spaces()
            under = None
            if self.peek() == "[":
                self.i += 1
                under = self.group("]")
            arrow = Sym("→" if name == "xrightarrow" else "←", Cls.REL)
            return Stack(Row([arrow]), over=self.arg(), under=under, arrow=True, cls=Cls.REL)
        if name == "substack":
            body = self.raw_group() or ""  # yig'indi ostidagi ikki qatorli shart
            return Array([[self.sub(line.strip())] for line in body.split("\\\\")], ["c"], kind="stack")
        if name == "pmod":
            return Row([Sym("(", Cls.OPEN), Text("mod", Cls.OP), *self.arg().items, Sym(")", Cls.CLOSE)])
        if name == "bmod":
            return Text("mod", Cls.OP)
        if name in _TEXT_COMMANDS or name == "operatorname":
            text = self.raw_group() or ""
            return Text(text, Cls.OP if name == "operatorname" else Cls.ORD)
        if name in _STYLE_COMMANDS:
            body = self.arg()
            letter = body.items[0] if len(body.items) == 1 else None
            if name == "mathbb" and isinstance(letter, Sym) and letter.ch in DOUBLE_STRUCK:
                return Sym(DOUBLE_STRUCK[letter.ch])
            return body
        if name in FUNCTIONS:
            return Text(name, Cls.OP)
        if name in LIMIT_WORDS:
            return BigOp(name, limits=True, word=True)
        if name in BIG_OPERATORS:
            symbol, limits, scale = BIG_OPERATORS[name]
            return BigOp(symbol, limits=limits, scale=scale)
        if name in SPACE_WORDS:
            return Space(SPACE_WORDS[name])
        if name in ("cdots", "dots", "dotsb", "dotsc", "dotsm"):
            return Sym("⋯")
        if name == "ldots":
            return Sym("…")
        if name in ACCENTS:
            return Accent(name, self.arg())
        if name in ("SI", "qty", "si", "unit", "units"):
            return self.units(name)
        if name == "not":
            return self.negated()
        if name in _IGNORED:
            return None
        if name in NAMES:
            mapped = NAMES[name]
            return Sym(mapped, char_class(mapped))
        self.warn(f"Noma'lum buyruq: \\{name}")
        return Text(name)

    def sqrt(self) -> Node:
        self.skip_spaces()
        index: Row | None = None
        if self.peek() == "[":
            self.i += 1
            index = self.row(stop="]")
            if self.peek() == "]":
                self.i += 1
        elif self.peek() == "{":
            # `\sqrt{3}{x}` — birinchi guruh son bo'lsa va undan keyin yana guruh kelsa, u — ildiz ko'rsatkichi.
            save = self.i
            raw = self.raw_group()
            after = self.i
            self.skip_spaces()
            if raw is not None and raw.strip().isdigit() and self.peek() == "{":
                index = self.sub(raw)
            else:
                self.i = save
            if index is None:
                self.i = save
            else:
                self.i = after
        return Sqrt(self.arg(), index)

    def delimiter(self) -> str:
        self.skip_spaces()
        for token in sorted(DELIMITERS, key=len, reverse=True):
            if self.src.startswith(token, self.i):
                if token.startswith("\\") and token[1:].isalpha():
                    after = self.i + len(token)
                    if after < len(self.src) and self.src[after].isalpha():
                        continue
                self.i += len(token)
                return DELIMITERS[token]
        self.warn("\\left/\\right dan keyin qavs kutilgan edi")
        return "."

    def fenced(self) -> Node:
        left = self.delimiter()
        body = self.row(until_right=True)
        right = "."
        if self.at_command("right"):
            self.i += len("\\right")
            right = self.delimiter()
        else:
            self.warn("\\left uchun \\right topilmadi")
        return Fenced(left, body, right)

    def negated(self) -> Node | None:
        self.skip_spaces()
        if self.peek() == "=":
            self.i += 1
            return Sym("≠", Cls.REL)
        if self.at_command("in"):
            self.i += 3
            return Sym("∉", Cls.REL)
        for command, symbol in (("subset", "⊄"), ("equiv", "≢"), ("parallel", "∦"), ("exists", "∄")):
            if self.at_command(command):
                self.i += len(command) + 1
                return Sym(symbol, char_class(symbol))
        self.warn("\\not dan keyingi belgi tushunilmadi")
        return None

    # ------------------------------------------------------------------ muhitlar

    def environment(self) -> Node | None:
        env = (self.raw_group() or "").strip()
        body_start = self.i
        level = 1
        pattern = re.compile(r"\\(begin|end)\s*\{[^}]*\}")
        body_end = len(self.src)
        for match in pattern.finditer(self.src, self.i):
            level += 1 if match.group(1) == "begin" else -1
            if level == 0:
                body_end = match.start()
                self.i = match.end()
                break
        else:
            self.warn(f"\\begin{{{env}}} uchun \\end topilmadi")
            self.i = len(self.src)
        return self.array(env, self.src[body_start:body_end])

    def array(self, env: str, body: str) -> Node | None:
        spec = ""
        if env in ("array", "tabular"):
            stripped = body.lstrip()
            if stripped.startswith("{"):
                inner = Parser(stripped, self.warnings, self.depth + 1)
                spec = inner.raw_group() or ""
                body = stripped[inner.i :]

        rows_raw, hlines = split_rows(body)
        rows = [[self.sub(cell.strip()) for cell in row] for row in rows_raw]
        rows = [row for row in rows if any(cell.items for cell in row)] or [[Row()]]
        columns = max(len(row) for row in rows)
        rows = [row + [Row()] * (columns - len(row)) for row in rows]
        hlines = {min(line, len(rows)) for line in hlines}

        if env in ("array", "tabular"):
            align, vlines = parse_spec(spec)
            align = (align + ["c"] * columns)[:columns]
            # Faqat tik chiziqli `cc|c` — kengaytirilgan matritsa; gorizontal chizig'i ham bo'lsa — jadval.
            kind = "table" if env == "tabular" or hlines else "matrix"
            return Array(rows, align, kind=kind, vlines=vlines, hlines=hlines)
        if env in ("cases", "system", "rcases"):
            left, right = ENV_FENCES[env]
            return Array(rows, ["l"] * columns, kind="cases", left=left, right=right)
        if env in ("aligned", "align", "align*", "split", "gathered", "eqnarray", "alignat"):
            align = ["r" if i % 2 == 0 else "l" for i in range(columns)]
            if env == "gathered":
                align = ["c"] * columns
            return Array(rows, align, kind="aligned")
        left, right = ENV_FENCES.get(env, (".", "."))
        if env not in ENV_FENCES and env not in ("smallmatrix",):
            self.warn(f"Noma'lum muhit: {env} — matritsa sifatida chizildi")
        return Array(rows, ["c"] * columns, kind="matrix", left=left, right=right)

    # ------------------------------------------------------------------ birliklar

    def units(self, name: str) -> Node:
        if name in ("si", "unit", "units"):
            return unit_row(self.raw_group() or "", self)
        number = self.raw_group() or ""
        unit = self.raw_group() or ""
        return Row([*self.sub(number).items, Space(4 / 18), unit_row(unit, self)])


def split_rows(body: str) -> tuple[list[list[str]], set[int]]:
    """Muhit tanasini qator (`\\\\`) va kataklarga (`&`) bo'ladi; `\\hline` joylarini qaytaradi."""
    rows: list[list[str]] = [[""]]
    hlines: set[int] = set()
    braces = 0
    envs = 0
    i = 0
    while i < len(body):
        if body.startswith("\\begin", i):
            envs += 1
        elif body.startswith("\\end", i):
            envs -= 1
        if braces == 0 and envs == 0:
            if body.startswith("\\\\", i):
                rows.append([""])
                i += 2
                continue
            if body.startswith("\\hline", i) or body.startswith("\\midrule", i):
                hlines.add(len(rows) - 1 if rows[-1] != [""] else len(rows) - 1)
                i += 6 if body.startswith("\\hline", i) else 8
                continue
            if body.startswith("\\toprule", i) or body.startswith("\\bottomrule", i):
                hlines.add(len(rows) - 1)
                i += 8 if body.startswith("\\toprule", i) else 11
                continue
            if body[i] == "&":
                rows[-1].append("")
                i += 1
                continue
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            rows[-1][-1] += body[i : i + 2]
            i += 2
            continue
        if ch == "{":
            braces += 1
        elif ch == "}":
            braces -= 1
        rows[-1][-1] += ch
        i += 1
    # Oxirgi bo'sh qator (`\\` bilan tugagan) — tashlanadi, lekin undan keyingi \hline pastki chegara.
    while len(rows) > 1 and all(not cell.strip() for cell in rows[-1]):
        rows.pop()
    return rows, hlines


def parse_spec(spec: str) -> tuple[list[str], set[int]]:
    align: list[str] = []
    vlines: set[int] = set()
    i = 0
    spec = spec.replace(" ", "")
    while i < len(spec):
        ch = spec[i]
        if ch == "|":
            vlines.add(len(align))
        elif ch in "lcr":
            align.append(ch)
        elif ch in "pmb" and i + 1 < len(spec) and spec[i + 1] == "{":
            align.append("l")
            close = spec.find("}", i)
            i = close if close != -1 else len(spec)
        i += 1
    return align, vlines


def unit_row(unit: str, parser: Parser) -> Node:
    """Fizik birlik: `m/s^2` → m kasr s²; `kg.m` → kg·m. Birlik tik yoziladi."""
    text = unit.strip().replace("~", ".").replace("*", ".")
    text = re.sub(r"\\(per)\b", "/", text)
    if "/" in text:
        num, _, den = text.partition("/")
        num_row = _unit_part(num, parser) if num.strip() else Row([Sym("1")])
        return Frac(num_row, _unit_part(den, parser))
    return _unit_part(text, parser)


def _unit_part(text: str, parser: Parser) -> Row:
    return parser.sub(re.sub(r"(?<!\\)\.", r"\\cdot ", text.strip()))
