"""Telegram chat ichida inline tugmalar bilan Moodle testini ishlash.

Savollar Moodle'dan yuklanadi, javoblarni foydalanuvchi o'zi inline tugmalar orqali
tanlaydi, tizim esa foydalanuvchi tanlagan javoblarni Moodle'ga kiritadi va natijani
chatga chiqaradi.
"""

from __future__ import annotations

import contextlib
import logging
from dataclasses import dataclass, field

import aiohttp
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from daftar.bot import ui
from daftar.config import Config
from daftar.moodle import (
    CaptchaBlockedError,
    MoodleClient,
    MoodleError,
    QuizConfirmNeeded,
    QuizPage,
    QuizQuestion,
    reveal_secret,
)
from daftar.store import Store

log = logging.getLogger(__name__)

_LETTERS = "ABCDEFGHIJ"
MOODLE_FAILS = (MoodleError, ValueError, aiohttp.ClientError, TimeoutError)
_PHOTO_TYPES = ("image/png", "image/jpeg", "image/webp")


def fail_reason(exc: Exception) -> str:
    return str(exc) if isinstance(exc, (MoodleError, ValueError)) else "Moodle bilan aloqa uzildi, qayta urinib ko'ring."


class QuizAnswer(StatesGroup):
    text = State()
    """Savol javobi matn bo'lib yozilishi kutilmoqda (`slot` — holat ma'lumotida)."""


class QuizCb(CallbackData, prefix="qz"):
    action: str
    """start | start_yes | pick | write | next | finish | finish_yes | back | cancel"""
    item_id: int = 0
    slot: str = ""
    idx: int = 0


@dataclass
class ActiveQuizSession:
    chat_id: int
    item_id: int
    title: str
    quiz_url: str
    page: QuizPage
    answers: dict[str, list[str]] = field(default_factory=dict)
    """slot -> tanlangan qiymatlar (radio: [value], checkbox: ['name:value', ...], yoziladigan: [matn])"""
    busy: bool = False
    """Moodle'ga so'rov ketmoqda — tugma ikki marta bosilsa, ikkinchi so'rov yuborilmaydi."""


# Faol test sessiyalari (chat_id -> ActiveQuizSession)
_SESSIONS: dict[int, ActiveQuizSession] = {}


def get_session(chat_id: int) -> ActiveQuizSession | None:
    return _SESSIONS.get(chat_id)


def clear_session(chat_id: int) -> None:
    _SESSIONS.pop(chat_id, None)


def _question_key(q: QuizQuestion, idx: int) -> str:
    opt = q.options[idx]
    return f"{opt.name}:{opt.value}" if q.is_multi else opt.value


def _is_selected(session: ActiveQuizSession, q: QuizQuestion, idx: int) -> bool:
    chosen = session.answers.get(q.slot, [])
    return _question_key(q, idx) in chosen


def _seed_checked_answers(page: QuizPage, answers: dict[str, list[str]]) -> None:
    for q in page.questions:
        if q.slot in answers:
            continue
        if q.text_name:
            if q.text_value:
                answers[q.slot] = [q.text_value]
            continue
        selected = [
            f"{opt.name}:{opt.value}" if q.is_multi else opt.value
            for opt in q.options
            if opt.checked
        ]
        if selected:
            answers[q.slot] = selected


def format_question(q: QuizQuestion) -> str:
    kind_note = " (bir nechta tanlash mumkin)" if q.is_multi else ""
    lines = [f"❓ {q.number}-savol{kind_note}", q.text or "(savol matni ko'rinmadi)", ""]
    for i, opt in enumerate(q.options):
        letter = _LETTERS[i] if i < len(_LETTERS) else str(i + 1)
        lines.append(f"{letter}) {opt.label}")
    return "\n".join(lines)[:4000]


def question_keyboard(session: ActiveQuizSession, q: QuizQuestion) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for i in range(len(q.options)):
        letter = _LETTERS[i] if i < len(_LETTERS) else str(i + 1)
        selected = _is_selected(session, q, i)
        kb.button(
            text=f"✅ {letter}" if selected else letter,
            callback_data=QuizCb(action="pick", item_id=session.item_id, slot=q.slot, idx=i),
        )
    if q.text_name:
        written = session.answers.get(q.slot)
        kb.button(
            text=f"✅ {written[0][:40]}" if written else "✍️ Javob yozish",
            callback_data=QuizCb(action="write", item_id=session.item_id, slot=q.slot),
        )
    kb.adjust(4)
    return kb.as_markup()


