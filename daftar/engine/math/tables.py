"""LaTeX buyruqlari va belgilar jadvallari."""

from __future__ import annotations

from daftar.engine.math.nodes import Cls

NAMES: dict[str, str] = {
    # yunon harflari
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε",
    "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "θ", "iota": "ι", "kappa": "κ",
    "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ", "pi": "π", "rho": "ρ", "varrho": "ρ",
    "sigma": "σ", "varsigma": "σ", "tau": "τ", "upsilon": "υ", "phi": "φ", "varphi": "φ",
    "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Pi": "Π", "Sigma": "Σ",
    "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
    # amallar
    "times": "×", "cdot": "·", "div": "÷", "pm": "±", "mp": "∓", "ast": "∗", "star": "∗",
    "cup": "∪", "cap": "∩", "oplus": "⊕", "otimes": "⊗", "land": "∧", "lor": "∨", "setminus": "∖",
    # munosabatlar
    "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "ne": "≠", "neq": "≠", "approx": "≈",
    "equiv": "≡", "sim": "∼", "propto": "∝", "in": "∈", "notin": "∉", "subset": "⊂",
    "subseteq": "⊆", "supset": "⊃", "perp": "⊥", "parallel": "∥", "lt": "<", "gt": ">",
    "to": "→", "rightarrow": "→", "longrightarrow": "→", "leftarrow": "←", "leftrightarrow": "↔",
    "Rightarrow": "⇒", "implies": "⇒", "Leftrightarrow": "⇔", "iff": "⇔", "uparrow": "↑",
    "downarrow": "↓", "mid": "|", "colon": ":",
    # boshqa belgilar
    "infty": "∞", "partial": "∂", "nabla": "∇", "emptyset": "∅", "varnothing": "∅", "angle": "∠",
    "deg": "°", "degree": "°", "circ": "∘", "triangle": "∆", "bigtriangleup": "∆",
    "because": "∵", "therefore": "∴", "neg": "¬", "lnot": "¬", "vert": "|", "percent": "%",
    "lbrace": "{", "rbrace": "}", "langle": "⟨", "rangle": "⟩", "prime": "'", "ell": "ℓ",
    "Xi": "Ξ", "Upsilon": "Υ", "hbar": "ℏ", "square": "□", "Box": "□", "dagger": "†",
    "forall": "∀", "exists": "∃", "nexists": "∄", "wedge": "∧", "vee": "∨", "bullet": "·",
    "odot": "⊙", "smallsetminus": "∖", "backslash": "∖", "cong": "≅", "simeq": "≃", "nequiv": "≢",
    "ll": "≪", "gg": "≫", "leqslant": "≤", "geqslant": "≥", "supseteq": "⊇", "nsubseteq": "⊄",
    "ni": "∋", "nparallel": "∦", "mapsto": "↦", "longmapsto": "↦", "gets": "←",
    "longleftarrow": "←", "Leftarrow": "⇐", "impliedby": "⇐", "Longrightarrow": "⇒",
    "longleftrightarrow": "↔", "Longleftrightarrow": "⇔", "measuredangle": "∡",
    "sphericalangle": "∡", "vdots": "⋮", "ddots": "⋱", "lfloor": "⌊", "rfloor": "⌋",
    "lceil": "⌈", "rceil": "⌉", "lvert": "|", "rvert": "|", "Vert": "‖", "lVert": "‖", "rVert": "‖",
    "R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ",
}  # fmt: skip

DOUBLE_STRUCK = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ", "P": "ℙ"}
"""`\\mathbb{R}` — sonli to'plamlar."""

BIN = frozenset("+-−±∓×·÷∗∪∩⊕⊗⊙∧∨∖∘")
REL = frozenset("=<>≤≥≠≈≡≢≅≃≪≫∼∝∈∉∋⊂⊄⊆⊃⊇⊥∥∦→←↔↦⇒⇐⇔↑↓:|")
OPEN = frozenset("([{⟨⌊⌈")
CLOSE = frozenset(")]}⟩⌋⌉")
PUNCT = frozenset(",;")


def char_class(ch: str) -> Cls:
    if ch in BIN:
        return Cls.BIN
    if ch in REL:
        return Cls.REL
    if ch in OPEN:
        return Cls.OPEN
    if ch in CLOSE:
        return Cls.CLOSE
    if ch in PUNCT:
        return Cls.PUNCT
    return Cls.ORD


