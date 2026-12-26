"""Botni ishga tushirish (long polling):

uv run python -m daftar.bot
"""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot
from aiogram.types import BotCommand, MenuButtonCommands, MenuButtonDefault, MenuButtonWebApp, WebAppInfo

from daftar import config as config_module
from daftar.bot.app import create_bot, create_dispatcher
from daftar.config import Config
from daftar.store import Store

COMMANDS = [BotCommand(command="start", description="Botni boshlash")]
"""Qolgan hamma narsa pastdagi tugmalarda."""


async def configure_menu_button(bot: Bot, config: Config) -> None:
    """Chat menyusidagi tugma: Mini App bo'lsa — Studio (faqat oq ro'yxatga), bo'lmasa — buyruqlar."""
    chats = [] if config.access.open_to_all else sorted(config.access.ids)
    if config.mini_app_url:
        studio = MenuButtonWebApp(text="Studio", web_app=WebAppInfo(url=config.mini_app_url))
        if config.access.open_to_all:
            await bot.set_chat_menu_button(menu_button=studio)
        for chat_id in chats:
            await bot.set_chat_menu_button(chat_id=chat_id, menu_button=studio)
        return
    await bot.set_chat_menu_button(menu_button=MenuButtonCommands())
    for chat_id in chats:
        await bot.set_chat_menu_button(chat_id=chat_id, menu_button=MenuButtonDefault())


async def run() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("daftar")
    config = config_module.load()
    store = Store(config.db_path)
    bot = create_bot(config)
    dp = create_dispatcher(config, store)
    log.info(config.access.describe())
    me = await bot.get_me()
    # Buyruqlar faqat oq ro'yxatdagi chatlarga ko'rinadi (yopiq bot begonalarga hech narsa ko'rsatmaydi).
    if config.access.open_to_all:
        await bot.set_my_commands(COMMANDS)
    else:
        from aiogram.types import BotCommandScopeChat

        await bot.delete_my_commands()
        for chat_id in config.access.ids:
            await bot.set_my_commands(COMMANDS, scope=BotCommandScopeChat(chat_id=chat_id))
    await configure_menu_button(bot, config)
    log.info("@%s ishga tushdi (ma'lumotlar: %s)", me.username, config.db_path)
    sync_task: asyncio.Task[None] | None = None
    if config.moodle_sync_minutes > 0:
        from daftar.bot.moodle import auto_sync_loop

        sync_task = asyncio.create_task(auto_sync_loop(bot, store, config))
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        if sync_task is not None:
            sync_task.cancel()
        store.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(run())
