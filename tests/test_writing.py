"""Chatda yozilgani daftarda ham xuddi shu ma'noda chiqadi: yozuv → formula daraxti (chiziqli ko'rinishda).

`⟦…⟧` — formula bo'lib chizilgan joy, `[a÷b]` — kasr, `_[…]` — indeks, `^[…]` — daraja, `‹…›` — so'z.
"""

from __future__ import annotations

import pytest

from daftar.engine import NotebookStyle, Paper, render_notebook
from daftar.engine.layout import Kind
from daftar.engine.math import index_letters, math_spans, parse
from daftar.engine.math.nodes import (
    Accent,
    Array,
    BigOp,
    Fenced,
    Frac,
    Row,
    Scripts,
    Space,
    Sqrt,
    Stack,
    Sym,
    Text,
    Unit,
)
from daftar.engine.render import layout_for
from daftar.engine.shapes import parse_shape
from daftar.notebook.cheatsheet import SHEETS, sheet_png, style_of
from daftar.notebook.subjects import writes_math


def lin(node) -> str:
    match node:
        case Row():
            return "".join(lin(n) for n in node.items)
        case Sym():
            return node.ch
        case Text():
            return f"‹{node.text}›"
        case Unit():
            return f"«{lin(node.body)}»"
        case Space():
            return " "
        case Frac():
            return f"[{lin(node.num)}÷{lin(node.den)}]"
        case Sqrt():
            return f"√{lin(node.index) if node.index else ''}[{lin(node.body)}]"
        case Scripts():
            return (
                lin(node.base)
                + (f"_[{lin(node.sub)}]" if node.sub else "")
                + (f"^[{lin(node.sup)}]" if node.sup else "")
            )
        case BigOp():
            return f"‹{node.symbol}›"
        case Accent():
            return f"{node.kind}[{lin(node.body)}]"
        case Fenced():
            return node.left + lin(node.body) + node.right
        case Array():
            return (
                f"{node.left}" + "; ".join(" ".join(lin(c) for c in r) for r in node.rows) + f"{node.right}"
            )
        case Stack():
            return f"stack[{lin(node.base)}|{lin(node.over) if node.over else ''}|{lin(node.under) if node.under else ''}]"
    return repr(node)


def shown(text, natural=True, equations=False):
    w = {}
    ix = index_letters(text) if natural else frozenset()
    out = []
    p = 0
    for a, b, src in math_spans(text, natural, ix, equations=equations):
        out.append(text[p:a])
        out.append("⟦" + lin(parse(src, w, natural and type(src) is str, ix)) + "⟧")
        p = b
    return "".join(out) + text[p:], list(w)


