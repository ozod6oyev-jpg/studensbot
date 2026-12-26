"""Telegram bot uchun Moodle oqimlari: profil, sinxronizatsiya, kurs daftarlari va fayllar."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from daftar.bot import ui
from daftar.bot.quiz import MOODLE_FAILS, QuizCb, fail_reason
from daftar.bot.quiz import router as quiz_router
from daftar.config import Config
from daftar.moodle import (
    CaptchaBlockedError,
    MoodleAccount,
    MoodleClient,
    MoodleError,
    format_item_notification,
    reveal_secret,
    seal_secret,
    sync_profile,
)
from daftar.store import MoodleCourse, MoodleItem, MoodleProfile, Store

log = logging.getLogger(__name__)


class MoodleSetup(StatesGroup):
    url = State()
    username = State()
    password = State()
    tg_id = State()


class MoodleCb(CallbackData, prefix="mdl"):
    action: str
    """menu | setup | sync | courses | filter | open_course | open_item | delete | delete_yes
    | attach_self | profiles | open_profile | detach | detach_yes (oxirgi beshtasi — faqat bot egasiga)"""
    id: int = 0
    value: str = ""


def is_owner(config: Config, chat_id: int) -> bool:
    """Bot egasi — ALLOWED_CHAT_IDS dagi odam; profil biriktirilganlar ega emas."""
    return chat_id in config.access.ids


async def load_account(base_url: str, username: str, password: str) -> MoodleAccount:
    async with MoodleClient(base_url) as client:
        await client.login(username, password)
        return await client.fetch_account()


def format_account(account: MoodleAccount, username: str, base_url: str) -> str:
    lines = [f"🎓 {account.full_name or username}", f"👤 Login: {username}", f"🌐 {base_url}"]
    if account.details:
        lines.append("")
        lines.extend(f"• {label}: {value}" for label, value in account.details[:12])
    lines.extend(["", f"📚 Kurslar: {len(account.courses)} ta"])
    lines.extend(f"  {i}. {course.fullname}" for i, course in enumerate(account.courses[:20], start=1))
    if len(account.courses) > 20:
        lines.append(f"  … yana {len(account.courses) - 20} ta")
    return "\n".join(lines)[:4000]


async def enter_profile(message: Message, store: Store, config: Config) -> None:
    """/start: chatga biriktirilgan profil bo'lsa, saytga kirib ma'lumotlarini ko'rsatadi."""
    profile = store.moodle_profile(message.chat.id)  # type: ignore[attr-defined]
    if profile is None:
        return
    await message.answer(f"⏳ {profile.full_name or profile.username} profiliga kirilmoqda...")
    markup = _menu_keyboard(profile, is_owner(config, message.chat.id))
    try:
        password = reveal_secret(profile.secret, config.moodle_secret_key)
        account = await load_account(profile.base_url, profile.username, password)
    except MOODLE_FAILS as exc:
        await message.answer(f"❌ Profilga kirib bo'lmadi: {fail_reason(exc)}", reply_markup=markup)
        return
    if account.full_name and account.full_name != profile.full_name:
        profile.full_name = account.full_name
        store.save_moodle_profile(profile)  # type: ignore[attr-defined]
    await message.answer(format_account(account, profile.username, profile.base_url), reply_markup=markup)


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
        f"🎓 {profile.full_name or 'Moodle profili'}",
        f"🌐 Manzil: {profile.base_url}",
        f"👤 ID / Login: {profile.username}",
        f"🎯 Filtr: {filt}",
        f"📚 Saqlangan kurslar: {len(courses)}",
    ]
    if profile.last_error:
        lines.append(f"⚠️ Oxirgi xato: {profile.last_error}")
    return "\n".join(lines)