def nav_keyboard(session: ActiveQuizSession) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if session.page.is_summary:
        kb.button(
            text="✅ Yakunlash va yuborish",
            callback_data=QuizCb(action="finish", item_id=session.item_id),
        )
    else:
        next_label = "➡️ Keyingi sahifa (saqlash)" if session.page.has_next else "🏁 Saqlash va yakunlash"
        kb.button(text=next_label, callback_data=QuizCb(action="next", item_id=session.item_id))
    kb.button(text="❌ Yopish", callback_data=QuizCb(action="cancel", item_id=session.item_id))
    kb.adjust(1)
    return kb.as_markup()


def _nav_text(session: ActiveQuizSession) -> str:
    page = session.page
    if page.is_summary:
        return (
            f"📋 {session.title}\n\n"
            "Barcha sahifalar saqlandi. Testni yakunlab Moodle'ga yuborish uchun "
            "«✅ Yakunlash va yuborish» tugmasini bosing."
        )
    total = len(page.page_urls)
    page_info = f"{page.page + 1}/{total}" if total > 1 else f"{page.page + 1}"
    answered = sum(1 for q in page.questions if session.answers.get(q.slot))
    return (
        f"🧪 {session.title}\n"
        f"📄 Sahifa: {page_info} | Savollar: {len(page.questions)} ta (tanlangan: {answered}/{len(page.questions)})\n"
        "Har savol ostidagi tugmalardan javobingizni tanlang, so'ng pastdagi tugmani bosing."
    )


async def _send_images(bot: Bot, chat_id: int, q: QuizQuestion) -> None:
    for image in q.images:
        caption = f"🖼 {q.number}-savol, {image.number}-rasm"
        if image.data is None:
            link = "" if image.url.startswith("data:") else f"\n{image.url[:500]}"
            await bot.send_message(chat_id, f"⚠️ {caption} yuklanmadi.{link}")
            continue
        extension = image.mime_type.removeprefix("image/").split("+")[0] or "img"
        file = BufferedInputFile(image.data, filename=f"rasm-{q.number}-{image.number}.{extension}")
        if image.mime_type in _PHOTO_TYPES:
            try:
                await bot.send_photo(chat_id, file, caption=caption)
                continue
            except TelegramBadRequest:
                log.info("Rasm surat sifatida qabul qilinmadi, fayl bo'lib yuboriladi")
        await bot.send_document(chat_id, file, caption=caption)


async def send_quiz_page(bot: Bot, chat_id: int, session: ActiveQuizSession) -> None:
    _seed_checked_answers(session.page, session.answers)
    if not session.page.is_summary:
        for q in session.page.questions:
            await _send_images(bot, chat_id, q)
            if q.options or q.text_name:
                await bot.send_message(chat_id, format_question(q), reply_markup=question_keyboard(session, q))
            else:
                note = "\n⚠️ Bu turdagi savolga chatda javob berib bo'lmaydi — Moodle saytida javob bering."
                await bot.send_message(chat_id, format_question(q) + note)
    await bot.send_message(chat_id, _nav_text(session), reply_markup=nav_keyboard(session))


async def _open_client(store: Store, config: Config, chat_id: int) -> tuple[MoodleClient, str, str]:
    profile = store.moodle_profile(chat_id)  # type: ignore[attr-defined]
    if profile is None:
        raise MoodleError("Avval Moodle profilini ulang.")
    password = reveal_secret(profile.secret, config.moodle_secret_key)
    client = MoodleClient(profile.base_url)
    return client, profile.username, password