MATHS = [
    ("1/2 + 3/4 = 5/4", "⟦[1÷2]+[3÷4]=[5÷4]⟧"),
    ("(x+1)/(x-2) = 3", "⟦[x+1÷x−2]=3⟧"),
    ("x^10 + a_12 = 7", "⟦x^[10]+a_[12]=7⟧"),
    ("x^(n+1) - 2^(-x)", "⟦x^[n+1]−2^[−x]⟧"),
    ("sqrt(x+1) + √(x^2+1) = 2", "⟦√[x+1]+√[x^[2]+1]=2⟧"),
    ("√16 = 4, ∛27 = 3", "⟦√[16]=4,√3[27]=3⟧"),
    ("x >= 5, y <= 3, a != b", "⟦x≥5,y≤3,a≠b⟧"),
    ("x1 = 2, x2 = 3", "⟦x_[1]=2,x_[2]=3⟧"),
    ("x₁ = 2, xₙ = 3, aᵢⱼ", "⟦x_[1]=2,x_[n]=3,a_[ij]⟧"),
    ("lim x->0 (sin x)/x = 1", "⟦‹lim›_[x→0][‹sin›x÷x]=1⟧"),
    ("lim_{x \\to 0} \\frac{\\sin x}{x} = 1", "⟦‹lim›_[x→0][‹sin›x÷x]=1⟧"),
    ("∫ x^2 dx = x^3/3 + C", "⟦‹∫›x^[2] dx=[x^[3]÷3]+C⟧"),
    ("∫_0^1 x^2 dx = 1/3", "⟦‹∫›_[0]^[1]x^[2] dx=[1÷3]⟧"),
    ("∑_{n=1}^{∞} 1/n^2", "⟦‹∑›_[n=1]^[∞][1÷n^[2]]⟧"),
    ("f'(x) = 2x, f''(x) = 2", "⟦f'(x)=2x,f''(x)=2⟧"),
    ("y = |x - 3| + 2", "⟦y=|x−3|+2⟧"),
    ("5x – 3 = 12", "⟦5x−3=12⟧"),
    ("2 * 3 = 6, 8 : 2 = 4, 7 · 8 = 56", "⟦2·3=6,8⟧ : 2 = 4, 7 · 8 = 56"),
    ("sin^2 x + cos^2 x = 1", "⟦‹sin›^[2]x+‹cos›^[2]x=1⟧"),
    ("log_2 8 = 3, lg 100 = 2, ln e = 1", "⟦‹log›_[2]8=3,‹lg›100=2,‹ln›e=1⟧"),
    ("sin(2x) = 2sin(x)cos(x)", "⟦‹sin›(2x)=2‹sin›(x)‹cos›(x)⟧"),
    ("∠ABC = 90°, AB ⊥ BC, AB ∥ CD", "⟦∠ABC=90°,AB⊥BC,AB∥CD⟧"),
    ("△ABC ~ △A₁B₁C₁", "⟦∆ABC∼∆A_[1]B_[1]C_[1]⟧"),
    ("A = {1, 2, 3}, B = {x | x > 0}", "⟦A={1,2,3},B={x|x>0}⟧"),
    ("x ∈ (-∞; 5] ∪ [7; +∞)", "⟦x∈(−∞;5]∪[7;+∞)⟧"),
    ("∀x ∈ ℝ ∃y : x + y = 0", "⟦∀x∈ℝ ∃y⟧ : x + y = 0"),
    ("½ + ¼ = ¾", "⟦[1÷2]+[1÷4]=[3÷4]⟧"),
    ("3½ - 1¼", "⟦3[1÷2]−1[1÷4]⟧"),
    ("α + β = π/2", "⟦α+β=[π÷2]⟧"),
    ("a⃗ = (3; -2), |a⃗| = √13", "⟦vec[a]=(3;−2),|vec[a]|=√[13]⟧"),
    ("\\vec{a} \\cdot \\vec{b} = |a||b|\\cos\\varphi", "⟦vec[a]·vec[b]=|a||b|‹cos›φ⟧"),
    ("(a + b)^2 = a^2 + 2ab + b^2", "⟦(a+b)^[2]=a^[2]+2ab+b^[2]⟧"),
    ("D = b^2 - 4ac", "⟦D=b^[2]−4ac⟧"),
    ("x = (-b ± √D)/(2a)", "⟦x=[−b±√[D]÷2a]⟧"),
    ("A = (1 2 3; 4 5 6; 7 8 9)", "⟦A=(1 2 3; 4 5 6; 7 8 9)⟧"),
    ("|1 2; 3 4| = 4 - 6 = -2", "⟦|1 2; 3 4|=4−6=−2⟧"),
    ("(1 2 | 5; 3 4 | 6)", "⟦(1 2 5; 3 4 6)⟧"),
    ("int_0^1 x^2 dx, ∫[0;π] sin x dx", "⟦‹∫›_[0]^[1]x^[2] dx,‹∫›_[0]^[π]‹sin›x dx⟧"),
    ("sum_(n=1)^oo 1/n^2 = pi^2/6", "⟦‹∑›_[n=1]^[∞][1÷n^[2]]=[π^[2]÷6]⟧"),
    ("∑[k=1;n] k = n(n+1)/2", "⟦‹∑›_[k=1]^[n]k=[n(n+1)÷2]⟧"),
    ("lim(n->oo) (1 + 1/n)^n = e", "⟦‹lim›_[n→∞](1+[1÷n])^[n]=e⟧"),
    ("lim x->0+ 1/x = +oo", "⟦‹lim›_[x→0^[+]][1÷x]=+∞⟧"),
    ("F(x)|_0^1 = F(1) - F(0)", "⟦F(x)|_[0]^[1]=F(1)−F(0)⟧"),
    ("f'(x) = lim h->0 (f(x+h) - f(x))/h", "⟦f'(x)=‹lim›_[h→0][f(x+h)−f(x)÷h]⟧"),
    ("y'' + 2y' + y = 0, y^(4), f^(n)(x)", "⟦y''+2y'+y=0,y^[(4)],f^[(n)](x)⟧"),
    ("dy/dx = 2x, ∂z/∂x = 2xy", "⟦[dy÷dx]=2x,[∂z÷∂x]=2xy⟧"),
    ("a) x^2 = 4 b) 2x = 6", "a) ⟦x^[2]=4⟧ b) 2x = 6"),
    ("Javob: x1 = 2, x2 = 3; S = 15 sm^2", "Javob: ⟦x_[1]=2,x_[2]=3;S=15 ‹sm›^[2]⟧"),
    ("v = 72 km/soat = 20 m/s, p = 1000 kg/m^3", "v = 72 km/soat ⟦=20 ‹m/s›,p=1000 ‹kg/m›^[3]⟧"),
    ("E = mv^2/2 = 1/2mv^2, F_ishq = μmg", "⟦E=[mv^[2]÷2]=[1÷2]mv^[2],F_[‹ishq›]=μmg⟧"),
    ("C_n^k = n!/(k!(n-k)!), 5! = 120, 5!=120", "⟦C_[n]^[k]=[n!÷k!(n−k)!],5!=120,5!=120⟧"),
    ("sin(π/6) = 1/2, sin30° = 0,5, tg45^0 = 1", "⟦‹sin›([π÷6])=[1÷2],‹sin›30°=0,5,‹tg›45^[0]=1⟧"),
    ("log2 8 = 3, log_3(9) = 2, log2(x+1) > 0", "⟦‹log›_[2]8=3,‹log›_[3](9)=2,‹log›_[2](x+1)>0⟧"),
    ("z = 3 + 4i, |z| = √(3^2 + 4^2) = 5", "⟦z=3+4i,|z|=√[3^[2]+4^[2]]=5⟧"),
    ("vec(AB) = (x2 - x1; y2 - y1)", "⟦vec[AB]=(x_[2]−x_[1];y_[2]−y_[1])⟧"),
    ("|vec(a)| = √(a_x^2 + a_y^2)", "⟦|vec[a]|=√[a_[x]^[2]+a_[y]^[2]]⟧"),
    ("A1B1C1D1 parallelepiped, AA1 = 5 sm", "⟦A_[1]B_[1]C_[1]D_[1]⟧ parallelepiped, ⟦AA_[1]=5 ‹sm›⟧"),
    ("∠A + ∠B + ∠C = 180°, yoy(AB) = 60°", "⟦∠A+∠B+∠C=180°,arc[AB]=60°⟧"),
    ("AB || CD, AB _|_ CD, a -> b, p => q, p <=> q", "⟦AB∥CD,AB⊥CD,a→b,p⇒q,p⇔q⟧"),
    ("x ∈ (-oo; -2) ∪ (3; +oo), x ∉ [0; 1]", "⟦x∈(−∞;−2)∪(3;+∞),x∉[0;1]⟧"),
    ("2 1/2 + 1 3/4 = 4 1/4", "⟦2 [1÷2]+1 [3÷4]=4 [1÷4]⟧"),
    ("0,25 = 1/4, 2,5/0,5 = 5", "⟦0,25=[1÷4],[2,5÷0,5]=5⟧"),
    ("√2 ≈ 1,414, 3√2, ³√8 = 2, root3(27) = 3", "⟦√[2]≈1,414,3√[2],√3[8]=2,√3[27]=3⟧"),
    ("cos2x = cos^2 x - sin^2 x, y = sinx + lnx", "⟦‹cos›2x=‹cos›^[2]x−‹sin›^[2]x,y=‹sin›x+‹ln›x⟧"),
    ("((x+1)/(x-1))^2 = 4", "⟦([x+1÷x−1])^[2]=4⟧"),
    ("1/(1 + 1/(1 + x))", "⟦[1÷1+[1÷1+x]]⟧"),
    ("Sana: 25/12/2026, 5/6 qism, 24/7", "Sana: ⟦25/12/2026,[5÷6]⟧ qism, ⟦[24÷7]⟧"),
    ("{1; 2; 3} ⊂ ℕ, A∪B = {x^2, 1}", "⟦{1;2;3}⊂ℕ,A∪B={x^[2],1}⟧"),
    ("e^-x, e^2x, 10^-3, x^2y, 2^n-1", "⟦e^[−x],e^[2]x,10^[−3],x^[2]y,2^[n]−1⟧"),
    (
        "Bugun 1/2 soat dars qildik va 3 ta misol ishladik.",
        "Bugun ⟦[1÷2]⟧ soat dars qildik va 3 ta misol ishladik.",
    ),
    (
        "Masala. Poyezd 5 soatda 300 km yurdi, tezligi 300/5 = 60 km/soat.",
        "Masala. Poyezd 5 soatda 300 km yurdi, tezligi ⟦[300÷5]=60⟧ km/soat.",
    ),
    ("1-misol. Hisoblang: 2 + 3 * 4", "1-misol. Hisoblang: ⟦2+3·4⟧"),
    ("Isbot. a^2 + b^2 >= 2ab ekanini ko'rsatamiz", "Isbot. ⟦a^[2]+b^[2]≥2ab⟧ ekanini ko'rsatamiz"),
    ("to'g'ri burchakli uchburchakda c^2 = a^2 + b^2", "to'g'ri burchakli uchburchakda ⟦c^[2]=a^[2]+b^[2]⟧"),
    ("S = a * b, P = 2(a + b)", "⟦S=a·b,P=2(a+b)⟧"),
    ("V = 4/3 πR^3", "⟦V=[4÷3] πR^[3]⟧"),
    ("S = πr^2, C = 2πr", "⟦S=πr^[2],C=2πr⟧"),
    ("x -> oo da limit 0 ga teng", "⟦x→∞⟧ da limit 0 ga teng"),
    ("log_a b * log_b a = 1", "⟦‹log›_[a]b·‹log›_[b]a=1⟧"),
    ("|a + b| <= |a| + |b|", "⟦|a+b|≤|a|+|b|⟧"),
    ("a_1, a_2, ..., a_n", "⟦a_[1],a_[2],…,a_[n]⟧"),
    ("a1 + a2 + ... + an = Sn", "⟦a_[1]+a_[2]+…+an=Sn⟧"),
    ("x^2+y^2=r^2", "⟦x^[2]+y^[2]=r^[2]⟧"),
    ("sin(a+b) = sin a cos b + cos a sin b", "⟦‹sin›(a+b)=‹sin›a‹cos›b+‹cos›a‹sin›b⟧"),
    ("tg x = sin x/cos x", "⟦‹tg›x=[‹sin›x÷‹cos›x]⟧"),
    ("2^10 = 1024, 2^-1 = 1/2", "⟦2^[10]=1024,2^[−1]=[1÷2]⟧"),
    ("3x^2 - 2x/5 + 1", "⟦3x^[2]−[2x÷5]+1⟧"),
    ("x_1,2 = (-b +- sqrt(D))/(2a)", "⟦x_[1,2]=[−b±√[D]÷2a]⟧"),
    ("x_{1,2} = \\frac{-b \\pm \\sqrt{D}}{2a}", "⟦x_[1,2]=[−b±√[D]÷2a]⟧"),
    ("(a-b)(a+b)=a^2-b^2", "⟦(a−b)(a+b)=a^[2]−b^[2]⟧"),
    ("1/3+1/6=1/2", "⟦[1÷3]+[1÷6]=[1÷2]⟧"),
    ("sin 30 = 1/2", "⟦‹sin›30=[1÷2]⟧"),
    ("arcsin(1/2) = π/6", "⟦‹arcsin›([1÷2])=[π÷6]⟧"),
    ("y' = 3x^2, y'' = 6x", "⟦y'=3x^[2],y''=6x⟧"),
    ("∫ sin x dx = -cos x + C", "⟦‹∫›‹sin›x dx=−‹cos›x+C⟧"),
    ("int 1/x dx = ln|x| + C", "⟦‹∫›[1÷x] dx=‹ln›|x|+C⟧"),
    ("d/dx (x^2) = 2x", "⟦[d÷dx] (x^[2])=2x⟧"),
    ("lim_(x->2) (x^2-4)/(x-2)", "⟦‹lim›_[x→2][x^[2]−4÷x−2]⟧"),
    ("∑_(i=1)^n a_i", "⟦‹∑›_[i=1]^[n]a_[i]⟧"),
    ("A ∩ B = ∅", "⟦A∩B=∅⟧"),
    ("{x | x ∈ N, x < 5}", "⟦{x|x∈N,x<5}⟧"),
    ("P(A) = m/n", "⟦P(A)=[m÷n]⟧"),
    ("n! = 1*2*3*...*n", "⟦n!=1·2·3·…·n⟧"),
    ("F = ma, a = 5 m/s^2", "⟦F=ma,a=5 ‹m/s›^[2]⟧"),
    ("ρ = m/V = 2,7 g/sm^3", "⟦ρ=[m÷V]=2,7 ‹g/sm›^[3]⟧"),
    ("10/2=5", "⟦[10÷2]=5⟧"),
    ("3/4 qismi", "⟦[3÷4]⟧ qismi"),
    ("o'rta arifmetik (a+b)/2", "o'rta arifmetik ⟦[a+b÷2]⟧"),
]