FUNCTIONS = frozenset(
    [
        "sin",
        "cos",
        "tan",
        "tg",
        "cot",
        "ctg",
        "sec",
        "csc",
        "cosec",
        "arcsin",
        "arccos",
        "arctan",
        "arctg",
        "arccot",
        "arcctg",
        "sinh",
        "cosh",
        "tanh",
        "coth",
        "sh",
        "ch",
        "th",
        "cth",
        "log",
        "ln",
        "lg",
        "exp",
        "det",
        "dim",
        "ker",
        "gcd",
        "lcm",
        "sgn",
        "arg",
        "rank",
        "Re",
        "Im",
        "deg",
        "hom",
        "Pr",
    ]
)
"""Tik yoziladigan funksiya nomlari (o'zbek maktabidagi tg/ctg bilan)."""

BARE_FUNCTIONS = FUNCTIONS | {
    "rot", "div", "grad", "mod", "sign", "arsh", "arch", "arth", "EKUB", "EKUK", "UBT",
}  # fmt: skip
"""Teskari chiziqsiz yozilganda ham taniladigan nomlar (`div` — divergensiya, `\\div` esa — ÷)."""

LIMIT_WORDS = frozenset(["lim", "max", "min", "sup", "inf", "liminf", "limsup"])
"""Chegarasi ostiga yoziladigan so'z-operatorlar."""

BIG_OPERATORS: dict[str, tuple[str, bool, float]] = {
    # nom: (belgi, chegaralar ostida/ustidami, kattalik)
    "sum": ("∑", True, 1.45),
    "prod": ("∏", True, 1.45),
    "bigcup": ("∪", True, 1.35),
    "bigcap": ("∩", True, 1.35),
    "int": ("∫", False, 1.4),
    "iint": ("∬", False, 1.4),
    "iiint": ("∭", False, 1.4),
    "oint": ("∮", False, 1.4),
}
BIG_SIGNS = {
    "∑": "sum", "∏": "prod", "∫": "int", "∬": "iint", "∭": "iiint", "∮": "oint", "⋃": "bigcup", "⋂": "bigcap",
}  # fmt: skip
"""Tayyor belgi sifatida yuborilgan katta operatorlar."""
BIG_WORDS = frozenset(["int", "sum", "prod"])
"""Teskari chiziqsiz: `int_0^1`, `sum_(n=1)^oo`."""

GREEK_WORDS = {
    "alpha": "α", "alfa": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "theta": "θ",
    "lambda": "λ", "mu": "μ", "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ", "phi": "φ", "fi": "φ",
    "psi": "ψ", "omega": "ω", "Delta": "Δ", "Omega": "Ω", "Phi": "Φ", "Psi": "Ψ", "oo": "∞", "infty": "∞",
}  # fmt: skip
"""Formula ichida so'z bilan yozilgan yunon harflari; `oo` — cheksizlik."""

OPERATORS = (
    ("<=>", "⇔"), ("<->", "↔"), ("=/=", "≠"), ("+/-", "±"), ("-->", "→"), ("==>", "⇒"), ("_|_", "⊥"), ("...", "…"),
    ("=>", "⇒"), ("->", "→"), ("<=", "≤"), ("=<", "≤"), (">=", "≥"), ("!=", "≠"), ("~=", "≈"), ("+-", "±"),
)  # fmt: skip
"""Klaviaturada yig'iladigan amallar → qo'lda yoziladigan belgi (uzuni oldin tekshiriladi)."""

VULGAR = {
    "½": (1, 2), "⅓": (1, 3), "⅔": (2, 3), "¼": (1, 4), "¾": (3, 4), "⅕": (1, 5), "⅖": (2, 5), "⅗": (3, 5),
    "⅘": (4, 5), "⅙": (1, 6), "⅚": (5, 6), "⅐": (1, 7), "⅛": (1, 8), "⅜": (3, 8), "⅝": (5, 8), "⅞": (7, 8),
    "⅑": (1, 9), "⅒": (1, 10),
}  # fmt: skip
COMBINING = {
    "\u20d7": "vec", "\u20d1": "vec", "\u0304": "bar", "\u0305": "bar", "\u0302": "hat",
    "\u0303": "tilde", "\u0307": "dot", "\u0308": "ddot", "\u0332": "underline",
}  # fmt: skip
"""Harf ustiga qo'shiladigan Unicode belgilar: a⃗, x̄."""
WRAPPERS = {"vec": "vec", "vektor": "vec", "bar": "bar", "hat": "widehat", "arc": "arc", "yoy": "arc"}
"""`vec(AB)`, `bar(x)`, `yoy(AB)` — qavs ichidagisining ustiga belgi."""