async def cb_start(
    query: CallbackQuery, callback_data: QuizCb, store: Store, config: Config, bot: Bot
) -> None:
    await query.answer("Test ochilmoqda...")
    if query.message is None:
        return
    chat_id = query.message.chat.id
    item = store.moodle_item(chat_id, callback_data.item_id)  # type: ignore[attr-defined]
    if item is None or not item.url:
        await bot.send_message(chat_id, "Test topilmadi.")
        return

    try:
        client, username, password = await _open_client(store, config, chat_id)
        async with client:
            await client.login(username, password)
            page = await client.start_or_resume_quiz(item.url, confirmed=callback_data.action == "start_yes")
    except CaptchaBlockedError as exc:
        await bot.send_message(chat_id, f"🛑 {exc}")
        return
    except QuizConfirmNeeded as exc:
        kb = InlineKeyboardBuilder()
        kb.button(text="⏱ Ha, boshlash", callback_data=QuizCb(action="start_yes", item_id=item.moodle_item_id))
        kb.button(text="Hozir emas", callback_data=QuizCb(action="cancel", item_id=item.moodle_item_id))
        kb.adjust(1)
        await bot.send_message(
            chat_id,
            f"⏱ {item.title}\n\nMoodle ogohlantirishi:\n{exc}\n\nBoshlasangiz, vaqt hisobi ketadi. Boshlaymizmi?",
            reply_markup=kb.as_markup(),
        )
        return
    except MOODLE_FAILS as exc:
        await bot.send_message(chat_id, f"❌ Test ochilmadi: {fail_reason(exc)}")
        return

    session = ActiveQuizSession(
        chat_id=chat_id,
        item_id=item.moodle_item_id,
        title=item.title,
        quiz_url=item.url,
        page=page,
    )
    _SESSIONS[chat_id] = session
    await send_quiz_page(bot, chat_id, session)


async def cb_pick(query: CallbackQuery, callback_data: QuizCb) -> None:
    if query.message is None:
        await query.answer()
        return
    session = _SESSIONS.get(query.message.chat.id)
    if session is None or session.item_id != callback_data.item_id:
        await query.answer("Test sessiyasi yopilgan. Qaytadan oching.", show_alert=True)
        return
    question = next((q for q in session.page.questions if q.slot == callback_data.slot), None)
    if question is None or not (0 <= callback_data.idx < len(question.options)):
        await query.answer()
        return

    key = _question_key(question, callback_data.idx)
    if question.is_multi:
        current = list(session.answers.get(question.slot, []))
        if key in current:
            current.remove(key)
        else:
            current.append(key)
        session.answers[question.slot] = current
    else:
        session.answers[question.slot] = [key]

    await query.answer("Tanlandi")
    with contextlib.suppress(TelegramBadRequest):
        if isinstance(query.message, Message):
            await query.message.edit_reply_markup(reply_markup=question_keyboard(session, question))


async def cb_write(query: CallbackQuery, callback_data: QuizCb, state: FSMContext, bot: Bot) -> None:
    await query.answer()
    if query.message is None:
        return
    chat_id = query.message.chat.id
    session = _SESSIONS.get(chat_id)
    question = _text_question(session, callback_data.slot) if session else None
    if session is None or session.item_id != callback_data.item_id or question is None:
        return
    await state.set_state(QuizAnswer.text)
    await state.update_data(slot=question.slot)
    await bot.send_message(chat_id, f"✍️ {question.number}-savol javobini yozib yuboring:")


def _text_question(session: ActiveQuizSession, slot: str) -> QuizQuestion | None:
    return next((q for q in session.page.questions if q.slot == slot and q.text_name), None)


async def got_answer(message: Message, state: FSMContext) -> None:
    slot = (await state.get_data()).get("slot", "")
    await state.clear()
    session = _SESSIONS.get(message.chat.id)
    question = _text_question(session, slot) if session else None
    if session is None or question is None:
        await message.answer("Test oynasi yopilgan. Qaytadan oching.")
        return
    session.answers[question.slot] = [(message.text or "").strip()]
    await message.answer(
        f"✅ {question.number}-savol javobi: {session.answers[question.slot][0]}"[:4000],
        reply_markup=question_keyboard(session, question),
    )


async def cb_next(
    query: CallbackQuery, callback_data: QuizCb, state: FSMContext, store: Store, config: Config, bot: Bot
) -> None:
    if query.message is None:
        await query.answer()
        return
    chat_id = query.message.chat.id
    session = _SESSIONS.get(chat_id)
    if session is None or session.item_id != callback_data.item_id:
        await query.answer("Test sessiyasi topilmadi.", show_alert=True)
        return
    if session.busy:
        await query.answer("Oldingi so'rov hali tugamadi...")
        return
    session.busy = True
    await state.clear()
    await query.answer("Saqlanmoqda...")

    try:
        client, username, password = await _open_client(store, config, chat_id)
        async with client:
            await client.login(username, password)
            next_page = await client.submit_quiz_page(session.page, session.answers)
    except CaptchaBlockedError as exc:
        await bot.send_message(chat_id, f"🛑 {exc}")
        return
    except MOODLE_FAILS as exc:
        await bot.send_message(chat_id, f"❌ Javoblarni saqlashda xato: {fail_reason(exc)}")
        return
    finally:
        session.busy = False

    session.page = next_page
    await send_quiz_page(bot, chat_id, session)