def _menu_keyboard(profile: MoodleProfile | None, owner: bool = False) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if profile is None:
        kb.button(text="🔐 Profil ulash", callback_data=MoodleCb(action="setup"))
        if owner:
            kb.button(text="👥 Profillar", callback_data=MoodleCb(action="profiles"))
        kb.adjust(1)
        return kb.as_markup()
    next_filter = "all" if profile.subject_filter == "matematika" else "matematika"
    filter_label = "📚 Barcha fanlar" if next_filter == "all" else "📐 Faqat Matematika"
    kb.button(text="🔄 Hozir sinxronlash", callback_data=MoodleCb(action="sync"))
    kb.button(text="📚 Kurslar va daftarlar", callback_data=MoodleCb(action="courses"))
    kb.button(text=filter_label, callback_data=MoodleCb(action="filter", value=next_filter))
    kb.button(text="🔐 Profilni yangilash", callback_data=MoodleCb(action="setup"))
    kb.button(text="🗑 Profilni o'chirish", callback_data=MoodleCb(action="delete"))
    if owner:
        kb.button(text="👥 Profillar", callback_data=MoodleCb(action="profiles"))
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


async def moodle_menu(message: Message, state: FSMContext, store: Store, config: Config) -> None:
    await state.clear()
    profile = store.moodle_profile(message.chat.id)  # type: ignore[attr-defined]
    await message.answer(
        _profile_summary(profile, store, message.chat.id),
        reply_markup=_menu_keyboard(profile, is_owner(config, message.chat.id)),
    )


