"""LaTeX formulani daraxtga (AST) aylantiradi.

Maktab va fanlarda ishlatiladigan qism qo'llanadi: kasr, ildiz, daraja/indeks,
limit, integral, yig'indi, matritsa, sistema, jadval, qavslar (\\left/\\right),
ustki belgilar, funksiyalar, fizik birliklar (\\SI). Xato yozilgan joyda parser
to'xtamaydi — tushunganini chizadi va ogohlantirish qoldiradi.
"""

from __future__ import annotations

import re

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
    Sym,
    Text,
)
from daftar.engine.math.tables import (
    ACCENTS,
    BIG_OPERATORS,
    DELIMITERS,
    ENV_FENCES,
    FUNCTIONS,
    LIMIT_WORDS,
    NAMES,
    SPACE_WORDS,
    SPACES,
    SUBSCRIPTS,
    SUPERSCRIPTS,
    char_class,
)

MAX_DEPTH = 24
_NAME = re.compile(r"[a-zA-Z]+")
_IGNORED = frozenset(
    [
        "displaystyle",
        "textstyle",
        "scriptstyle",
        "limits",
        "nolimits",
        "hline",
        "left.",
        "mathstrut",
        "strut",
        "nonumber",
        "notag",
        "label",
    ]
)
_STYLE_COMMANDS = frozenset(
    ["mathbf", "boldsymbol", "bm", "mathit", "mathbb", "mathcal", "mathsf", "mathfrak", "mathscr"]
)
_TEXT_COMMANDS = frozenset(["text", "mathrm", "textrm", "mbox", "textit", "textbf", "textup"])
_BIG = frozenset(
    ["big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr", "biggl", "biggr", "Biggl", "Biggr"]
)


def parse(src: str, warnings: dict[str, None] | None = None) -> Row:
    return Parser(src, warnings if warnings is not None else {}).parse()


class Parser:
    def __init__(self, src: str, warnings: dict[str, None], depth: int = 0) -> None:
        self.src = src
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
        return Parser(text, self.warnings, self.depth + 1).parse()

    # ------------------------------------------------------------------ asosiy

    def parse(self) -> Row:
        return self.row()

    def row(self, stop: str = "", until_right: bool = False) -> Row:
        items: list[Node] = []
        while self.i < len(self.src):
            ch = self.src[self.i]
            if stop and ch == stop:
                break
            if until_right and self.at_command("right"):
                break
            node = self.atom()
            if node is None:
                continue
            items.append(self.scripts(node))
        return Row(items)

    def arg(self) -> Row:
        """Buyruq argumenti: `{...}` guruhi yoki bitta belgi/buyruq."""
        self.skip_spaces()
        if self.peek() == "{":
            self.i += 1
            group = self.row(stop="}")
            if self.peek() == "}":
                self.i += 1
            else:
                self.warn("Yopilmagan qavs: {")
            return group
        node = None
        while node is None and self.i < len(self.src) and self.peek() not in "}":
            node = self.atom()
        return Row([node]) if node is not None else Row()

    def script_arg(self) -> Row:
        return self.arg()

    def scripts(self, base: Node) -> Node:
        sub: Row | None = None
        sup: Row | None = None
        while self.i < len(self.src):
            save = self.i
            self.skip_spaces()
            ch = self.peek()
            if ch == "^" and sup is None:
                self.i += 1
                sup = self.script_arg()
            elif ch == "_" and sub is None:
                self.i += 1
                sub = self.script_arg()
            elif ch in SUPERSCRIPTS:
                digits = ""
                while self.peek() in SUPERSCRIPTS and self.peek():
                    digits += SUPERSCRIPTS[self.peek()]
                    self.i += 1
                sup = Row([*(sup.items if sup else []), *(Sym(d, char_class(d)) for d in digits)])
            elif ch in SUBSCRIPTS:
                digits = ""
                while self.peek() in SUBSCRIPTS and self.peek():
                    digits += SUBSCRIPTS[self.peek()]
                    self.i += 1
                sub = Row([*(sub.items if sub else []), *(Sym(d) for d in digits)])
            else:
                self.i = save
                break
        if sub is None and sup is None:
            return base
        return Scripts(base, sub, sup)

    def atom(self) -> Node | None:
        ch = self.src[self.i]
        if ch in " \t\n~":
            self.i += 1
            return None
        if ch == "{":
            self.i += 1
            group = self.row(stop="}")
            if self.peek() == "}":
                self.i += 1
            return group
        if ch == "}":
            self.i += 1
            return None
        if ch == "\\":
            self.i += 1
            return self.command()
        if ch in "^_":
            # Asosi yo'q daraja: `^2` — bo'sh asosga yoziladi.
            return Row()
        if ch == "√":
            self.i += 1
            return Sqrt(self.arg())
        if ch == "&":
            self.i += 1
            return None
        if ch.isascii() and ch.isalpha():
            # `sin x`, `lim_{x→0}` — backslashsiz yozilgan funksiya nomlari ham taniladi.
            match = _NAME.match(self.src, self.i)
            word = match.group(0) if match else ch
            if word in FUNCTIONS:
                self.i += len(word)
                return Text(word, Cls.OP)
            if word in LIMIT_WORDS:
                self.i += len(word)
                return BigOp(word, limits=True, word=True)
        self.i += 1
        if ch == "-":
            ch = "−"
        elif ch == "*":
            ch = "·"
        return Sym(ch, char_class(ch), spaced=self.peek() in (" ", "\t", "~"))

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
            if first in "{}":
                return Sym(first, char_class(first))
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
        if name in _TEXT_COMMANDS or name == "operatorname":
            text = self.raw_group() or ""
            return Text(text, Cls.OP if name == "operatorname" else Cls.ORD)
        if name in _STYLE_COMMANDS:
            return self.arg()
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
            return Row([Sym("·"), Space(1 / 18), Sym("·"), Space(1 / 18), Sym("·")])
        if name == "ldots":
            return Text("...")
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
            kind = "table" if env == "tabular" or vlines or hlines else "matrix"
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