PLAIN = [
    "A(2; 3), B(-1; 4)",
    "x = 5 ga teng, y = 3 bo'ladi",
    "- x = 5 ildiz",
    "5 ta olma va 3 ta nok bor - jami 8 ta",
    "Ali - 10 yoshda, Vali - 12 yoshda",
    "Teorema: uchburchak ichki burchaklari yig'indisi 180° ga teng.",
    "AB = 5 sm, BC = 7 sm bo'lsa, AC ni toping",
    "Agar x > 0 bo'lsa, u holda y < 0",
    "a va b sonlari berilgan, a + b = 10",
    "f(x) funksiya va g(x) funksiya",
    "narxi 25 000 so'm, chegirma 10%",
    "Telefon: +998 90 123-45-67",
    "soat 10:30 da, 2026-yil 25-dekabr",
    "www.uzedu.uz sayti, email@mail.uz",
    "va/yoki, kun/tun, u/bu",
    "(1-rasm) ga qarang; [2] adabiyot",
    "a) 5 b) 6 c) 7",
    "A) 12 B) 15 C) 18",
    "y = 2x + 1 to'g'ri chiziq",
    "x e R",
    "a:b = c:d",
    "12:3=4",
    "H2O va CO2",
    "t = 5 s, v = 10 m/s",
    "36 km/h = 10 m/s",
    "90 gradus",
    "x≥2 va y≤3",
    "0.5 + 1.25 = 1.75",
    "1 000 000 + 5",
    "5-3=2, 10 - 7 = 3",
]


