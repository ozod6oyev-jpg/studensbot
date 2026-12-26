"""Bot oqimlari: menyu, daftarlar, yozuv joyi, sozlamalar va matn yozish.

Routerlar tartibi muhim: avval buyruq va menyu tugmalari, keyin holatli (FSM) javoblar,
eng oxirida — oddiy matn (daftarga yoziladi).
"""

from __future__ import annotations

import asyncio
import contextlib
import random
import re

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardMarkup, InputMediaPhoto, Message

from daftar.bot import ui
from daftar.bot.moodle import enter_profile, show_board
from daftar.bot.moodle import router as moodle_router
from daftar.bot.send import send_book, send_sides
from daftar.config import Config
from daftar.engine.fonts import LIBRARY
from daftar.engine.style import INKS
from daftar.notebook import MAX_CHARS, SUBJECTS, Position, paper_for, write
from daftar.notebook.cheatsheet import SHEETS, sheet_png
from daftar.notebook.gallery import ENGLISH_FONTS, english_gallery_png, font_pages, gallery_png
from daftar.photo import LIGHTS
from daftar.store import SHEET_CHOICES, Notebook, Store

MAX_WARNINGS = 4
"""Yozuvdan keyin ko'rsatiladigan eng ko'p ogohlantirish."""


class Naming(StatesGroup):
    rename = State()


async def edit(message: Message, text: str, markup: InlineKeyboardMarkup | None = None) -> None:
    """Xabarni o'rnida yangilaydi ("o'zgarmadi" xatosi e'tiborsiz)."""
    with contextlib.suppress(TelegramBadRequest):
        await message.edit_text(text, reply_markup=markup)


def own(store: Store, chat_id: int, notebook_id: str) -> Notebook | None:
    notebook = store.notebook(notebook_id)
    return notebook if notebook is not None and notebook.chat_id == chat_id else None


# ============================================================================ menyu


async def start(message: Message, state: FSMContext, store: Store, config: Config) -> None:
    await state.clear()
    await message.answer(ui.welcome(), reply_markup=ui.main_keyboard())
    await enter_profile(message, store, config)