async def cb_finish(query: CallbackQuery, callback_data: QuizCb) -> None:
    await query.answer()
    if query.message is None:
        return
    session = _SESSIONS.get(query.message.chat.id)
    if session is None or session.item_id != callback_data.item_id:
        return
    kb = InlineKeyboardBuilder()
    kb.button(text="Ha, yakunlash", callback_data=QuizCb(action="finish_yes", item_id=session.item_id))
    kb.button(text="Bekor qilish", callback_data=QuizCb(action="back", item_id=session.item_id))
    kb.adjust(2)
    with contextlib.suppress(TelegramBadRequest):
        await query.message.edit_text(
            "Testni yakunlab, tanlagan javoblaringizni Moodle'ga yuborasizmi?",
            reply_markup=kb.as_markup(),
        )


async def cb_back(query: CallbackQuery, callback_data: QuizCb) -> None:
    await query.answer()
    session = _SESSIONS.get(query.message.chat.id) if query.message else None
    if session is None or session.item_id != callback_data.item_id or not isinstance(query.message, Message):
        return
    with contextlib.suppress(TelegramBadRequest):
        await query.message.edit_text(_nav_text(session), reply_markup=nav_keyboard(session))


async def cb_finish_yes(
    query: CallbackQuery, callback_data: QuizCb, store: Store, config: Config, bot: Bot
) -> None:
    if query.message is None:
        await query.answer()
        return
    chat_id = query.message.chat.id
    session = _SESSIONS.get(chat_id)
    if session is None or session.item_id != callback_data.item_id:
        await query.answer("Test sessiyasi topilmadi.", show_alert=True)
        return
    if session.busy:
        await query.answer("Oldingi so'rov hali tugamadi...")
        return
    session.busy = True
    await query.answer("Yuborilmoqda...")

    try:
        client, username, password = await _open_client(store, config, chat_id)
        async with client:
            await client.login(username, password)
            summary = await client.finish_quiz_attempt(session.page)
    except CaptchaBlockedError as exc:
        await bot.send_message(chat_id, f"🛑 {exc}")
        return
    except MOODLE_FAILS as exc:
        await bot.send_message(chat_id, f"❌ Testni yakunlashda xato: {fail_reason(exc)}")
        return
    finally:
        session.busy = False

    clear_session(chat_id)
    store.set_site_status(chat_id, session.item_id, "finished")  # bahosi keyingi sinxronlashda keladi
    await bot.send_message(chat_id, f"🏁 {session.title} — natija:\n\n{summary}")


async def cb_cancel(query: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await query.answer("Yopildi")
    if query.message is None:
        return
    clear_session(query.message.chat.id)
    with contextlib.suppress(TelegramBadRequest):
        await query.message.edit_text("Test oynasi yopildi. (Moodle'dagi urinish o'chirilmadi.)")


def router() -> Router:
    r = Router(name="quiz")
    r.message.register(got_answer, QuizAnswer.text, F.text, ~F.text.in_(ui.MENU_LABELS))
    r.callback_query.register(cb_start, QuizCb.filter(F.action.in_({"start", "start_yes"})))
    r.callback_query.register(cb_write, QuizCb.filter(F.action == "write"))
    r.callback_query.register(cb_back, QuizCb.filter(F.action == "back"))
    r.callback_query.register(cb_pick, QuizCb.filter(F.action == "pick"))
    r.callback_query.register(cb_next, QuizCb.filter(F.action == "next"))
    r.callback_query.register(cb_finish, QuizCb.filter(F.action == "finish"))
    r.callback_query.register(cb_finish_yes, QuizCb.filter(F.action == "finish_yes"))
    r.callback_query.register(cb_cancel, QuizCb.filter(F.action == "cancel"))
    return r
