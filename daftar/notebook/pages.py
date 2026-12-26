"""Daftar betlarini chizish: bitta bet (surat yoki toza varaq) va butun daftar (PDF).

Har bet o'zi yozilgan paytdagi uslub bilan chiziladi; qog'oz turi va ko'rinishi daftarniki.
Haqiqiy daftardagidek juft indeksli bet (1-, 3-, …) — o'ngda, toq indekslisi (2-, 4-, …) — chapda.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from multiprocessing import get_context
from typing import Any

import skia

from daftar.engine import NotebookStyle, Page, RenderResult, Side, render_notebook
from daftar.engine.hand import hand_for
from daftar.engine.paper import Ruling, geometry, ruling
from daftar.engine.render import images_pdf, render_pdf_parts, render_side_image
from daftar.engine.style import PAGE_SIZES, Paper, PaperTones, format_for_paper
from daftar.notebook.subjects import is_english, writes_math
from daftar.photo import BookLook, Shot, Spread, book_look, photograph, sheet_look, shot_for
from daftar.photo.look import seed_of
from daftar.store import Notebook, Prefs, side_style

SCALE = 1.5
"""Toza varaq rasmining aniqligi (daftar beti 1506×1816 px)."""
PHOTO_SCALE = 2.5
"""Suratdagi bet aniqligi: egilib qayta o'lchanadi, shuning uchun zaxira bilan chiziladi."""
NEIGHBOUR_SCALE = 1.5
"""Kadrga qisman tushadigan qo'shni bet."""
PHOTO_SIDE = 2400
"""Suratning uzun tomoni (px)."""
PDF_LIMIT = 45 * 1024 * 1024
"""Telegram bot 50 MB gacha fayl yubora oladi."""


def style_for(notebook: Notebook, idx: int, snapshot: dict[str, Any] | None, prefs: Prefs) -> NotebookStyle:
    data = snapshot or side_style(prefs)
    base = Prefs.from_json(data)
    english = is_english(notebook.title)
    return NotebookStyle(
        paper=notebook.paper,
        page_format=format_for_paper(notebook.paper),
        start_side=Side.RECTO if idx % 2 == 0 else Side.VERSO,
        ink=base.ink,
        font=base.english_font if english else base.font,
        font_size=base.font_size,
        line_gap=base.line_gap,
        margin_left=base.margin_left,
        wobble=base.wobble,
        math=base.math,
        drawing=base.drawing,
        natural=writes_math(notebook.title),
        lone_names=not english,
        # Kishi va daftarning o'z qo'li; «qo'l harakati» tugmasi (seed) qo'lni ham yangilaydi.
        personal=hand_for((notebook.chat_id, base.seed), notebook.id),
        # Har betning tebranishi o'zgacha bo'lsin (bir xil urug' — bir xil "qo'l harakati").
        seed=(seed_of(notebook.chat_id, notebook.id, base.seed) * 31 + idx) & 0x7FFFFFFF,
    )


def render_side(notebook: Notebook, idx: int, prefs: Prefs, scale: float = SCALE) -> RenderResult:
    side = notebook.sides[idx]
    return render_notebook(side.text, style_for(notebook, idx, side.style, prefs), scale=scale)


def side_image(notebook: Notebook, idx: int, prefs: Prefs) -> Page:
    """Betning tekis rasmi (yozuvchi betni sig'adigan qilib bo'lgani uchun doim bitta varaq)."""
    return render_side(notebook, idx, prefs).pages[0]


# ---------------------------------------------------------------------------- surat


