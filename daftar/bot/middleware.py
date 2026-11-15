"""Bot qatlamlari: kirish nazorati (oq ro'yxat) va chat navbati."""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Update

from daftar.config import Access

log = logging.getLogger(__name__)


def update_ids(update: Update) -> tuple[int | None, int | None]:
    """(chat ID, yuboruvchi ID) — har qanday turdagi update uchun."""
    event = update.event
    chat = getattr(event, "chat", None) or getattr(getattr(event, "message", None), "chat", None)
    user = getattr(event, "from_user", None)
    return (chat.id if chat else None), (user.id if user else None)


class AccessMiddleware(BaseMiddleware):
    """Oq ro'yxatda yo'q chat yoki foydalanuvchi — butunlay jimlik (javob ham, xato ham yo'q)."""

    def __init__(self, access: Access) -> None:
        self.access = access

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        assert isinstance(event, Update)
        chat_id, user_id = update_ids(event)
        ids = [i for i in (chat_id, user_id) if i is not None]
        if not ids or not self.access.allows(*ids):
            log.info("ruxsatsiz update o'tkazib yuborildi: chat=%s user=%s", chat_id, user_id)
            return None
        return await handler(event, data)


class ChatQueue(BaseMiddleware):
    """Bir chatning update'lari navbat bilan: bir daftarga bir vaqtda ikki yozuv tushmaydi."""

    def __init__(self) -> None:
        self._locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        assert isinstance(event, Update)
        chat_id, _ = update_ids(event)
        if chat_id is None:
            return await handler(event, data)
        async with self._locks[chat_id]:
            return await handler(event, data)
