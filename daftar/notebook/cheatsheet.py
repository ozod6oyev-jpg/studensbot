"""Matematika va fizika qo'llanmasi: chatda qanday yozilsa, daftarda qanday chiqishi — yonma-yon rasmda.

O'ng ustun aynan dvigatelning o'zi bilan chiziladi, shuning uchun rasm bot yozuvidan farq qilmaydi.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import skia

from daftar.engine import NotebookStyle, Paper, render_notebook


@dataclass(frozen=True)
class Sheet:
    title: str
    examples: tuple[str, ...]
    english: bool = False
    """Ingliz tili daftaridagidek: bosma qo'l yozuvida, formulasiz."""


SHEETS: tuple[Sheet, ...] = (
    Sheet(
        "Asosiy yozuvlar",
        (
            "1/2 + 3/4 = 5/4",
            "(x+1)/(x-2) = 3",
            "2 1/2 - 1 1/4",
            "x^2 - 5x + 6 = 0",
            "x^(n+1) + 2^(-x)",
            "x1 = 2, x2 = 3",
            "√16 = 4, √(x+1), ³√27",
            "x >= 5, y <= 3, a != b",
            "|x - 3| = 2, x = +-5",
            "2 * 3 = 6, 8 : 2 = 4",
            "sin^2 x + cos^2 x = 1",
            "log_2 8 = 3, lg 100 = 2",
            "∠ABC = 90°, AB || CD, AB _|_ CD",
            "x ∈ (-oo; 5] ∪ [7; +oo)",
            "{ x + y = 5\n{ x - y = 1",
        ),
    ),
    Sheet(
        "Oliy matematika",
        (
            "lim x->0 (sin x)/x = 1",
            "lim(n->oo) (1 + 1/n)^n = e",
            "f'(x) = 2x, dy/dx = 2x",
            "∂z/∂x = 2xy",
            "∫ x^2 dx = x^3/3 + C",
            "∫_0^1 x^2 dx = x^3/3|_0^1 = 1/3",
            "sum_(n=1)^oo 1/n^2 = pi^2/6",
            "C_n^k = n!/(k!(n-k)!)",
            "f(x) = { x^2, x >= 0; -x, x < 0",
            "A = (1 2 3; 4 5 6; 7 8 9)",
            "|1 2; 3 4| = 4 - 6 = -2",
            "vec(a) = (3; -2), |vec(a)| = √13",
            "vec(AB) = (x2 - x1; y2 - y1)",
            "∀x ∈ ℝ ∃y : x + y = 0",
        ),
    ),
    Sheet(
        "Chizma va jadval",
        (
            "| x | -1 | 0 | 1 |\n| y | 1/2 | 1 | 2 |",
            "[grafik y=x^2 y=x+2 x=-3..3 soha=-1..2]",
            "[vektor a=(3;1) b=(1;2) yig'indi]",
            "[koordinata A(1;1) B(5;1) C(2;4) ABC]",
            "[fazo A(2;3;4)]",
            "[o'q (-2;5] x>7]",
            "[o'q -2 (3) + - +]",
            "[birlik aylana 60]",
            "[to'plam A∩B]",
            "[parallel a b c burchak=60]",
            "[uchburchak ABC AB=3 BC=5 AC=4]",
        ),
    ),
    Sheet(
        "Fizika: masala, birlik, jadval",
        (
            "Berilgan:\nr = 10 sm = 0,1 m\nm = 2 kg\nv = 5 m/s\nTopish kerak: F = ?\n"
            "Yechish:\nF = mv^2/r\nF = 2*5^2/0,1 = 500 N\nJavob: F = 500 N",
            "g = 9,8 m/s2, ρ = 8,8*10^3 kg/m3",
            "c = 4200 J/(kg*K), A = 5 N*m",
            "ε0 = 8,85*10^-12 F/m, φ1 - φ2 = 5 V",
            "t_o'rt = 0,6 s, F_ishq = 2 N",
            "a = 2S/t^2 = const",
            "| T/r | Vaqt, s | << | a, m/s2 |\n| ^^ | t1 | t2 | ^^ |\n| 1 | 0,60 | 0,61 | 1,08 |",
            "A) 2 N B) 5 N C) 10 N D) 20 N",
        ),
    ),
    Sheet(
        "Fizika: kuchlar",
        (
            "[kuchlar N mg F Fishq]",
            "[qiya tekislik 30 N mg Fishq]",
            "[blok m1 m2 T mg]",
            "[mayatnik l 30 T mg]",
            "[prujina k m F]",
            "[richag F1 F2 l1 l2]",
        ),
    ),
    Sheet(
        "Fizika: harakat va grafiklar",
        (
            "[otish 45 v0 H L]",
            "[aylanma v a R]",
            "[grafik S=2t^2 t=0..3 o'qlar=t,s;S,m]",
            "[grafik (1;2,1) (2;3,9) (3;6,2) to'g'ri o'qlar=t²,s²;S,m]",
            "[jarayon 1(1;4) 2(3;4) 3(3;1) 1-2-3-1]",
        ),
    ),
    Sheet(
        "Fizika: elektr",
        (
            "[zanjir ε,r R1 (R2 | R3) A K]",
            "[zanjir U=100 V (C1 | C2) C3=3 mkF]",
            "[zanjir ε (R1=4 Om | V) I H L]",
            "[zaryadlar +Q1 -Q2 r=1,5 m F]",
            "[zaryadlar uchburchak +Q +Q -Q a=10 sm]",
            "[maydon +Q -Q]",
        ),
    ),
    Sheet(
        "Fizika: magnit va optika",
        (
            "[magnit]",
            "[linza F=2 d=3]",
            "[linza sochuvchi F=2 d=4]",
            "[ko'zgu 30]",
            "[sinish 45 n=1,5]",
        ),
    ),
    Sheet(
        "Ingliz tili",
        (
            "# File Test 1. Grammar",
            "1 I'm going into town.\n2 She ______ (finish) it yet. ✓",
            "They __have just come__ back. ✗",
            "com__pu__ter, __ve__getable, i__ma__gine",
            "though [ðəʊ] - garchi",
            "measure [ˈmeʒə], girl [ɡɜːl]",
            "watch [wɒtʃ], sing [sɪŋ], cup [kʌp]",
            "| Verb | Past | Participle |\n| go | went | gone |\n| write | wrote | written |",
            "A) go B) went C) gone D) goes",
        ),
        english=True,
    ),
)