def shot_of(notebook: Notebook, idx: int, prefs: Prefs) -> Shot:
    side = notebook.sides[idx]
    day = int((side.created_at + 5 * 3600) // 86400)  # Toshkent vaqti bilan yozilgan kun
    shot = shot_for(notebook.id, idx, side.text, day, prefs.light)
    return replace(shot, white_sheet=notebook.paper == Paper.PLAIN)


def _look_of(notebook: Notebook) -> BookLook:
    look = book_look(notebook.id)
    return sheet_look(look) if notebook.paper == Paper.PLAIN else look


def _spread_page(notebook: Notebook, idx: int, prefs: Prefs, scale: float = PHOTO_SCALE) -> skia.Image | None:
    """Ochiq daftardagi bitta bet: yozilmagani — bo'sh varaq, varaq bo'lmasa — None (muqova)."""
    if not 0 <= idx < notebook.capacity:
        return None
    side = notebook.sides[idx] if idx < len(notebook.sides) else None
    # Yozilmagan betning chiziqlari shu daftarning oxirgi yozilgan betidagidek.
    snapshot = side.style if side else notebook.sides[-1].style if notebook.sides else None
    style = style_for(notebook, idx, snapshot, prefs).with_(tones=_look_of(notebook).tones)
    return render_side_image(side.text if side else "", style, scale)


def _back_of(notebook: Notebook, idx: int, prefs: Prefs) -> skia.Image | None:
    """Shu varaqning orqasidagi yozuv — oq fonda va kichik (faqat xira izi kerak)."""
    other = idx ^ 1
    if not 0 <= idx < notebook.capacity or other >= len(notebook.sides) or notebook.sides[other].empty:
        return None
    side = notebook.sides[other]
    bare = PaperTones(strength=0.0)
    style = style_for(notebook, other, side.style, prefs).with_(tones=bare, margin_line=False)
    return render_side_image(side.text, style, 0.5)


def _ruling_of(notebook: Notebook, idx: int, prefs: Prefs) -> Ruling:
    side = notebook.sides[min(max(idx, 0), len(notebook.sides) - 1)] if notebook.sides else None
    style = style_for(notebook, idx, side.style if side else None, prefs)
    return ruling(geometry(style), style, verso=idx % 2 == 1)


def side_photo(notebook: Notebook, idx: int, prefs: Prefs, long_side: int = PHOTO_SIDE) -> skia.Image:
    """Shu bet ochiq turgan daftarning surati."""
    look, shot = _look_of(notebook), shot_of(notebook, idx, prefs)
    size = PAGE_SIZES[format_for_paper(notebook.paper)]
    if notebook.paper == Paper.PLAIN:
        spread = Spread(None, _spread_page(notebook, idx, prefs), "right", size, loose=True)
        spread.back_right = _back_of(notebook, idx, prefs)
        return photograph(spread, look, shot, long_side)
    left = idx if idx % 2 else idx - 1
    turned = (left + 1) // 2
    spread = Spread(
        left=_spread_page(notebook, left, prefs, PHOTO_SCALE if idx % 2 else NEIGHBOUR_SCALE),
        right=_spread_page(notebook, left + 1, prefs, NEIGHBOUR_SCALE if idx % 2 else PHOTO_SCALE),
        focus="left" if idx % 2 else "right",
        page_size=size,
        sheets_left=turned,
        sheets_right=notebook.sheets - turned,
        back_left=_back_of(notebook, left, prefs),
        back_right=_back_of(notebook, left + 1, prefs),
        ruling_left=_ruling_of(notebook, left, prefs),
        ruling_right=_ruling_of(notebook, left + 1, prefs),
    )
    return photograph(spread, look, shot, long_side)


def side_jpeg(
    notebook: Notebook, idx: int, prefs: Prefs, long_side: int = PHOTO_SIDE, quality: int = 90
) -> bytes:
    image = side_photo(notebook, idx, prefs, long_side)
    return bytes(image.encodeToData(skia.EncodedImageFormat.kJPEG, quality))


def side_file(notebook: Notebook, idx: int, prefs: Prefs) -> tuple[bytes, str]:
    """Yuboriladigan rasm va fayl kengaytmasi."""
    if prefs.view == "photo":
        return side_jpeg(notebook, idx, prefs, quality=95 if prefs.send_as == "file" else 90), "jpg"
    page = side_image(notebook, idx, prefs)
    return (page.png(), "png") if prefs.send_as == "file" else (page.jpeg(90), "jpg")


def _parallel[T](job: Callable[..., T], calls: list[tuple]) -> list[T]:
    """Ko'p surat — bir necha jarayonda (chizish bitta yadroni to'liq band qiladi)."""
    workers = min(4, os.cpu_count() or 1, len(calls))
    if len(calls) < 4 or workers < 2:
        return [job(*call) for call in calls]
    with ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool:
        return list(pool.map(job, *zip(*calls, strict=True)))


def side_files(notebook: Notebook, indices: list[int], prefs: Prefs) -> list[tuple[bytes, str]]:
    return _parallel(side_file, [(notebook, idx, prefs) for idx in indices])


def book_pdf(notebook: Notebook, prefs: Prefs) -> bytes:
    """Butun daftar. Surat ko'rinishida — har bet bitta surat, toza varaqda — vektor PDF."""
    if prefs.view == "photo" and notebook.sides:
        count = len(notebook.sides)
        long_side, quality = (2200, 86) if count <= 60 else (1700, 80)
        images = _parallel(side_jpeg, [(notebook, i, prefs, long_side, quality) for i in range(count)])
        if sum(map(len, images)) > PDF_LIMIT:
            images = _parallel(side_jpeg, [(notebook, i, prefs, 1200, 70) for i in range(count)])
        return images_pdf(images, title=notebook.title)
    parts = [(side.text, style_for(notebook, side.idx, side.style, prefs)) for side in notebook.sides]
    return render_pdf_parts(parts, title=notebook.title)


def side_label(notebook: Notebook, idx: int) -> str:
    sheet = idx // 2 + 1
    face = "old tomon" if idx % 2 == 0 else "orqa tomon"
    return f"📓 {notebook.title} · {idx + 1}-bet ({sheet}-varaq, {face})"
