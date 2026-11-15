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
    "cup": "∪", "cap": "∩", "oplus": "⊕", "otimes": "⊗", "land": "∧", "lor": "∨", "setminus": "\\",
    # munosabatlar
    "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "ne": "≠", "neq": "≠", "approx": "≈",
    "equiv": "≡", "sim": "∼", "propto": "∝", "in": "∈", "notin": "∉", "subset": "⊂",
    "subseteq": "⊆", "supset": "⊃", "perp": "⊥", "parallel": "∥", "lt": "<", "gt": ">",
    "to": "→", "rightarrow": "→", "longrightarrow": "→", "leftarrow": "←", "leftrightarrow": "↔",
    "Rightarrow": "⇒", "implies": "⇒", "Leftrightarrow": "⇔", "iff": "⇔", "uparrow": "↑",
    "downarrow": "↓", "mid": "|", "colon": ":",
    # boshqa belgilar
    "infty": "∞", "partial": "∂", "nabla": "∇", "emptyset": "∅", "varnothing": "∅", "angle": "∠",
    "deg": "°", "degree": "°", "circ": "°", "triangle": "∆", "bigtriangleup": "∆",
    "because": "∵", "therefore": "∴", "neg": "¬", "lnot": "¬", "vert": "|", "percent": "%",
    "lbrace": "{", "rbrace": "}", "langle": "⟨", "rangle": "⟩", "prime": "'", "ell": "l",
}  # fmt: skip

BIN = frozenset("+-−±∓×·÷∗∪∩⊕⊗∧∨\\")
REL = frozenset("=<>≤≥≠≈≡∼∝∈∉⊂⊆⊃⊥∥→←↔⇒⇔↑↓:|")
OPEN = frozenset("([{⟨")
CLOSE = frozenset(")]}⟩")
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

LIMIT_WORDS = frozenset(["lim", "max", "min", "sup", "inf", "liminf", "limsup"])
"""Chegarasi ostiga yoziladigan so'z-operatorlar."""

BIG_OPERATORS: dict[str, tuple[str, bool, float]] = {
    # nom: (belgi, chegaralar ostida/ustidami, kattalik)
    "sum": ("∑", True, 1.45),
    "prod": ("∏", True, 1.45),
    "bigcup": ("∪", True, 1.35),
    "bigcap": ("∩", True, 1.35),
    "int": ("∫", False, 1.6),
    "iint": ("∬", False, 1.6),
    "oint": ("∫", False, 1.6),
}

SPACES = {",": 3 / 18, ":": 4 / 18, ";": 5 / 18, "!": -3 / 18, " ": 0.3}
SPACE_WORDS = {"quad": 1.0, "qquad": 2.0, "enspace": 0.5, "thinspace": 3 / 18, "medspace": 4 / 18}

ACCENTS = frozenset(
    [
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

SUPERSCRIPTS = {"⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5", "⁶": "6", "⁷": "7",
                "⁸": "8", "⁹": "9", "⁺": "+", "⁻": "-", "ⁿ": "n"}  # fmt: skip
SUBSCRIPTS = {"₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4", "₅": "5", "₆": "6", "₇": "7",
              "₈": "8", "₉": "9"}  # fmt: skip