async def help_(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(ui.help_text(), reply_markup=ui.help_keyboard())


async def cb_guide(query: CallbackQuery, store: Store, bot: Bot) -> None:
    """«Chatda shunday yozing — daftarda shunday chiqadi» rasmlari."""
    await query.answer()
    if query.message is None:
        return
    prefs = store.prefs(query.message.chat.id)
    images = [
        await asyncio.to_thread(sheet_png, i, prefs.font, prefs.ink, prefs.english_font)
        for i in range(len(SHEETS))
    ]
    media = [
        InputMediaPhoto(
            media=BufferedInputFile(image, filename=f"namuna-{i + 1}.png"), caption=sheet.title
        )
        for i, (sheet, image) in enumerate(zip(SHEETS, images, strict=True))
    ]
    await bot.send_media_group(query.message.chat.id, media)  # type: ignore[arg-type]


async def old_command(message: Message, state: FSMContext) -> None:
    """`/yozish` kabi eski buyruqlar daftarga yozilib ketmasin."""
    await state.clear()
    await message.answer("Buyruqlar o'rniga pastdagi tugmalar ishlaydi 👇", reply_markup=ui.main_keyboard())


async def list_books(message: Message, state: FSMContext, store: Store) -> None:
    await state.clear()
    notebooks = store.notebooks(message.chat.id)
    if not notebooks:
        await message.answer(
            "📚 Hali daftar yo'q. Birinchisini yarataylik — qaysi fandan?",
            reply_markup=ui.subjects_keyboard(),
        )
        return
    await message.answer(
        "📚 Daftarlaringiz:", reply_markup=ui.books_keyboard(notebooks, store.active_id(message.chat.id))
    )


async def new_book(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(ui.NEW_BOOK_TEXT, reply_markup=ui.subjects_keyboard())


async def write_menu(message: Message, state: FSMContext, store: Store) -> None:
    await state.clear()
    notebook = store.active(message.chat.id)
    if notebook is None:
        await list_books(message, state, store)
        return
    current = store.state(message.chat.id)
    await message.answer(ui.position_text(notebook, current), reply_markup=ui.position_keyboard(current))


async def settings_menu(message: Message, state: FSMContext, store: Store) -> None:
    await state.clear()
    prefs = store.prefs(message.chat.id)
    await message.answer(ui.settings_text(prefs), reply_markup=ui.settings_keyboard(prefs))


# ============================================================================ daftarlar


async def cb_list(query: CallbackQuery, callback_data: ui.Book, store: Store) -> None:
    chat = query.message.chat.id  # type: ignore[union-attr]
    notebooks = store.notebooks(chat)
    await query.answer()
    if callback_data.id and store.is_course_notebook(callback_data.id):
        await show_board(query.message, store)  # type: ignore[arg-type]
        return
    if not notebooks:
        await edit(query.message, "📚 Hali daftar yo'q. Qaysi fandan boshlaymiz?", ui.subjects_keyboard())  # type: ignore[arg-type]
        return
    await edit(query.message, "📚 Daftarlaringiz:", ui.books_keyboard(notebooks, store.active_id(chat)))  # type: ignore[arg-type]


async def cb_open(query: CallbackQuery, callback_data: ui.Book, store: Store) -> None:
    chat = query.message.chat.id  # type: ignore[union-attr]
    notebook = own(store, chat, callback_data.id)
    await query.answer()
    if notebook is None:
        await edit(
            query.message,
            "Bu daftar topilmadi.",
            ui.books_keyboard(store.notebooks(chat), store.active_id(chat)),
        )  # type: ignore[arg-type]
        return
    await edit(
        query.message,
        ui.card_text(notebook, store.active_id(chat) == notebook.id),
        ui.card_keyboard(notebook, store.is_course_notebook(notebook.id)),
    )  # type: ignore[arg-type]


async def cb_write(query: CallbackQuery, callback_data: ui.Book, store: Store) -> None:
    chat = query.message.chat.id  # type: ignore[union-attr]
    notebook = own(store, chat, callback_data.id)
    if notebook is None:
        await query.answer("Daftar topilmadi", show_alert=True)
        return
    if store.active_id(chat) != notebook.id:
        store.set_active(chat, notebook.id)
        store.save_state(chat, {})
    await query.answer(f"«{notebook.title}» tanlandi")
    current = store.state(chat)
    await query.message.answer(
        ui.position_text(notebook, current), reply_markup=ui.position_keyboard(current)
    )  # type: ignore[union-attr]


async def cb_last(query: CallbackQuery, callback_data: ui.Book, store: Store, bot: Bot) -> None:
    chat = query.message.chat.id  # type: ignore[union-attr]
    notebook = own(store, chat, callback_data.id)
    if notebook is None or not notebook.sides:
        await query.answer("Daftar hali bo'sh", show_alert=True)
        return
    await query.answer()
    await send_sides(bot, chat, notebook, [len(notebook.sides) - 1], store.prefs(chat))


async def cb_pdf(query: CallbackQuery, callback_data: ui.Book, store: Store, bot: Bot) -> None:
    chat = query.message.chat.id  # type: ignore[union-attr]
    notebook = own(store, chat, callback_data.id)
    if notebook is None or not notebook.sides:
        await query.answer("Daftar hali bo'sh", show_alert=True)
        return
    await query.answer("PDF tayyorlanmoqda…")
    await send_book(bot, chat, notebook, store.prefs(chat))


async def cb_undo(query: CallbackQuery, callback_data: ui.Book, store: Store, bot: Bot) -> None:
    chat = query.message.chat.id  # type: ignore[union-attr]
    notebook = own(store, chat, callback_data.id)
    if notebook is None:
        await query.answer("Daftar topilmadi", show_alert=True)
        return
    edit_ = store.undo(notebook.id)
    if edit_ is None:
        await query.answer("Qaytariladigan amal yo'q", show_alert=True)
        return
    await query.answer("↩️ Qaytarildi")
    updated = store.notebook(notebook.id)
    assert updated is not None
    changed = sorted(c.idx for c in edit_.before if c.idx < len(updated.sides))
    await query.message.answer(  # type: ignore[union-attr]
        f"↩️ Oxirgi «{edit_.label}» qaytarildi — «{updated.title}»: {updated.used}/{updated.capacity} bet."
    )
    await send_sides(bot, chat, updated, changed, store.prefs(chat))


async def cb_rename(query: CallbackQuery, callback_data: ui.Book, state: FSMContext, store: Store) -> None:
    notebook = own(store, query.message.chat.id, callback_data.id)  # type: ignore[union-attr]
    if notebook is None:
        await query.answer("Daftar topilmadi", show_alert=True)
        return
    await state.set_state(Naming.rename)
    await state.update_data(notebook_id=notebook.id)
    await query.answer()
    await query.message.answer(f"✏️ «{notebook.title}» uchun yangi nom yozing (40 belgigacha):")  # type: ignore[union-attr]


async def got_rename(message: Message, state: FSMContext, store: Store) -> None:
    data = await state.get_data()
    notebook = own(store, message.chat.id, data.get("notebook_id", ""))
    await state.clear()
    if notebook is None or not store.rename(notebook.id, message.text or ""):
        await message.answer("Nomni o'zgartirib bo'lmadi.", reply_markup=ui.main_keyboard())
        return
    paper = paper_for(message.text, notebook.paper)
    changed = paper != notebook.paper and store.set_paper(notebook.id, paper)
    note = f"\n📄 Qog'ozi fanga moslandi: {ui.PAPER_LONG[paper]}." if changed else ""
    renamed = store.notebook(notebook.id)
    assert renamed is not None
    await message.answer(f"✅ Yangi nom: «{renamed.title}»{note}", reply_markup=ui.card_keyboard(renamed, store.is_course_notebook(renamed.id)))


async def cb_delete(query: CallbackQuery, callback_data: ui.Book, store: Store) -> None:
    notebook = own(store, query.message.chat.id, callback_data.id)  # type: ignore[union-attr]
    await query.answer()
    if notebook is None:
        return
    await edit(
        query.message,  # type: ignore[arg-type]
        f"🗑 «{notebook.title}» ({notebook.used} bet) butunlay o'chirilsinmi? Buni qaytarib bo'lmaydi.",
        ui.delete_keyboard(notebook),
    )


async def cb_delete_yes(query: CallbackQuery, callback_data: ui.Book, store: Store) -> None:
    chat = query.message.chat.id  # type: ignore[union-attr]
    notebook = own(store, chat, callback_data.id)
    if notebook is not None:
        store.delete(notebook.id)
    await query.answer("O'chirildi")
    notebooks = store.notebooks(chat)
    text = f"🗑 «{notebook.title}» o'chirildi." if notebook else "Daftar topilmadi."
    await edit(
        query.message, text, ui.books_keyboard(notebooks, store.active_id(chat)) if notebooks else None
    )  # type: ignore[arg-type]


# -- yangi daftar


async def cb_new(query: CallbackQuery, callback_data: ui.NewBook, state: FSMContext, store: Store) -> None:
    """Fan → varaqlar soni → daftar tayyor (qog'ozi va nomi fandan olinadi)."""
    await state.clear()
    await query.answer()
    subject = SUBJECTS.get(callback_data.subject)
    if subject is None:
        await edit(query.message, ui.NEW_BOOK_TEXT, ui.subjects_keyboard())  # type: ignore[arg-type]
        return
    if callback_data.sheets not in SHEET_CHOICES:
        await edit(
            query.message,  # type: ignore[arg-type]
            f"{subject.icon} {subject.title} — {ui.PAPER_LONG[subject.paper]}. Nechta varaq bo'lsin?",
            ui.sheets_keyboard(subject),
        )
        return
    chat = query.message.chat.id  # type: ignore[union-attr]
    title = store.free_title(chat, subject.title)
    notebook = store.create_notebook(chat, callback_data.sheets, subject.paper, title)
    store.set_active(chat, notebook.id)
    store.save_state(chat, {})
    # Tugmalar olib tashlanadi: qayta bosilsa, ikkinchi daftar yaratilib qolmasin.
    await edit(query.message, f"{subject.icon} {subject.title} — {notebook.sheets} varaq")  # type: ignore[arg-type]
    await query.message.answer(  # type: ignore[union-attr]
        f"✅ «{notebook.title}» yaratildi ({notebook.sheets} varaq, {ui.PAPER_LONG[notebook.paper]}) "
        "va tanlandi.\nEndi matn yuboring — men uni daftarga yozaman. 📝",
        reply_markup=ui.main_keyboard(),
    )


# -- yozuv joyi


async def cb_position(query: CallbackQuery, callback_data: ui.Pos, store: Store) -> None:
    chat = query.message.chat.id  # type: ignore[union-attr]
    notebook = store.active(chat)
    if notebook is None:
        await query.answer("Avval daftar tanlang", show_alert=True)
        return
    current = store.state(chat)
    if callback_data.reset:
        current.pop("position", None)
    elif callback_data.new_side:
        current["position"] = {"new_side": True}
    else:
        current["position"] = {"skip": max(0, min(callback_data.skip, 10))}
    store.save_state(chat, current)
    await query.answer()
    await edit(query.message, ui.position_text(notebook, current), ui.position_keyboard(current))  # type: ignore[arg-type]


# ============================================================================ sozlamalar


async def show_settings(query: CallbackQuery, store: Store, note: str = "") -> None:
    prefs = store.prefs(query.message.chat.id)  # type: ignore[union-attr]
    text = ui.settings_text(prefs) + (f"\n\n{note}" if note else "")
    if query.message.photo:  # type: ignore[union-attr]
        # Shriftlar ko'rgazmasi (rasmli xabar) — sozlamalar yangi xabar bo'lib ochiladi.
        with contextlib.suppress(TelegramBadRequest):
            await query.message.delete()  # type: ignore[union-attr]
        await query.message.answer(text, reply_markup=ui.settings_keyboard(prefs))  # type: ignore[union-attr]
        return
    await edit(query.message, text, ui.settings_keyboard(prefs))  # type: ignore[arg-type]


async def cb_settings_menu(query: CallbackQuery, callback_data: ui.Set, store: Store) -> None:
    await query.answer()
    if callback_data.value not in ui.SUBMENU_TEXT:
        await show_settings(query, store)
        return
    prefs = store.prefs(query.message.chat.id)  # type: ignore[union-attr]
    await edit(
        query.message, ui.SUBMENU_TEXT[callback_data.value], ui.SUBMENU_KEYBOARD[callback_data.value](prefs)
    )  # type: ignore[arg-type]


async def cb_chat_id(query: CallbackQuery) -> None:
    await query.answer(f"Chat ID: {query.message.chat.id}", show_alert=True)  # type: ignore[union-attr]


async def cb_settings_value(query: CallbackQuery, callback_data: ui.Set, store: Store) -> None:
    chat = query.message.chat.id  # type: ignore[union-attr]
    prefs = store.prefs(chat)
    key, value = callback_data.key, callback_data.value
    note = ""
    if key == "ink" and value in INKS:
        prefs.ink = value
        note = f"🖋 Siyoh: {INKS[value].label}"
    elif key == "size" and value.isdigit():
        ratio = prefs.line_gap / prefs.font_size
        prefs.font_size = float(value)
        prefs.line_gap = float(min(80, max(40, round(prefs.font_size * ratio))))
        note = f"🔠 O'lcham: {value}px"
    elif key == "gap":
        ratio = dict(ui.GAPS).get(value)
        if ratio:
            prefs.line_gap = float(min(80, max(40, ui.gap_for(prefs, ratio))))
            note = f"📏 Qator oralig'i (katak va toza varaqda): {value} ({prefs.line_gap:g}px)"
    elif key == "wobble":
        level = dict(ui.WOBBLES).get(value)
        if level is not None:
            prefs.wobble = level
            note = f"〰️ Qo'l tebranishi: {value}"
    elif key == "math":
        prefs.math = value == "on"
        note = (
            "🔢 Matematika yoqildi"
            if prefs.math
            else "🔢 Matematika o'chirildi: \\frac kabi yozuvlar matn bo'lib qoladi"
        )
    elif key == "send":
        prefs.send_as = "file" if value == "file" else "photo"
        note = (
            "🖼 Betlar fayl bo'lib keladi (asl sifat)"
            if prefs.send_as == "file"
            else "🖼 Betlar rasm bo'lib keladi"
        )
    elif key == "view" and value in ui.VIEWS:
        prefs.view = value
        note = f"📷 Betlar endi: {ui.VIEWS[value]}"
    elif key == "drawing" and value in ui.DRAWINGS:
        prefs.drawing = value
        note = f"✏️ Shakl va jadvallar {ui.DRAWINGS[value]} chiziladi"
    elif key == "light" and value in LIGHTS:
        prefs.light = value
        note = f"💡 Yorug'lik: {LIGHTS[value]}"
    elif key == "shuffle":
        prefs.seed = random.randint(1, 2**31 - 1)
        note = "🎲 Yangi yozuvlar boshqacha qo'lda yoziladi: shrift o'sha, harflari sal o'zgacha"
    elif key == "font" and value in LIBRARY:
        prefs.font = value
        note = f"✍️ Shrift: {LIBRARY[value].family}"
    elif key == "english" and value in ENGLISH_FONTS:
        prefs.english_font = value
        note = f"🇬🇧 Ingliz tili daftari: {LIBRARY[value].family}"
    store.save_prefs(chat, prefs)
    await query.answer(note[:190] if note else None)
    await show_settings(query, store, note)


async def cb_font_page(query: CallbackQuery, callback_data: ui.Set, store: Store, bot: Bot) -> None:
    chat = query.message.chat.id  # type: ignore[union-attr]
    pages = font_pages()
    page = int(callback_data.value) if callback_data.value.isdigit() else 0
    page = max(0, min(page, len(pages) - 1))
    prefs = store.prefs(chat)
    await query.answer()
    png = await asyncio.to_thread(gallery_png, page, prefs.ink)
    caption = f"✍️ Shriftlar — {page + 1}/{len(pages)} sahifa. Tanlang:"
    photo = BufferedInputFile(png, filename=f"shriftlar-{page + 1}.png")
    await _show_fonts(query, bot, photo, caption, ui.font_keyboard(prefs, page))


async def cb_english_page(query: CallbackQuery, store: Store, bot: Bot) -> None:
    """Ingliz tili daftari uchun ulanmagan qo'l yozuvlari."""
    prefs = store.prefs(query.message.chat.id)  # type: ignore[union-attr]
    await query.answer()
    png = await asyncio.to_thread(english_gallery_png, prefs.ink)
    photo = BufferedInputFile(png, filename="ingliz-shriftlari.png")
    caption = "🇬🇧 Ingliz tili daftarining yozuvi (harflar ulanmaydi). Tanlang:"
    await _show_fonts(query, bot, photo, caption, ui.english_font_keyboard(prefs))


async def _show_fonts(
    query: CallbackQuery, bot: Bot, photo: BufferedInputFile, caption: str, markup: InlineKeyboardMarkup
) -> None:
    if query.message.photo:  # type: ignore[union-attr]
        with contextlib.suppress(TelegramBadRequest):
            await query.message.edit_media(InputMediaPhoto(media=photo, caption=caption), reply_markup=markup)  # type: ignore[union-attr]
        return
    with contextlib.suppress(TelegramBadRequest):
        await query.message.delete()  # type: ignore[union-attr]
    await bot.send_photo(query.message.chat.id, photo, caption=caption, reply_markup=markup)  # type: ignore[union-attr]


# ============================================================================ matn yozish


def typed_text(message: Message) -> str:
    """Xabar matni; Telegram'da tagiga chizilgan (yoki kursiv) joylari `__...__` bilan.

    Telegram ilovasi yozilgan `__so'z__` ni o'zi kursivga aylantirib, chiziqchalarni olib tashlaydi —
    shuning uchun kursiv ham tagiga chizish deb olinadi.
    """
    raw = (message.text or "").encode("utf-16-le")
    marked = {(e.offset * 2, (e.offset + e.length) * 2) for e in message.entities or () if e.type in UNDERLINED}
    left = len(raw)
    for start, end in sorted(marked, reverse=True):
        if end > left:
            continue  # ustma-ust belgilangan — bir marta chiziladi
        piece = raw[start:end].decode("utf-16-le")
        if "__" not in piece:
            piece = re.sub(r"(?m)^([^\S\n]*)(\S(?:.*\S)?)", r"\1__\2__", piece)
        raw = raw[:start] + piece.encode("utf-16-le") + raw[end:]
        left = start
    return raw.decode("utf-16-le")


UNDERLINED = ("underline", "italic")


async def write_text(message: Message, store: Store, bot: Bot, state: FSMContext) -> None:
    chat = message.chat.id
    text = typed_text(message)
    if text.startswith("/"):
        await message.answer(
            "Buyruqlar o'rniga pastdagi tugmalar ishlaydi 👇", reply_markup=ui.main_keyboard()
        )
        return
    notebook = store.active(chat)
    if notebook is None:
        notebooks = store.notebooks(chat)
        if notebooks:
            await message.answer(
                "Qaysi daftarga yozay? Daftarni tanlang:", reply_markup=ui.books_keyboard(notebooks, None)
            )
        else:
            await message.answer(
                "Avval daftar yarataylik — qaysi fandan?", reply_markup=ui.subjects_keyboard()
            )
        return

    current = store.state(chat)
    raw = current.get("position") or {}
    position = Position(skip=int(raw.get("skip", 0)), new_side=bool(raw.get("new_side")))
    prefs = store.prefs(chat)
    result = await asyncio.to_thread(write, store, notebook, prefs, text, position)
    if not result.ok:
        if result.full:
            await message.answer(
                f"📕 «{notebook.title}» to'ldi — matn sig'madi. Yangi daftar yarating: {ui.L.new_book}",
                reply_markup=ui.main_keyboard(),
            )
        else:
            await message.answer(result.error or "Matnni yozib bo'lmadi.", reply_markup=ui.main_keyboard())
        return

    if "position" in current:
        current.pop("position")
        store.save_state(chat, current)
    updated = store.notebook(notebook.id)
    assert updated is not None
    await send_sides(bot, chat, updated, result.changed, prefs)
    pages = ", ".join(str(i + 1) for i in result.changed)
    lines = [f"✅ «{updated.title}»: {pages}-bet — {updated.used}/{updated.capacity} bet band."]
    if result.warnings:
        shown = [f"• {warning}" for warning in result.warnings[:MAX_WARNINGS]]
        if len(result.warnings) > len(shown):
            shown.append(f"• yana {len(result.warnings) - len(shown)} ta")
        lines += ["", "⚠️ Yozganingizdek chiqmagan joylar bor:", *shown, ""]
    if result.leftover:
        if result.full:
            lines.append(
                f"📕 Daftar to'ldi — oxirgi {len(result.leftover)} belgi sig'madi. Yangi daftar yarating."
            )
        elif len(text) > MAX_CHARS:
            lines.append(
                f"Bir xabarga {MAX_CHARS} belgigacha yoziladi — qolgan {len(result.leftover)} belgini alohida yuboring."
            )
        else:
            lines.append(f"Qolgan {len(result.leftover)} belgini keyingi xabar qilib yuboring.")
    await message.answer("\n".join(lines), reply_markup=ui.after_write_keyboard(updated))


async def stale_button(query: CallbackQuery) -> None:
    """Botning eski versiyasidan qolgan tugma."""
    await query.answer("Bu tugma eskirgan — pastdagi menyudan qayta oching.", show_alert=True)


async def other_content(message: Message) -> None:
    await message.answer(
        "Hozircha matn qabul qilaman — matnni xabar qilib yuboring. 📝", reply_markup=ui.main_keyboard()
    )


def routers() -> list[Router]:
    """Routerlar har dispatcher uchun yangidan yig'iladi (aiogram routerni bir marta ulashga ruxsat beradi)."""
    menu, books, settings, writing = (Router(name=name) for name in ("menu", "books", "settings", "writing"))
    menu.message.register(start, CommandStart())
    menu.message.register(old_command, F.text.regexp(r"^/[A-Za-z]\w*(@\w+)?$"))
    menu.message.register(help_, F.text == ui.L.help)
    menu.message.register(list_books, F.text == ui.L.books)
    menu.message.register(new_book, F.text == ui.L.new_book)
    menu.message.register(write_menu, F.text == ui.L.write)
    menu.message.register(settings_menu, F.text == ui.L.settings)
    books.callback_query.register(cb_guide, ui.Guide.filter())
    books.callback_query.register(cb_list, ui.Book.filter(F.action == "list"))
    books.callback_query.register(cb_open, ui.Book.filter(F.action == "open"))
    books.callback_query.register(cb_write, ui.Book.filter(F.action == "write"))
    books.callback_query.register(cb_last, ui.Book.filter(F.action == "last"))
    books.callback_query.register(cb_pdf, ui.Book.filter(F.action == "pdf"))
    books.callback_query.register(cb_undo, ui.Book.filter(F.action == "undo"))
    books.callback_query.register(cb_rename, ui.Book.filter(F.action == "rename"))
    books.message.register(got_rename, Naming.rename, F.text, ~F.text.in_(ui.MENU_LABELS))
    books.callback_query.register(cb_delete, ui.Book.filter(F.action == "delete"))
    books.callback_query.register(cb_delete_yes, ui.Book.filter(F.action == "delete_yes"))
    books.callback_query.register(cb_new, ui.NewBook.filter())
    books.callback_query.register(cb_position, ui.Pos.filter())
    settings.callback_query.register(cb_settings_menu, ui.Set.filter(F.key == "menu"))
    settings.callback_query.register(
        cb_settings_value,
        ui.Set.filter(
            F.key.in_(
                {
                    "ink",
                    "size",
                    "gap",
                    "wobble",
                    "math",
                    "send",
                    "shuffle",
                    "font",
                    "english",
                    "view",
                    "light",
                    "mark",
                    "drawing",
                }
            )
        ),
    )
    settings.callback_query.register(cb_chat_id, ui.Set.filter(F.key == "chat_id"))
    settings.callback_query.register(cb_font_page, ui.Set.filter(F.key == "font_page"))
    settings.callback_query.register(cb_english_page, ui.Set.filter(F.key == "english_page"))
    writing.message.register(write_text, StateFilter(None), F.text)
    writing.message.register(other_content, StateFilter(None))
    writing.callback_query.register(stale_button)
    return [menu, moodle_router(), books, settings, writing]
