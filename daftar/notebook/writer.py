"""Daftarga yozish: matn oxirgi betga, sig'magani keyingi betlarga o'tadi.

Bet sig'imi taxmin qilinmaydi — matn haqiqiy joylash (layout) bilan o'lchanadi va
aynan qator chegarasidan bo'linadi: so'z yoki formula ikkiga bo'linmaydi, rasmda
ko'ringan qatorlar bilan saqlangan matn bir xil bo'ladi.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from daftar.engine.layout import normalize
from daftar.engine.render import layout_for
from daftar.notebook.pages import style_for
from daftar.store import Notebook, Prefs, SideChange, Store, side_style

MAX_CHARS = 4000
"""Bitta xabardan qabul qilinadigan eng ko'p belgi."""
MAX_SIDES_PER_WRITE = 12


@dataclass(frozen=True)
class Position:
    """Yozuv qayerdan boshlanadi."""

    skip: int = 0
    """Oldingi yozuvdan keyin shuncha bo'sh qator qoldiriladi."""
    new_side: bool = False
    """Yangi (bo'sh) betdan boshlash."""


@dataclass
class WriteResult:
    changed: list[int] = field(default_factory=list)
    """O'zgargan bet raqamlari (0 dan)."""
    leftover: str = ""
    """Sig'magan qism (daftar to'ldi yoki bir xabar uchun betlar chegarasi)."""
    full: bool = False
    warnings: list[str] = field(default_factory=list)
    """Yozilgandek chiqmagan joylar (tushunarsiz buyruq, shriftda yo'q belgi) — foydalanuvchiga aytiladi."""
    error: str | None = None

    @property
    def ok(self) -> bool:
        return bool(self.changed)


def fit(text: str, notebook: Notebook, idx: int, prefs: Prefs, snapshot: dict | None) -> tuple[str, str]:
    """Matnni bitta betga sig'adigan bosh qism va qolgan qismga bo'ladi."""
    layout, _ = layout_for(text, style_for(notebook, idx, snapshot, prefs))
    per_page = layout.geometry.lines_per_page
    source = layout.source
    if len(layout.lines) <= per_page:
        return source, ""
    for line in layout.lines[per_page:]:
        if line.atoms:
            cut = line.atoms[0][1].start
            return source[:cut].rstrip(), source[cut:].lstrip(" ")
    return source.rstrip(), ""  # sig'magani faqat bo'sh qatorlar


def plan(
    notebook: Notebook, prefs: Prefs, text: str, position: Position = Position()
) -> tuple[list[SideChange], WriteResult]:
    """Qaysi betlar qanday o'zgarishini hisoblaydi (bazaga yozmaydi)."""
    body = normalize(text).strip("\n ")
    result = WriteResult()
    if not body:
        result.error = "Matn bo'sh."
        return [], result
    if len(body) > MAX_CHARS:
        body, result.leftover = body[:MAX_CHARS], body[MAX_CHARS:]

    texts = [side.text for side in notebook.sides]
    snapshot = side_style(prefs)
    index = max(0, len(texts) - 1)
    if position.new_side and texts and texts[-1].strip():
        index = len(texts)
    skip = max(0, position.skip)
    remaining = body
    changes: dict[int, SideChange] = {}

    while remaining and index < notebook.capacity and len(changes) < MAX_SIDES_PER_WRITE:
        base = texts[index] if index < len(texts) else ""
        if base.strip():
            candidate = f"{base}{chr(10) * (1 + skip)}{remaining}"
        else:
            candidate = f"{chr(10) * skip}{remaining}"
        head, tail = fit(candidate, notebook, index, prefs, snapshot)
        if not tail:
            changes[index] = SideChange(index, head, snapshot)
            remaining = ""
            break
        if len(head) > len(base.rstrip()) and head.strip():
            changes[index] = SideChange(index, head, snapshot)
            remaining = tail
        elif not base.strip():
            result.error = "Matnning boshi bo'sh betga ham sig'madi (juda baland formula yoki jadval)."
            break
        index += 1
        skip = 0

    result.changed = sorted(changes)
    if changes:
        result.warnings = layout_for(body, style_for(notebook, result.changed[0], snapshot, prefs))[1]
    result.leftover = (remaining + (" " + result.leftover if result.leftover else "")).strip()
    result.full = bool(remaining) and index >= notebook.capacity
    return [changes[i] for i in result.changed], result


def write(
    store: Store, notebook: Notebook, prefs: Prefs, text: str, position: Position = Position()
) -> WriteResult:
    """Matnni daftarga yozadi — bitta amal (bitta "orqaga qaytarish") sifatida."""
    changes, result = plan(notebook, prefs, text, position)
    if changes and not store.apply(notebook.id, changes, "yozuv"):
        return WriteResult(error="Daftarga yozib bo'lmadi.", leftover=text)
    return result