async def cb_menu(query: CallbackQuery, state: FSMContext, store: Store, config: Config) -> None:
    await state.clear()
    await query.answer()
    if query.message is None:
        return
    profile = store.moodle_profile(query.message.chat.id)  # type: ignore[attr-defined]
    await _edit(
        query.message,
        _profile_summary(profile, store, query.message.chat.id),
        _menu_keyboard(profile, is_owner(config, query.message.chat.id)),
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
    base_url, username = data.get("base_url") or config.moodle_default_url, data["username"]
    await message.answer("⏳ Saytga ulanib, profil tekshirilmoqda...")
    try:
        account = await load_account(base_url, username, password)
    except MOODLE_FAILS as exc:
        await message.answer(
            f"❌ Profil saqlanmadi: {fail_reason(exc)}\n\n"
            f"Parolni qayta yuboring yoki login xato bo'lsa («{username}»), «{ui.L.moodle}» dan boshidan boshlang."
        )
        return
    await message.answer(format_account(account, username, base_url))
    await state.update_data(
        base_url=base_url,
        full_name=account.full_name,
        secret=seal_secret(password, config.moodle_secret_key),
    )
    if not is_owner(config, message.chat.id):
        await _attach(message, state, store, config, message.chat.id)
        return
    await state.set_state(MoodleSetup.tg_id)
    kb = InlineKeyboardBuilder()
    kb.button(text="👤 O'zimga", callback_data=MoodleCb(action="attach_self"))
    await message.answer(
        "🔗 Bu profil kimga biriktirilsin?\n"
        "O'sha odamning Telegram ID raqamini yuboring. U botga /start bossa, shu profilga o'zi kiradi.",
        reply_markup=kb.as_markup(),
    )


async def _attach(message: Message, state: FSMContext, store: Store, config: Config, tg_id: int) -> None:
    """Tekshirilgan profilni Telegram ID ga biriktiradi va o'sha odamga botni ochadi."""
    data = await state.get_data()
    await state.clear()
    old = store.moodle_profile(tg_id)  # type: ignore[attr-defined]
    if old is not None and (old.username, old.base_url) != (data["username"], data["base_url"]):
        store.delete_moodle_profile(tg_id)  # type: ignore[attr-defined]  # eski hisobning kurs va testlari aralashmasin
        old = None
    profile = MoodleProfile(
        chat_id=tg_id,
        base_url=data["base_url"],
        username=data["username"],
        secret=data["secret"],
        subject_filter=old.subject_filter if old else "matematika",
        full_name=data["full_name"],
    )
    store.save_moodle_profile(profile)  # type: ignore[attr-defined]
    if tg_id == message.chat.id:
        await message.answer(
            "✅ Profil sizga biriktirildi. Endi «🔄 Hozir sinxronlash» tugmasini bosing.",
            reply_markup=_menu_keyboard(profile, is_owner(config, tg_id)),
        )
        return
    if not is_owner(config, tg_id):
        store.add_member(tg_id, added_by=message.chat.id)
    kb = InlineKeyboardBuilder()
    kb.button(text="👥 Profillar", callback_data=MoodleCb(action="profiles"))
    await message.answer(
        f"✅ {profile.full_name or profile.username} profili {tg_id} ga biriktirildi.\n"
        "Endi shu odam botga /start bossa, o'z profiliga kiradi.",
        reply_markup=kb.as_markup(),
    )


async def got_tg_id(message: Message, state: FSMContext, store: Store, config: Config) -> None:
    raw = (message.text or "").strip()
    if not re.fullmatch(r"[1-9]\d{3,14}", raw):
        await message.answer("Telegram ID faqat raqamlardan iborat, masalan 123456789. Qaytadan yuboring:")
        return
    tg_id, data = int(raw), await state.get_data()
    old = store.moodle_profile(tg_id)  # type: ignore[attr-defined]
    if old is not None and old.username != data["username"] and data.get("replace_id") != tg_id:
        await state.update_data(replace_id=tg_id)
        await message.answer(
            f"⚠️ {tg_id} ga allaqachon {old.full_name or old.username} profili biriktirilgan.\n"
            "Almashtirish uchun shu ID ni yana bir marta yuboring yoki boshqa ID yozing."
        )
        return
    await _attach(message, state, store, config, tg_id)


async def cb_attach_self(query: CallbackQuery, state: FSMContext, store: Store, config: Config) -> None:
    await query.answer()
    if isinstance(query.message, Message) and await state.get_state() == MoodleSetup.tg_id.state:
        await _attach(query.message, state, store, config, query.message.chat.id)


async def cb_profiles(query: CallbackQuery, state: FSMContext, store: Store, config: Config) -> None:
    await query.answer()
    if query.message is None or not is_owner(config, query.message.chat.id):
        return
    await state.clear()
    kb = InlineKeyboardBuilder()
    profiles = store.moodle_profiles_enabled()  # type: ignore[attr-defined]
    for profile in profiles[:80]:
        kb.button(
            text=f"{profile.full_name or profile.username} · {profile.chat_id}"[:60],
            callback_data=MoodleCb(action="open_profile", id=profile.chat_id),
        )
    kb.button(text="➕ Profil qo'shish", callback_data=MoodleCb(action="setup"))
    kb.button(text="⬅️ Moodle", callback_data=MoodleCb(action="menu"))
    kb.adjust(1)
    await _edit(query.message, f"👥 Biriktirilgan profillar: {len(profiles)} ta", kb.as_markup())


async def cb_open_profile(query: CallbackQuery, callback_data: MoodleCb, store: Store, config: Config) -> None:
    await query.answer()
    if query.message is None or not is_owner(config, query.message.chat.id):
        return
    profile = store.moodle_profile(callback_data.id)  # type: ignore[attr-defined]
    if profile is None:
        return
    sure = callback_data.action == "detach"
    kb = InlineKeyboardBuilder()
    if sure:
        kb.button(text="Ha, uzish", callback_data=MoodleCb(action="detach_yes", id=profile.chat_id))
    else:
        kb.button(text="🗑 Uzish", callback_data=MoodleCb(action="detach", id=profile.chat_id))
    kb.button(text="⬅️ Profillar", callback_data=MoodleCb(action="profiles"))
    kb.adjust(1)
    text = f"{_profile_summary(profile, store, profile.chat_id)}\n🔗 Telegram ID: {profile.chat_id}"
    if sure:
        text += "\n\nProfil o'chiriladi va bu odam botga kira olmay qoladi. Uzilsinmi?"
    await _edit(query.message, text, kb.as_markup())


async def cb_detach_yes(
    query: CallbackQuery, callback_data: MoodleCb, state: FSMContext, store: Store, config: Config
) -> None:
    if query.message is None or not is_owner(config, query.message.chat.id):
        await query.answer()
        return
    store.delete_moodle_profile(callback_data.id)  # type: ignore[attr-defined]
    store.remove_member(callback_data.id)
    await cb_profiles(query, state, store, config)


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
    r.message.register(got_tg_id, MoodleSetup.tg_id, F.text, ~F.text.in_(ui.MENU_LABELS))
    r.callback_query.register(cb_attach_self, MoodleCb.filter(F.action == "attach_self"))
    r.callback_query.register(cb_profiles, MoodleCb.filter(F.action == "profiles"))
    r.callback_query.register(cb_open_profile, MoodleCb.filter(F.action.in_({"open_profile", "detach"})))
    r.callback_query.register(cb_detach_yes, MoodleCb.filter(F.action == "detach_yes"))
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