@pytest.mark.parametrize(("typed", "expected"), MATHS)
def test_typed_maths_keeps_its_meaning(typed: str, expected: str):
    assert shown(typed) == (expected, [])


@pytest.mark.parametrize("typed", PLAIN)
def test_plain_text_is_not_turned_into_formulas(typed: str):
    assert shown(typed) == (typed, [])


def test_ambiguous_index_is_left_as_typed_and_reported():
    text, warnings = shown("x2 - 5x + 6 = 0, x1 = 2, x2 = 3")
    assert "x2" in text and len(warnings) == 1


@pytest.mark.parametrize("paper", list(Paper))
def test_every_guide_example_draws_without_warnings(paper: Paper):
    for sheet in SHEETS:
        for example in sheet.examples:
            style = style_of("husnixat", "blue").with_(paper=paper)
            assert render_notebook(example, style).warnings == [], example


@pytest.mark.parametrize(
    "text",
    [
        "{ x + y = 5\n{ x - y = 1",
        "f(x) = { x^2, x >= 0; -x, x < 0",
        "A = |2 -1 3|\n    |0 4 5|\n    |1 1/2 6|",
        "(1 2 3)\n(4 5 6)",
    ],
)
def test_systems_and_matrices_become_one_block(text: str):
    layout, warnings = layout_for(text, NotebookStyle(font="husnixat"))
    kinds = [atom.kind for line in layout.lines for _, atom in line.atoms]
    assert kinds == [Kind.MATH] and warnings == []


def test_natural_maths_is_off_for_other_subjects():
    assert all(
        map(writes_math, ["Matematika", "Fizika", "Kompyuter grafikasi", "1-daftar", "8-sinf algebra"])
    )
    assert not any(map(writes_math, ["Ingliz tili", "Dinshunoslik", "Tarix", "Ona tili"]))
    layout, _ = layout_for("1/2", NotebookStyle(natural=False))
    assert all(atom.kind != Kind.MATH for line in layout.lines for _, atom in line.atoms)


@pytest.mark.parametrize(
    "line", ["[birlik: metr]", "[to'plam nazariyasi]", "[vektor kattalik]", "[parallel ish]"]
)
def test_words_in_brackets_stay_text(line: str):
    assert parse_shape(line) is None


@pytest.mark.parametrize("line", ["[o'q (5;2)]", "[vektor a=(9999999;1)]", "[koordinata A(1;1) AB]"])
def test_impossible_drawing_is_reported(line: str):
    assert render_notebook(line, NotebookStyle()).warnings


def test_guide_sheet_is_a_png():
    assert sheet_png(0).startswith(b"\x89PNG")
