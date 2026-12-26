"""Telegram bot uchun Moodle oqimlari: profil, sinxronizatsiya, kurs daftarlari va fayllar."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from daftar.bot import ui
from daftar.bot.quiz import QuizCb
from daftar.bot.quiz import router as quiz_router
from daftar.config import Config
from daftar.moodle import (
    CaptchaBlockedError,
    MoodleError,
    format_item_notification,
    seal_secret,
    sync_profile,
)
from daftar.store import MoodleCourse, MoodleItem, MoodleProfile, Store

log = logging.getLogger(__name__)


class MoodleSetup(StatesGroup):
    url = State()
    username = State()
    password = State()


class MoodleCb(CallbackData, prefix="mdl"):
    action: str
    """menu | setup | sync | courses | filter | open_course | open_item | delete | delete_yes"""
    id: int = 0
    value: str = ""


def _profile_summary(profile: MoodleProfile | None, store: Store, chat_id: int) -> str:
    if profile is None:
        return "\n".join(
            [
                "🎓 Moodle profili hali ulanmagan.",
                "",
                "Ulangandan keyin bot:",
                "• kurslarni va har biri uchun alohida 96 varaqli daftar yaratadi;",
                "• topshiriqlar, muddatlar va biriktirilgan fayllarni yuklab beradi;",
                "• Gemini AI bilan vazifa mazmunini qisqa tahlil qilib beradi.",
            ]
        )
    courses = store.moodle_courses(chat_id)  # type: ignore[attr-defined]
    filt = "Matematika" if profile.subject_filter == "matematika" else (
        "Barcha fanlar" if profile.subject_filter in ("all", "*") else profile.subject_filter
    )
    lines = [
        "🎓 Moodle profili",
        f"🌐 Manzil: {profile.base_url}",
        f"👤 ID / Login: {profile.username}",
        f"🎯 Filtr: {filt}",
        f"📚 Saqlangan kurslar: {len(courses)}",
    ]
    if profile.last_error:
        lines.append(f"⚠️ Oxirgi xato: {profile.last_error}")
    return "\n".join(lines)


def _menu_keyboard(profile: MoodleProfile | None) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if profile is None:
        kb.button(text="🔐 Profil ulash", callback_data=MoodleCb(action="setup"))
        kb.adjust(1)
        return kb.as_markup()
    next_filter = "all" if profile.subject_filter == "matematika" else "matematika"
    filter_label = "📚 Barcha fanlar" if next_filter == "all" else "📐 Faqat Matematika"
    kb.button(text="🔄 Hozir sinxronlash", callback_data=MoodleCb(action="sync"))
    kb.button(text="📚 Kurslar va daftarlar", callback_data=MoodleCb(action="courses"))
    kb.button(text=filter_label, callback_data=MoodleCb(action="filter", value=next_filter))
    kb.button(text="🔐 Profilni yangilash", callback_data=MoodleCb(action="setup"))
    kb.button(text="🗑 Profilni o'chirish", callback_data=MoodleCb(action="delete"))
    kb.adjust(2, 2, 1)
    return kb.as_markup()


def _courses_keyboard(courses: list[MoodleCourse]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for course in courses[:20]:
        mark = "📓 " if course.notebook_id else "📘 "
        kb.button(
            text=f"{mark}{course.fullname[:32]}",
            callback_data=MoodleCb(action="open_course", id=course.moodle_course_id),
        )
    kb.button(text="⬅️ Moodle", callback_data=MoodleCb(action="menu"))
    kb.adjust(1)
    return kb.as_markup()


def _course_keyboard(course: MoodleCourse, items: list[MoodleItem]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if course.notebook_id:
        kb.button(text="📓 Kurs daftarini ochish", callback_data=ui.Book(action="open", id=course.notebook_id))
    for item in items[:15]:
        icon = "📝" if item.kind == "assign" else "🧪" if item.kind == "quiz" else "📄"
        kb.button(
            text=f"{icon} {item.title[:30]}",
            callback_data=MoodleCb(action="open_item", id=item.moodle_item_id),
        )
    kb.button(text="⬅️ Kurslar", callback_data=MoodleCb(action="courses"))
    kb.adjust(1)
    return kb.as_markup()


async def _edit(message: Message, text: str, markup: InlineKeyboardMarkup | None = None) -> None:
    with contextlib.suppress(TelegramBadRequest):
        await message.edit_text(text, reply_markup=markup)


async def send_item_with_files(bot: Bot, chat_id: int, course: MoodleCourse, item: MoodleItem) -> None:
    markup: InlineKeyboardMarkup | None = None
    if item.kind == "quiz":
        kb = InlineKeyboardBuilder()
        kb.button(
            text="🧪 Testni chatda yechish",
            callback_data=QuizCb(action="start", item_id=item.moodle_item_id),
        )
        kb.adjust(1)
        markup = kb.as_markup()
    await bot.send_message(chat_id, format_item_notification(course, item), reply_markup=markup)
    for att in item.attachments[:5]:
        if not att.local_path:
            continue
        path = Path(att.local_path)
        if path.is_file():
            with contextlib.suppress(Exception):
                await bot.send_document(chat_id, FSInputFile(path, filename=att.name), caption=att.name)


async def moodle_menu(message: Message, state: FSMContext, store: Store) -> None:
    await state.clear()
    profile = store.moodle_profile(message.chat.id)  # type: ignore[attr-defined]
    await message.answer(
        _profile_summary(profile, store, message.chat.id),
        reply_markup=_menu_keyboard(profile),
    )


async def cb_menu(query: CallbackQuery, state: FSMContext, store: Store) -> None:
    await state.clear()
    await query.answer()
    if query.message is None:
        return
    profile = store.moodle_profile(query.message.chat.id)  # type: ignore[attr-defined]
    await _edit(
        query.message,
        _profile_summary(profile, store, query.message.chat.id),
        _menu_keyboard(profile),
    )


async def cb_setup(query: CallbackQuery, state: FSMContext, config: Config) -> None:
    await query.answer()
    if query.message is None:
        return
    await state.set_state(MoodleSetup.url)
    await _edit(
        query.message,
        "🌐 Moodle manzilini yuboring (standart uchun `.` yuboring):\n"
        f"Masalan: {config.moodle_default_url}",
    )


async def got_url(message: Message, state: FSMContext, config: Config) -> None:
    raw = (message.text or "").strip()
    url = config.moodle_default_url if raw in (".", "-", "") else raw.rstrip("/")
    if not url.startswith(("https://", "http://")):
        url = "https://" + url
    await state.update_data(base_url=url)
    await state.set_state(MoodleSetup.username)
    await message.answer("👤 Moodle login yoki ID raqamingizni yuboring:")


async def got_username(message: Message, state: FSMContext) -> None:
    username = (message.text or "").strip()
    if not username:
        await message.answer("Login bo'sh bo'lmasin. Qaytadan yuboring:")
        return
    await state.update_data(username=username)
    await state.set_state(MoodleSetup.password)
    await message.answer(
        "🔑 Moodle parolingizni yuboring (xavfsizlik uchun xabaringiz o'chiriladi):"
    )


async def got_password(message: Message, state: FSMContext, store: Store, config: Config) -> None:
    password = message.text or ""
    with contextlib.suppress(TelegramBadRequest):
        await message.delete()
    if not password:
        await message.answer("Parol bo'sh bo'lmasin. Qaytadan yuboring:")
        return
    data = await state.get_data()
    await state.clear()
    profile = MoodleProfile(
        chat_id=message.chat.id,
        base_url=data.get("base_url") or config.moodle_default_url,
        username=data["username"],
        secret=seal_secret(password, config.moodle_secret_key),
        subject_filter="matematika",
        enabled=True,
    )
    store.save_moodle_profile(profile)  # type: ignore[attr-defined]
    await message.answer(
        "✅ Moodle profili saqlandi (filtr: Matematika).\n"
        "Endi «🔄 Hozir sinxronlash» tugmasini bosing.",
        reply_markup=_menu_keyboard(profile),
    )


async def cb_filter(query: CallbackQuery, callback_data: MoodleCb, store: Store) -> None:
    await query.answer()
    if query.message is None:
        return
    profile = store.moodle_profile(query.message.chat.id)  # type: ignore[attr-defined]
    if profile is None:
        return
    profile.subject_filter = "all" if callback_data.value == "all" else "matematika"
    store.save_moodle_profile(profile)  # type: ignore[attr-defined]
    await _edit(
        query.message,
        _profile_summary(profile, store, query.message.chat.id),
        _menu_keyboard(profile),
    )


async def cb_sync(query: CallbackQuery, store: Store, config: Config, bot: Bot) -> None:
    await query.answer("Sinxronlanmoqda...")
    if query.message is None:
        return
    chat_id = query.message.chat.id
    profile = store.moodle_profile(chat_id)  # type: ignore[attr-defined]
    if profile is None:
        await _edit(query.message, "Avval Moodle profilini ulang.", _menu_keyboard(None))
        return
    await _edit(query.message, "⏳ Moodle tekshirilmoqda...")
    try:
        result = await sync_profile(
            store,
            profile,
            files_dir=config.moodle_files_dir,
            secret_key=config.moodle_secret_key,
            gemini_api_key=config.gemini_api_key,
            gemini_model=config.gemini_model,
        )
    except CaptchaBlockedError as exc:
        await _edit(query.message, f"🛑 {exc}", _menu_keyboard(profile))
        return
    except (MoodleError, ValueError) as exc:
        await _edit(query.message, f"❌ Sinxronlash xatosi: {exc}", _menu_keyboard(profile))
        return

    lines = [
        "✅ Sinxronlash yakunlandi!",
        f"• Kurslar: {result.courses_synced}",
        f"• Yangi 96 varaqli daftarlar: {len(result.notebooks_created)}",
        f"• Yangi topshiriq/testlar: {len(result.new_items)}",
    ]
    if result.errors:
        lines.append(f"• Ogohlantirishlar: {len(result.errors)}")
    await _edit(query.message, "\n".join(lines), _menu_keyboard(profile))
    for course, item in result.new_items:
        await send_item_with_files(bot, chat_id, course, item)


async def cb_courses(query: CallbackQuery, store: Store) -> None:
    await query.answer()
    if query.message is None:
        return
    courses = store.moodle_courses(query.message.chat.id)  # type: ignore[attr-defined]
    if not courses:
        await _edit(
            query.message,
            "Hali kurslar yuklanmagan. Avval sinxronlang.",
            _menu_keyboard(store.moodle_profile(query.message.chat.id)),  # type: ignore[attr-defined]
        )
        return
    await _edit(query.message, "📚 Moodle kurslari:", _courses_keyboard(courses))


async def cb_open_course(query: CallbackQuery, callback_data: MoodleCb, store: Store) -> None:
    await query.answer()
    if query.message is None:
        return
    chat_id = query.message.chat.id
    course = store.moodle_course(chat_id, callback_data.id)  # type: ignore[attr-defined]
    if course is None:
        return
    items = store.moodle_items(chat_id, course.moodle_course_id)  # type: ignore[attr-defined]
    lines = [f"📘 {course.fullname}"]
    if course.notebook_id:
        lines.append("📓 Alohida 96 varaqli daftar biriktirilgan.")
    lines.append(f"📌 Topshiriq/testlar soni: {len(items)}")
    await _edit(query.message, "\n".join(lines), _course_keyboard(course, items))


async def cb_open_item(query: CallbackQuery, callback_data: MoodleCb, store: Store, bot: Bot) -> None:
    await query.answer()
    if query.message is None:
        return
    chat_id = query.message.chat.id
    item = store.moodle_item(chat_id, callback_data.id)  # type: ignore[attr-defined]
    if item is None:
        return
    course = store.moodle_course(chat_id, item.moodle_course_id)  # type: ignore[attr-defined]
    if course is None:
        return
    await send_item_with_files(bot, chat_id, course, item)


async def cb_delete(query: CallbackQuery) -> None:
    await query.answer()
    if query.message is None:
        return
    kb = InlineKeyboardBuilder()
    kb.button(text="Ha, o'chirish", callback_data=MoodleCb(action="delete_yes"))
    kb.button(text="Bekor qilish", callback_data=MoodleCb(action="menu"))
    kb.adjust(2)
    await _edit(
        query.message,
        "🗑 Moodle profili va unga bog'liq topshiriqlar tarixini o'chirasizmi? "
        "(Yaratilgan daftarlar saqlanib qoladi.)",
        kb.as_markup(),
    )


async def cb_delete_yes(query: CallbackQuery, store: Store) -> None:
    await query.answer("O'chirildi")
    if query.message is None:
        return
    store.delete_moodle_profile(query.message.chat.id)  # type: ignore[attr-defined]
    await _edit(query.message, _profile_summary(None, store, query.message.chat.id), _menu_keyboard(None))


def router() -> Router:
    r = Router(name="moodle")
    r.message.register(moodle_menu, F.text == ui.L.moodle)
    r.message.register(got_url, MoodleSetup.url, F.text, ~F.text.in_(ui.MENU_LABELS))
    r.message.register(got_username, MoodleSetup.username, F.text, ~F.text.in_(ui.MENU_LABELS))
    r.message.register(got_password, MoodleSetup.password, F.text, ~F.text.in_(ui.MENU_LABELS))
    r.callback_query.register(cb_menu, MoodleCb.filter(F.action == "menu"))
    r.callback_query.register(cb_setup, MoodleCb.filter(F.action == "setup"))
    r.callback_query.register(cb_filter, MoodleCb.filter(F.action == "filter"))
    r.callback_query.register(cb_sync, MoodleCb.filter(F.action == "sync"))
    r.callback_query.register(cb_courses, MoodleCb.filter(F.action == "courses"))
    r.callback_query.register(cb_open_course, MoodleCb.filter(F.action == "open_course"))
    r.callback_query.register(cb_open_item, MoodleCb.filter(F.action == "open_item"))
    r.callback_query.register(cb_delete, MoodleCb.filter(F.action == "delete"))
    r.callback_query.register(cb_delete_yes, MoodleCb.filter(F.action == "delete_yes"))
    r.include_router(quiz_router())
    return r


async def auto_sync_loop(bot: Bot, store: Store, config: Config) -> None:
    """`MOODLE_SYNC_MINUTES > 0` bo'lsa, yangi topshiriqlarni fonda tekshirib boradi."""
    interval = max(1, config.moodle_sync_minutes) * 60
    while True:
        await asyncio.sleep(interval)
        for profile in store.moodle_profiles_enabled():  # type: ignore[attr-defined]
            try:
                result = await sync_profile(
                    store,
                    profile,
                    files_dir=config.moodle_files_dir,
                    secret_key=config.moodle_secret_key,
                    gemini_api_key=config.gemini_api_key,
                    gemini_model=config.gemini_model,
                )
                for course, item in result.new_items:
                    await send_item_with_files(bot, profile.chat_id, course, item)
            except Exception as exc:
                log.warning("Moodle avto-sinx xatosi (%s): %s", profile.chat_id, exc)
