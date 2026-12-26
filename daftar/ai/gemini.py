"""Gemini AI bilan topshiriq va biriktirilgan fayllarni tahlil qilish."""

from __future__ import annotations

import base64
import mimetypes
from pathlib import Path

import aiohttp

from daftar.moodle.parser import extract_file_text
from daftar.store.models import MoodleItem

_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
_MAX_INLINE_BYTES = 8 * 1024 * 1024
_INLINE_MIME_PREFIXES = ("application/pdf", "image/")


class GeminiError(RuntimeError):
    pass


def _build_prompt(course_name: str, item: MoodleItem, extracted_texts: list[tuple[str, str]]) -> str:
    parts = [
        "Sen talabaga Moodle topshirig'ini tushuntiruvchi yordamchisan. Javobni o'zbek tilida, qisqa va aniq yoz.",
        f"Fan: {course_name}",
        f"Tur: {'Topshiriq' if item.kind == 'assign' else 'Test' if item.kind == 'quiz' else 'Material'}",
        f"Nomi: {item.title}",
    ]
    if item.opens_at:
        parts.append(f"Ochilish vaqti: {item.opens_at}")
    if item.closes_at:
        parts.append(f"Yopilish vaqti (muddat): {item.closes_at}")
    if item.description:
        parts.append(f"Tavsif:\n{item.description}")
    for fname, content in extracted_texts:
        parts.append(f"Biriktirilgan fayl ({fname}):\n{content}")
    parts.append(
        "Quyidagilarni qisqa bandlar bilan chiqar:\n"
        "1) Nima talab qilinmoqda;\n"
        "2) Muhim formulalar/qadamlar yoki kerakli materiallar;\n"
        "3) Foydalanuvchidan so'raladigan aniqlashtirish (masalan, qaysi variant yoki nechta misol)."
    )
    return "\n\n".join(parts)


async def analyze_item(
    api_key: str,
    model: str,
    course_name: str,
    item: MoodleItem,
) -> str:
    """Topshiriq matni va fayllarini Gemini API orqali tahlil qilib, o'zbekcha xulosa qaytaradi."""
    extracted_texts: list[tuple[str, str]] = []
    inline_parts: list[dict] = []

    for att in item.attachments[:4]:
        if not att.local_path:
            continue
        path = Path(att.local_path)
        if not path.is_file():
            continue
        mime = att.mime_type or (mimetypes.guess_type(path.name)[0] or "")
        size = path.stat().st_size
        if mime.startswith(_INLINE_MIME_PREFIXES) and size <= _MAX_INLINE_BYTES:
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
            inline_parts.append({"inline_data": {"mime_type": mime, "data": encoded}})
        else:
            text = extract_file_text(path)
            if text:
                extracted_texts.append((att.name, text))

    prompt = _build_prompt(course_name, item, extracted_texts)
    request_parts: list[dict] = [{"text": prompt}, *inline_parts]
    url = f"{_API_BASE}/{model}:generateContent?key={api_key}"
    payload = {"contents": [{"parts": request_parts}]}

    timeout = aiohttp.ClientTimeout(total=60)
    async with aiohttp.ClientSession(timeout=timeout) as session, session.post(url, json=payload) as resp:
        data = await resp.json(content_type=None)
        if resp.status >= 400:
            msg = ""
            if isinstance(data, dict):
                msg = str(data.get("error", {}).get("message", ""))
            raise GeminiError(f"Gemini xatosi ({resp.status}): {msg or 'javob olinmadi'}")

    try:
        candidates = data.get("candidates") or []
        parts = candidates[0]["content"]["parts"]
        text = "\n".join(p.get("text", "") for p in parts if p.get("text")).strip()
    except (KeyError, IndexError, TypeError) as exc:
        raise GeminiError("Gemini javobini o'qib bo'lmadi.") from exc
    if not text:
        raise GeminiError("Gemini bo'sh javob qaytardi.")
    return text[:3500]
