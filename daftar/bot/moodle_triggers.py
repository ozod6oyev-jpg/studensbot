"""Avtomatik triggerlar: Moodle'ni o'zi tekshirib turish, muddat yaqinlashganda eslatish, yangi yil tabrigi.

Har daqiqada bir aylanadi; holat bazada saqlanadi, shuning uchun bot qayta ishga tushsa ham
eslatma takrorlanmaydi va tekshiruv vaqti yo'qolmaydi.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from daftar.bot.moodle import SYNCING, load_boards
from daftar.bot.moodle_board import MoodleCb, board_keyboard, board_text
from daftar.bot.moodle_days import Task, by_days, start_button, task_lines
from daftar.bot.quiz import get_session
from daftar.config import Config
from daftar.moodle import MoodleLoginError, sync_profile
from daftar.moodle.dates import TASHKENT
from daftar.store import MoodleProfile, Store

log = logging.getLogger(__name__)

TICK_SECONDS = 60
REMIND_HOURS = (3, 24)
"""Muddatga shuncha soat qolganda eslatiladi (kichigidan kattasiga)."""
MAX_REMINDED = 12


def is_quiet(now: datetime) -> bool:
    """Tunda bir kunlik eslatma ertalabgacha kutadi, boshqa xabarlar ovozsiz boradi."""
    return now.hour >= 23 or now.hour < 8


def new_year_text(year: int, name: str) -> str:
    return (
        f"🎄✨ Yangi yil muborak{f', {name}' if name else ''}! ✨🎄\n\n"
        f"{year}-yil sizga sog'lik, omad va a'lo baholar olib kelsin.\n"
        "Har bir topshiriq o'z vaqtida bitsin, har bir imtihon yengil o'tsin! 🎓\n\n"
        "Hurmat bilan, daftar botingiz 📓"
    )


class Triggers:
    def __init__(self, bot: Bot, store: Store, config: Config) -> None:
        self.bot, self.store, self.config = bot, store, config
        self._tried: dict[int, float] = {}
        self._rejected: dict[int, str] = {}
        """chat -> sayt rad etgan parol (shifrlangan): o'zgarmaguncha qayta urinilmaydi, hisob bloklanmasin."""

    async def run(self) -> None:
        while True:
            try:
                await self.tick(datetime.now(TASHKENT))
            except Exception:
                log.exception("Trigger aylanishida xato")
            await asyncio.sleep(TICK_SECONDS)

    async def tick(self, now: datetime) -> None:
        if (now.month, now.day) == (1, 1):
            await self._greet(now)
        for profile in self.store.moodle_profiles_enabled():  # type: ignore[attr-defined]
            if self._sync_due(profile, now):
                await self._sync(profile, now)
            await self._remind(profile.chat_id, now)

    async def _send(self, chat_id: int, text: str, markup: InlineKeyboardMarkup | None, now: datetime) -> None:
        try:
            await self.bot.send_message(chat_id, text, reply_markup=markup, disable_notification=is_quiet(now))
        except (TelegramForbiddenError, TelegramBadRequest) as exc:
            log.info("Xabar yetmadi (%s): %s", chat_id, exc)  # odam botni hali boshlamagan yoki to'xtatgan

    async def _greet(self, now: datetime) -> None:
        """1-yanvar kirishi bilan (Toshkent vaqti) botning hamma foydalanuvchisiga o'z ismi bilan, yiliga bir marta."""
        profiles = {p.chat_id: p for p in self.store.moodle_profiles_enabled()}  # type: ignore[attr-defined]
        key = f"new-year-{now.year}"
        owners = {i for i in self.config.access.ids if i > 0}
        for chat_id in sorted(owners | set(self.store.members()) | profiles.keys()):
            if self.store.was_sent(chat_id, key):
                continue
            name = await self._first_name(chat_id, profiles.get(chat_id))
            await self._send(chat_id, new_year_text(now.year, name), None, now)
            self.store.mark_sent(chat_id, key)

    async def _first_name(self, chat_id: int, profile: MoodleProfile | None) -> str:
        """Moodle'dagi ismi («BUNYODBEK HAMID ...» → «Bunyodbek»), bo'lmasa Telegram'dagi ismi."""
        if profile is not None and profile.full_name.strip():
            return profile.full_name.split()[0].capitalize()
        try:
            return (getattr(await self.bot.get_chat(chat_id), "first_name", None) or "").strip()[:60]
        except (TelegramForbiddenError, TelegramBadRequest):
            return ""

    def _sync_due(self, profile: MoodleProfile, now: datetime) -> bool:
        chat_id = profile.chat_id
        if not self.config.moodle_sync_minutes or chat_id in SYNCING or get_session(chat_id) is not None:
            return False
        if self._rejected.get(chat_id) == profile.secret:
            return False
        last = max(profile.last_sync_at or 0.0, self._tried.get(chat_id, 0.0))
        return now.timestamp() - last >= self.config.moodle_sync_minutes * 60

    async def _sync(self, profile: MoodleProfile, now: datetime) -> None:
        chat_id = profile.chat_id
        self._tried[chat_id] = now.timestamp()
        SYNCING.add(chat_id)
        try:
            result = await sync_profile(
                self.store,
                profile,
                files_dir=self.config.moodle_files_dir,
                secret_key=self.config.moodle_secret_key,
                gemini_api_key=self.config.gemini_api_key,
                gemini_model=self.config.gemini_model,
                reuse_files=True,
            )
        except MoodleLoginError as exc:
            self._rejected[chat_id] = profile.secret
            text = f"⚠️ Avtomatik tekshiruv to'xtadi: {exc}\n«🎓 Moodle → 🔐 Profilni yangilash» dan parolni qayta kiriting."
            await self._send(chat_id, text, None, now)
            return
        except Exception as exc:
            log.warning("Moodle avto-tekshiruv xatosi (%s): %s", chat_id, exc)
            return
        finally:
            SYNCING.discard(chat_id)
        if result.new_items:
            fresh = {course.moodle_course_id for course, _ in result.new_items}
            boards = [b for b in load_boards(self.store, chat_id)[0] if b.course.moodle_course_id in fresh]
            header = f"🔔 Yangi topshiriq va testlar: {len(result.new_items)} ta"
            await self._send(chat_id, board_text(boards, header), board_keyboard(boards), now)

    async def _remind(self, chat_id: int, now: datetime) -> None:
        due: list[tuple[Task, int]] = []
        for tasks in by_days(load_boards(self.store, chat_id)[0], now).values():
            for task in tasks:
                left = task[2] - now
                hours = next((h for h in REMIND_HOURS if left <= timedelta(hours=h)), None)
                if hours is None or (hours == max(REMIND_HOURS) and is_quiet(now)):
                    continue
                if not self.store.was_reminded(chat_id, task[1].moodle_item_id, task[2].isoformat(), hours):
                    due.append((task, hours))
        if not due:
            return
        lines, kb = ["⏰ Muddat yaqinlashdi!"], InlineKeyboardBuilder()
        for number, (task, _) in enumerate(due[:MAX_REMINDED], start=1):
            lines.extend(["", *task_lines(number, task, now)])
            start_button(kb, number, task[1], now)
        if len(due) > MAX_REMINDED:
            lines.extend(["", f"… yana {len(due) - MAX_REMINDED} ta"])
        lines.extend(["", "▶️ Hozir boshlash uchun bosing 👇"])
        kb.button(text="📅 Barcha kunlar", callback_data=MoodleCb(action="days"))
        kb.adjust(1)
        await self._send(chat_id, "\n".join(lines)[:4000], kb.as_markup(), now)
        for task, hours in due:
            self.store.mark_reminded(chat_id, task[1].moodle_item_id, task[2].isoformat(), hours)
