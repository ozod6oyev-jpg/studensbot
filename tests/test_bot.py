"""Bot oqimlari: soxta Telegram sessiyasi bilan — update'lar dispatcherga beriladi, javoblar yozib olinadi."""

from __future__ import annotations

import asyncio
import itertools
from collections.abc import AsyncGenerator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import (
    AnswerCallbackQuery,
    EditMessageText,
    SendDocument,
    SendMediaGroup,
    SendMessage,
    SendPhoto,
    TelegramMethod,
)
from aiogram.types import Chat, Message, MessageEntity, Update, User

from daftar.bot import ui
from daftar.bot.app import create_dispatcher
from daftar.bot.handlers import typed_text
from daftar.config import Access, Config
from daftar.engine.style import Paper
from daftar.notebook.cheatsheet import SHEETS
from daftar.store import Store

OWNER = 1001
STRANGER = 5555


class FakeSession(BaseSession):
    """Telegram o'rniga: so'rovlarni yozib oladi va mos javob qaytaradi."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[TelegramMethod[Any]] = []
        self._ids = itertools.count(100)

    def _message(self, chat_id: int, **extra: Any) -> Message:
        return Message(
            message_id=next(self._ids), date=datetime.now(), chat=Chat(id=chat_id, type="private"), **extra
        )

    async def make_request(self, bot: Bot, method: TelegramMethod[Any], timeout: int | None = None) -> Any:
        self.calls.append(method)
        chat_id = getattr(method, "chat_id", OWNER) or OWNER
        if isinstance(method, SendMediaGroup):
            return [self._message(chat_id) for _ in method.media]
        if isinstance(method, (SendMessage, SendPhoto, SendDocument, EditMessageText)):
            return self._message(chat_id, text=getattr(method, "text", None))
        return True

    async def stream_content(self, *args: Any, **kwargs: Any) -> AsyncGenerator[bytes, None]:
        yield b""

    async def close(self) -> None:
        return None


class Harness:
    def __init__(self, tmp_path: Path) -> None:
        self.store = Store(tmp_path / "db.sqlite3")
        config = Config(token="42:TEST", access=Access(ids=frozenset({OWNER})), data_dir=tmp_path)
        self.session = FakeSession()
        self.bot = Bot(config.token, session=self.session)
        self.dp = create_dispatcher(config, self.store)
        self._ids = itertools.count(1)

    def _feed(self, payload: dict[str, Any]) -> list[TelegramMethod[Any]]:
        start = len(self.session.calls)
        update = Update.model_validate({"update_id": next(self._ids), **payload}, context={"bot": self.bot})
        asyncio.run(self.dp.feed_update(self.bot, update))
        return self.session.calls[start:]

    def text(self, text: str, chat_id: int = OWNER) -> list[TelegramMethod[Any]]:
        user = User(id=chat_id, is_bot=False, first_name="Test")
        message = Message(
            message_id=next(self._ids),
            date=datetime.now(),
            chat=Chat(id=chat_id, type="private"),
            from_user=user,
            text=text,
        )
        return self._feed({"message": message.model_dump()})

    def press(self, data: str, chat_id: int = OWNER, photo: bool = False) -> list[TelegramMethod[Any]]:
        user = User(id=chat_id, is_bot=False, first_name="Test")
        bot_message: dict[str, Any] = {
            "message_id": 1, "date": datetime.now(), "chat": {"id": chat_id, "type": "private"}, "text": "menyu",
        }  # fmt: skip
        if photo:
            bot_message.pop("text")
            bot_message["photo"] = [{"file_id": "x", "file_unique_id": "x", "width": 1, "height": 1}]
        return self._feed(
            {
                "callback_query": {
                    "id": "cb",
                    "from": user.model_dump(),
                    "chat_instance": "c",
                    "data": data,
                    "message": bot_message,
                }
            }
        )


def sent(calls: list[TelegramMethod[Any]], kind: type) -> list[Any]:
    return [c for c in calls if isinstance(c, kind)]


def texts(calls: list[TelegramMethod[Any]]) -> str:
    return "\n".join(c.text for c in calls if isinstance(c, (SendMessage, EditMessageText)))


@pytest.fixture
def h(tmp_path: Path) -> Harness:
    return Harness(tmp_path)


def make_book(h: Harness, subject: str = "matematika", sheets: int = 12) -> str:
    h.press(ui.NewBook(subject=subject, sheets=sheets).pack())
    active = h.store.active(OWNER)
    assert active is not None
    return active.id


# ---------------------------------------------------------------------------- kirish


def test_stranger_gets_total_silence(h: Harness):
    assert h.text("/start", chat_id=STRANGER) == []
    assert h.press(ui.Book(action="list").pack(), chat_id=STRANGER) == []


def test_start_shows_main_keyboard(h: Harness):
    (reply,) = sent(h.text("/start"), SendMessage)
    assert "Assalomu alaykum" in reply.text
    labels = [b.text for row in reply.reply_markup.keyboard for b in row]
    assert set(labels) == ui.MENU_LABELS


# ---------------------------------------------------------------------------- daftarlar


def buttons(call: Any) -> list[str]:
    return [b.text for row in call.reply_markup.inline_keyboard for b in row]


def test_new_book_button_offers_the_five_subjects(h: Harness):
    (reply,) = sent(h.text(ui.L.new_book), SendMessage)
    names = [label.split(" ", 1)[1] for label in buttons(reply)]
    assert names == ["Matematika", "Fizika", "Dinshunoslik", "Ingliz tili", "Kompyuter grafikasi"]


@pytest.mark.parametrize(
    ("subject", "title", "paper"),
    [
        ("matematika", "Matematika", Paper.GRID),
        ("fizika", "Fizika", Paper.GRID),
        ("dinshunoslik", "Dinshunoslik", Paper.LINED),
        ("ingliz", "Ingliz tili", Paper.GRID),
        ("grafika", "Kompyuter grafikasi", Paper.PLAIN),
    ],
)
def test_subject_decides_name_and_paper(h: Harness, subject: str, title: str, paper: Paper):
    calls = h.press(ui.NewBook(subject=subject).pack())
    assert "Nechta varaq" in texts(calls) and h.store.notebooks(OWNER) == []
    assert "yaratildi" in texts(h.press(ui.NewBook(subject=subject, sheets=36).pack()))
    notebook = h.store.active(OWNER)
    assert notebook is not None
    assert (notebook.title, notebook.sheets, notebook.paper) == (title, 36, paper)


def test_second_book_of_a_subject_gets_a_number(h: Harness):
    make_book(h, "fizika")
    make_book(h, "fizika")
    assert [n.title for n in h.store.notebooks(OWNER)] == ["Fizika", "Fizika 2"]


def test_renaming_an_empty_notebook_switches_paper(h: Harness):
    notebook_id = make_book(h, "dinshunoslik")
    h.press(ui.Book(action="rename", id=notebook_id).pack())
    assert "katak" in texts(h.text("Matematika"))
    assert h.store.notebook(notebook_id).paper == Paper.GRID  # type: ignore[union-attr]


def test_menu_button_during_renaming_is_not_taken_as_name(h: Harness):
    notebook_id = make_book(h, "fizika")
    h.press(ui.Book(action="rename", id=notebook_id).pack())
    h.text(ui.L.settings)
    assert h.store.notebook(notebook_id).title == "Fizika"  # type: ignore[union-attr]


@pytest.mark.parametrize("command", ["/yozish", "/daftarlar", "/yangi", "/sozlamalar", "/help", "/id"])
def test_old_commands_point_to_buttons_and_are_not_written(h: Harness, command: str):
    notebook_id = make_book(h)
    assert "tugmalar" in texts(h.text(command))
    assert h.store.notebook(notebook_id).used == 0  # type: ignore[union-attr]


def test_only_start_is_in_the_command_menu():
    from daftar.bot.__main__ import COMMANDS

    assert [c.command for c in COMMANDS] == ["start"]


def test_button_from_an_older_version_is_answered(h: Harness):
    assert h.press("new:36:grid:1") != []
    assert h.store.notebooks(OWNER) == []


def test_write_sends_page_and_saves(h: Harness):
    notebook_id = make_book(h)
    calls = h.text("Birinchi yozuv: \\frac{1}{2} + x^2")
    (photo,) = sent(calls, SendPhoto)
    assert "1-bet" in photo.caption
    assert "1/24 bet" in texts(calls)
    notebook = h.store.notebook(notebook_id)
    assert notebook.sides[0].text.startswith("Birinchi yozuv")  # type: ignore[union-attr]


def test_long_text_flows_to_next_pages_as_album(h: Harness):
    notebook_id = make_book(h)
    calls = h.text(" ".join(["Uzun matn daftarning keyingi betiga o'tishi kerak."] * 70))
    (album,) = sent(calls, SendMediaGroup)
    assert len(album.media) >= 2
    assert h.store.notebook(notebook_id).used == len(album.media)  # type: ignore[union-attr]


def test_write_without_notebook_offers_creation(h: Harness):
    calls = h.text("salom")
    assert "daftar yarataylik" in texts(calls)


def test_undo_reverts_last_write(h: Harness):
    notebook_id = make_book(h)
    h.text("birinchi")
    h.text("ikkinchi")
    h.press(ui.Book(action="undo", id=notebook_id).pack())
    assert h.store.notebook(notebook_id).sides[0].text == "birinchi"  # type: ignore[union-attr]


def test_new_side_position(h: Harness):
    notebook_id = make_book(h)
    h.text("old tomon")
    h.press(ui.Pos(new_side=True).pack())
    h.text("orqa tomon")
    notebook = h.store.notebook(notebook_id)
    assert [s.text for s in notebook.sides] == ["old tomon", "orqa tomon"]  # type: ignore[union-attr]
    h.text("davomi")  # joy bir martalik: keyingi yozuv yana oxirgi yozuv tagidan
    assert h.store.notebook(notebook_id).sides[1].text == "orqa tomon\ndavomi"  # type: ignore[union-attr]


def test_skip_lines_position(h: Harness):
    notebook_id = make_book(h)
    h.text("tepada")
    h.press(ui.Pos(skip=2).pack())
    h.text("pastda")
    assert h.store.notebook(notebook_id).sides[0].text == "tepada\n\n\npastda"  # type: ignore[union-attr]


def test_pdf_is_sent(h: Harness):
    notebook_id = make_book(h, "fizika")
    h.text("F = ma")
    (document,) = sent(h.press(ui.Book(action="pdf", id=notebook_id).pack()), SendDocument)
    assert document.document.filename == "Fizika.pdf"


def test_rename_and_delete(h: Harness):
    notebook_id = make_book(h)
    h.press(ui.Book(action="rename", id=notebook_id).pack())
    h.text("Kimyo daftari")
    assert h.store.notebook(notebook_id).title == "Kimyo daftari"  # type: ignore[union-attr]
    h.press(ui.Book(action="delete", id=notebook_id).pack())
    assert h.store.notebook(notebook_id) is not None  # tasdiqsiz o'chmaydi
    h.press(ui.Book(action="delete_yes", id=notebook_id).pack())
    assert h.store.notebook(notebook_id) is None


def test_cannot_touch_someone_elses_notebook(h: Harness):
    other = h.store.create_notebook(1234, 12, Paper.LINED, "Begona")
    h.press(ui.Book(action="delete_yes", id=other.id).pack())
    assert h.store.notebook(other.id) is not None


# ---------------------------------------------------------------------------- sozlamalar


def test_settings_change_ink_size_math(h: Harness):
    h.press(ui.Set(key="ink", value="red").pack())
    h.press(ui.Set(key="size", value="42").pack())
    h.press(ui.Set(key="math", value="off").pack())
    prefs = h.store.prefs(OWNER)
    assert (prefs.ink, prefs.font_size, prefs.math) == ("red", 42.0, False)
    assert 40 <= prefs.line_gap <= 80


def test_font_gallery_and_choice(h: Harness):
    calls = h.press(ui.Set(key="font_page", value="0").pack())
    (photo,) = sent(calls, SendPhoto)
    assert "Shriftlar" in photo.caption
    h.press(ui.Set(key="font", value="marckscript").pack(), photo=True)
    assert h.store.prefs(OWNER).font == "marckscript"


def test_new_writes_use_new_style_old_pages_keep_theirs(h: Harness):
    notebook_id = make_book(h)
    h.text("ko'k siyoh")
    h.press(ui.Set(key="ink", value="red").pack())
    h.press(ui.Pos(new_side=True).pack())
    h.text("qizil siyoh")
    sides = h.store.notebook(notebook_id).sides  # type: ignore[union-attr]
    assert sides[0].style["ink"] == "blue" and sides[1].style["ink"] == "red"  # type: ignore[index]


def test_callbacks_are_always_answered(h: Harness):
    notebook_id = make_book(h)
    for data in (ui.Book(action="open", id=notebook_id).pack(), ui.Set(key="menu", value="ink").pack()):
        assert sent(h.press(data), AnswerCallbackQuery)


def test_photo_settings(h: Harness):
    for key, value in (("light", "evening"), ("view", "scan"), ("drawing", "pen")):
        h.press(ui.Set(key=key, value=value).pack())
    prefs = h.store.prefs(OWNER)
    assert (prefs.light, prefs.view, prefs.drawing) == ("evening", "scan", "pen")
    assert texts(h.press(ui.Set(key="menu", value="light").pack()))


def test_help_fits_one_message(h: Harness):
    assert len(ui.help_text()) < 4096


def test_guide_button_sends_pictures(h: Harness):
    album = [c for c in h.press(ui.Guide(topic="math").pack()) if isinstance(c, SendMediaGroup)]
    assert len(album) == 1 and len(album[0].media) == len(SHEETS) <= 10


def test_english_font_is_chosen_from_pictures(h: Harness):
    shown = [c for c in h.press(ui.Set(key="english_page").pack()) if isinstance(c, SendPhoto)]
    assert len(shown) == 1 and "Ingliz tili" in (shown[0].caption or "")
    h.press(ui.Set(key="english", value="patrickhand").pack())
    assert h.store.prefs(OWNER).english_font == "patrickhand"
    h.press(ui.Set(key="english", value="husnixat").pack())
    assert h.store.prefs(OWNER).english_font == "patrickhand", "ulangan shrift ingliz tiliga tanlanmaydi"


def test_underline_from_telegram_is_kept():
    def typed(text: str, *marks: tuple[str, int, int]) -> str:
        entities = [MessageEntity(type=kind, offset=at, length=size) for kind, at, size in marks]
        return typed_text(
            Message(message_id=1, date=datetime.now(), chat=Chat(id=1, type="private"), text=text, entities=entities)
        )

    assert typed("computer", ("underline", 3, 2)) == "com__pu__ter"
    assert typed("😀 I have gone home", ("italic", 5, 9)) == "😀 I __have gone__ home"
    assert typed("a b", ("underline", 0, 2), ("italic", 0, 2)) == "__a__ b"
    assert typed("one\ntwo", ("underline", 0, 7)) == "__one__\n__two__"
    assert typed("bold ____ gap", ("bold", 0, 4), ("underline", 5, 4)) == "bold ____ gap"


def test_unclear_maths_is_reported_after_writing(h: Harness):
    h.store.set_active(OWNER, h.store.create_notebook(OWNER, 12, Paper.GRID).id)
    assert "Noma'lum buyruq" in texts(h.text(r"a + \foo = 2"))


def test_main_menu_can_be_collapsed():
    # is_persistent=True bo'lsa, Telegram menyuni yopib-ochadigan tugmani ko'rsatmaydi
    keyboard = ui.main_keyboard()
    assert not keyboard.is_persistent and keyboard.resize_keyboard
