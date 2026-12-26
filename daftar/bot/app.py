"""Botni yig'ish: Bot, Dispatcher, qatlamlar va routerlar."""

from __future__ import annotations

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.session.base import BaseSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.fsm.storage.memory import MemoryStorage

from daftar.bot.handlers import routers
from daftar.bot.middleware import AccessMiddleware, ChatQueue
from daftar.config import Config
from daftar.store import Store


def create_bot(config: Config, session: BaseSession | None = None) -> Bot:
    if session is None:
        session = (
            AiohttpSession(api=TelegramAPIServer.from_base(config.api_base))
            if config.api_base
            else AiohttpSession()
        )
    return Bot(config.token, session=session)


def create_dispatcher(config: Config, store: Store) -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage(), store=store, config=config)
    dp.update.outer_middleware(AccessMiddleware(config.access, store.is_member))
    dp.update.outer_middleware(ChatQueue())
    for router in routers():
        dp.include_router(router)
    return dp