UNITS = frozenset(
    ["km", "sm", "cm", "mm", "dm", "kg", "mg", "kPa", "Pa", "Hz", "kHz", "MHz", "kJ", "MJ", "kW", "MW", "Vt", "kVt",
     "Om", "mol", "min", "rad", "ml", "mkm", "nm", "kN", "eV", "Kl", "mA", "kV", "Tl", "ga", "kal", "kkal"]
)  # fmt: skip
"""Sondan keyin kelsa — ko'paytma emas, birlik (yaxlit yoziladi)."""
RATE_TOP = UNITS | frozenset(["m", "g", "t", "N", "J", "W", "V", "A", "K", "C", "l", "s"])
RATE_BOTTOM = frozenset(
    [
        "s",
        "soat",
        "min",
        "h",
        "m",
        "sm",
        "cm",
        "km",
        "kg",
        "g",
        "l",
        "mol",
        "K",
        "A",
        "N",
        "J",
        "C",
        "kun",
        "Kl",
        "V",
    ]
)
"""`20 m/s`, `1000 kg/m^3` — kasr emas, birlik: chatda qanday yozilsa, shunday."""

SPACES = {",": 3 / 18, ":": 4 / 18, ";": 5 / 18, "!": -3 / 18, " ": 0.3}
SPACE_WORDS = {"quad": 1.0, "qquad": 2.0, "enspace": 0.5, "thinspace": 3 / 18, "medspace": 4 / 18}

ACCENTS = frozenset(
    [
        "arc",
        "overparen",
        "wideparen",
        "overleftarrow",
        "boxed",
        "fbox",
        "cancel",
        "bcancel",
        "check",
        "overbrace",
        "underbrace",
        "overline",
        "bar",
        "vec",
        "overrightarrow",
        "hat",
        "widehat",
        "tilde",
        "widetilde",
        "dot",
        "ddot",
        "underline",
    ]
)

ENV_FENCES: dict[str, tuple[str, str]] = {
    "matrix": (".", "."),
    "pmatrix": ("(", ")"),
    "bmatrix": ("[", "]"),
    "Bmatrix": ("{", "}"),
    "vmatrix": ("|", "|"),
    "Vmatrix": ("‖", "‖"),
    "cases": ("{", "."),
    "system": ("{", "."),
    "rcases": (".", "}"),
}

DELIMITERS = {
    "(": "(", ")": ")", "[": "[", "]": "]", "|": "|", "/": "/", ".": ".",
    "\\{": "{", "\\}": "}", "\\|": "‖", "\\lbrace": "{", "\\rbrace": "}",
    "\\langle": "⟨", "\\rangle": "⟩", "<": "⟨", ">": "⟩", "\\vert": "|", "\\Vert": "‖",
    "\\lvert": "|", "\\rvert": "|", "\\lfloor": "⌊", "\\rfloor": "⌋", "\\lceil": "⌈", "\\rceil": "⌉",
}  # fmt: skip

SUPERSCRIPTS = {
    **dict(zip("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789", strict=True)),
    "⁺": "+", "⁻": "−", "⁼": "=", "⁽": "(", "⁾": ")", "ⁿ": "n", "ⁱ": "i", "ˣ": "x", "ʸ": "y", "ᵃ": "a", "ᵇ": "b",
    "ᶜ": "c", "ᵈ": "d", "ᵉ": "e", "ᵏ": "k", "ᵐ": "m", "ᵖ": "p", "ᵗ": "t", "ᵀ": "T",
}  # fmt: skip
SUBSCRIPTS = {
    **dict(zip("₀₁₂₃₄₅₆₇₈₉", "0123456789", strict=True)),
    "₊": "+", "₋": "−", "₌": "=", "₍": "(", "₎": ")", "ₐ": "a", "ₑ": "e", "ₒ": "o", "ₓ": "x", "ₕ": "h", "ₖ": "k",
    "ₗ": "l", "ₘ": "m", "ₙ": "n", "ₚ": "p", "ₛ": "s", "ₜ": "t", "ᵢ": "i", "ⱼ": "j", "ᵣ": "r", "ᵤ": "u", "ᵥ": "v",
}  # fmt: skip
