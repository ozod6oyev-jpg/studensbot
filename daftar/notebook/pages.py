"""Daftar betlarini chizish: bitta bet (rasm) va butun daftar (PDF).

Har bet o'zi yozilgan paytdagi uslub bilan chiziladi; qog'oz turi daftarniki,
chegara tomoni bet raqamidan (juft — chapda, toq — o'ngda).
"""

from __future__ import annotations

from typing import Any

from daftar.engine import NotebookStyle, Page, RenderResult, Side, render_notebook
from daftar.engine.render import render_pdf_parts
from daftar.engine.style import format_for_paper
from daftar.store import Notebook, Prefs, side_style

SCALE = 1.5
"""Yuboriladigan rasm aniqligi (daftar beti 1506×1816 px)."""


def style_for(notebook: Notebook, idx: int, snapshot: dict[str, Any] | None, prefs: Prefs) -> NotebookStyle:
    data = snapshot or side_style(prefs)
    base = Prefs.from_json(data)
    return NotebookStyle(
        paper=notebook.paper,
        page_format=format_for_paper(notebook.paper),
        start_side=Side.RECTO if idx % 2 == 0 else Side.VERSO,
        ink=base.ink,
        font=base.font,
        font_size=base.font_size,
        line_gap=base.line_gap,
        margin_left=base.margin_left,
        wobble=base.wobble,
        math=base.math,
        # Har betning tebranishi o'zgacha bo'lsin (bir xil urug' — bir xil "qo'l harakati").
        seed=(base.seed * 31 + idx) & 0x7FFFFFFF,
    )


def render_side(notebook: Notebook, idx: int, prefs: Prefs, scale: float = SCALE) -> RenderResult:
    side = notebook.sides[idx]
    return render_notebook(side.text, style_for(notebook, idx, side.style, prefs), scale=scale)


def side_image(notebook: Notebook, idx: int, prefs: Prefs) -> Page:
    """Betning rasmi (yozuvchi betni sig'adigan qilib bo'lgani uchun doim bitta varaq)."""
    return render_side(notebook, idx, prefs).pages[0]


def book_pdf(notebook: Notebook, prefs: Prefs) -> bytes:
    """Butun daftar — vektor PDF, har bet o'z uslubida."""
    parts = [(side.text, style_for(notebook, side.idx, side.style, prefs)) for side in notebook.sides]
    return render_pdf_parts(parts, title=notebook.title)


def side_label(notebook: Notebook, idx: int) -> str:
    sheet = idx // 2 + 1
    face = "old tomon" if idx % 2 == 0 else "orqa tomon"
    return f"📓 {notebook.title} · {idx + 1}-bet ({sheet}-varaq, {face})"
