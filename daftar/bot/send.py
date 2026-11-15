"""Betlar va PDF ni chatga yuborish (chizish alohida oqimda — bot to'xtab qolmaydi)."""

from __future__ import annotations

import asyncio
import re

from aiogram import Bot
from aiogram.enums import ChatAction
from aiogram.types import BufferedInputFile, InputMediaDocument, InputMediaPhoto, ReplyMarkupUnion

from daftar.notebook import book_pdf, side_image, side_label
from daftar.store import Notebook, Prefs

ALBUM = 10
"""Telegram bir albomda ko'pi bilan 10 ta rasm qabul qiladi."""


def safe_name(title: str) -> str:
    return re.sub(r"[^\w\-. ]+", "", title, flags=re.UNICODE).strip().replace(" ", "_") or "daftar"


async def send_sides(bot: Bot, chat_id: int, notebook: Notebook, indices: list[int], prefs: Prefs) -> None:
    """Betlar rasmi: bitta bo'lsa — oddiy xabar, ko'p bo'lsa — albom (10 tadan)."""
    if not indices:
        return
    as_file = prefs.send_as == "file"
    await bot.send_chat_action(chat_id, ChatAction.UPLOAD_DOCUMENT if as_file else ChatAction.UPLOAD_PHOTO)

    def render() -> list[tuple[int, bytes]]:
        return [
            (i, side_image(notebook, i, prefs).png() if as_file else side_image(notebook, i, prefs).jpeg(90))
            for i in indices
        ]

    images = await asyncio.to_thread(render)
    name = safe_name(notebook.title)
    files = [
        (
            BufferedInputFile(data, filename=f"{name}-{i + 1}-bet.{'png' if as_file else 'jpg'}"),
            side_label(notebook, i),
        )
        for i, data in images
    ]
    if len(files) == 1:
        file, caption = files[0]
        if as_file:
            await bot.send_document(chat_id, file, caption=caption)
        else:
            await bot.send_photo(chat_id, file, caption=caption)
        return
    for start in range(0, len(files), ALBUM):
        chunk = files[start : start + ALBUM]
        media = [
            InputMediaDocument(media=file, caption=caption)
            if as_file
            else InputMediaPhoto(media=file, caption=caption)
            for file, caption in chunk
        ]
        await bot.send_media_group(chat_id, media)  # type: ignore[arg-type]


async def send_book(
    bot: Bot, chat_id: int, notebook: Notebook, prefs: Prefs, markup: ReplyMarkupUnion | None = None
) -> None:
    await bot.send_chat_action(chat_id, ChatAction.UPLOAD_DOCUMENT)
    pdf = await asyncio.to_thread(book_pdf, notebook, prefs)
    await bot.send_document(
        chat_id,
        BufferedInputFile(pdf, filename=f"{safe_name(notebook.title)}.pdf"),
        caption=f"📕 {notebook.title} — {notebook.used} bet (PDF)",
        reply_markup=markup,
    )