_LEFT, _RIGHT, _PAD, _HEAD = 520, 600, 14, 64
_LINE = 28
_COLUMNS = 36


def style_of(font: str, ink: str, english: bool = False) -> NotebookStyle:
    return NotebookStyle(
        paper=Paper.GRID,
        font=font,
        ink=ink,
        wobble=0.4,
        margin_line=False,
        natural=not english,
        lone_names=not english,
    )


def _written(text: str, style: NotebookStyle) -> tuple[skia.Image, skia.Rect]:
    """Misolning daftardagi rasmi va unda yozuv turgan joy (kataklarga yaxlitlangan)."""
    page = render_notebook(text, style).pages[0].image
    ink = np.abs(page.toarray().astype(int) - _blank(style).toarray().astype(int)).sum(2) > 60
    rows, cols = ink.any(1).nonzero()[0], ink.any(0).nonzero()[0]
    cell = style.grid_cell
    top = max(0.0, (int(rows.min()) // cell) * cell - cell * 0.5)
    bottom = (int(rows.max()) // cell + 1) * cell + cell * 0.5
    left = max(0.0, int(cols.min()) - cell)
    return page, skia.Rect.MakeLTRB(left, top, max(left + _RIGHT, float(cols.max()) + cell), bottom)


@lru_cache(4)
def _blank(style: NotebookStyle) -> skia.Image:
    return render_notebook("", style).pages[0].image


def _wrapped(text: str) -> list[str]:
    lines: list[str] = []
    for line in text.split("\n"):
        while len(line) > _COLUMNS:
            cut = line.rfind(" ", 0, _COLUMNS)
            cut = cut if cut > 0 else _COLUMNS
            lines.append(line[:cut])
            line = "  " + line[cut:].strip()
        lines.append(line)
    return lines


@lru_cache(32)
def sheet_png(
    index: int, font: str = "husnixat", ink: str = "blue", english_font: str = "architectsdaughter"
) -> bytes:
    """Qo'llanmaning bitta varag'i: chapda chatdagi yozuv, o'ngda daftardagi ko'rinishi (shu chat shriftida)."""
    sheet = SHEETS[index]
    style = style_of(english_font if sheet.english else font, ink, sheet.english)
    rows = []
    for text in sheet.examples:
        image, box = _written(text, style)
        scale = min(1.0, _RIGHT / box.width())
        typed = _wrapped(text)
        rows.append((typed, image, box, scale, max(box.height() * scale, len(typed) * _LINE) + _PAD))
    height = _HEAD + round(sum(row[-1] for row in rows))
    surface = skia.Surface(_LEFT + _RIGHT, height)
    canvas = surface.getCanvas()
    canvas.clear(skia.ColorWHITE)
    dark = skia.Paint(AntiAlias=True, Color=skia.Color(32, 36, 48))
    faint = skia.Paint(AntiAlias=True, Color=skia.Color(214, 218, 228))
    grey = skia.Paint(AntiAlias=True, Color=skia.Color(120, 126, 142))
    canvas.drawString(sheet.title, _PAD, 40, skia.Font(skia.Typeface("DejaVu Sans"), 27), dark)
    canvas.drawString("daftarda", _LEFT + _PAD, 40, skia.Font(skia.Typeface("DejaVu Sans"), 21), grey)
    mono = skia.Font(skia.Typeface("DejaVu Sans Mono"), 22)
    y = float(_HEAD)
    for typed, image, box, scale, row in rows:
        canvas.drawLine(0, y, _LEFT + _RIGHT, y, faint)
        middle = y + row / 2 - len(typed) * _LINE / 2
        for i, line in enumerate(typed):
            canvas.drawString(line, _PAD, middle + _LINE * (i + 0.78), mono, dark)
        drawn = skia.Rect.MakeXYWH(
            _LEFT, y + (row - box.height() * scale) / 2, box.width() * scale, box.height() * scale
        )
        canvas.drawImageRect(image, box, drawn, skia.SamplingOptions(skia.FilterMode.kLinear))
        y += row
    return bytes(surface.makeImageSnapshot().encodeToData(skia.EncodedImageFormat.kPNG, 100))
