"""Testning butun yo'li: Moodle → savollar chatga → foydalanuvchi javobi → Moodle → natija chatga."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from aiogram.methods import EditMessageText, SendMessage, SendPhoto, TelegramMethod

from daftar.bot import ui
from daftar.bot.moodle import MoodleCb
from daftar.bot.quiz import QuizCb, clear_session, get_session
from tests.fake_moodle import COURSE, PASSWORD, QUIZ, USER, FakeMoodle
from tests.test_bot import OWNER, Harness, sent


@pytest.fixture(autouse=True)
def _no_session() -> Iterator[None]:
    clear_session(OWNER)
    yield
    clear_session(OWNER)


def connect(tmp_path: Path, site: FakeMoodle) -> Harness:
    h = Harness(tmp_path)
    h.text(ui.L.moodle)
    h.press(MoodleCb(action="setup").pack())
    for line in (site.url, USER, PASSWORD):
        h.text(line)
    h.press(MoodleCb(action="attach_self").pack())
    calls = h.press(MoodleCb(action="sync").pack())
    assert sent(calls, SendMessage) == [], "sinxronlash chatni topshiriqlar bilan to'ldirmasin"
    assert "📘 Oliy matematika · 1" in buttons(calls)
    assert "1. 🆕 🧪 1-oraliq test" in texts(h.press(MoodleCb(action="open_course", id=COURSE).pack()))
    agenda = h.press(MoodleCb(action="agenda", value="open").pack())
    assert "🟢 Hozir ochiq topshiriqlar (1)" in texts(agenda)
    assert "1. 🧪 1-oraliq test · Oliy matematika" in buttons(agenda)
    assert "Testni chatda yechish" in buttons(h.press(MoodleCb(action="open_item", id=QUIZ).pack()))
    assert "❌ ishlanmagan" in texts(h.press(MoodleCb(action="open_course", id=COURSE).pack()))
    assert "🆕" not in texts(h.press(MoodleCb(action="open_course", id=COURSE).pack()))
    return h


def quiz(h: Harness, action: str, slot: str = "", idx: int = 0) -> list[TelegramMethod[Any]]:
    return h.press(QuizCb(action=action, item_id=QUIZ, slot=slot, idx=idx).pack())


def texts(calls: list[TelegramMethod[Any]]) -> str:
    return "\n".join(c.text for c in calls if isinstance(c, (SendMessage, EditMessageText)))


def buttons(calls: list[TelegramMethod[Any]]) -> str:
    markups = [m for c in calls if (m := getattr(c, "reply_markup", None)) and hasattr(m, "inline_keyboard")]
    return "\n".join(b.text for m in markups for row in m.inline_keyboard for b in row)


def answer_first_page(h: Harness) -> list[TelegramMethod[Any]]:
    quiz(h, "pick", "1", 1)
    quiz(h, "pick", "2", 0)
    quiz(h, "pick", "2", 2)
    return quiz(h, "next")


def test_whole_quiz_reaches_chat_and_answers_reach_moodle(tmp_path: Path):
    with FakeMoodle() as site:
        h = connect(tmp_path, site)

        first = quiz(h, "start")
        assert "2 + 2 nechiga teng?" in texts(first)
        assert "A) 3\nB) 4\nC) 5" in texts(first)
        assert "2-savol (bir nechta tanlash mumkin)" in texts(first)

        second = answer_first_page(h)
        assert site.is_right(1) and site.is_right(2)
        photo = sent(second, SendPhoto)[0]
        assert photo.caption == "🖼 3-savol, 1-rasm"
        assert "Rasmdagi funksiya qaysi? [1-rasm]" in texts(second)
        assert "👉 sin 0" in texts(second) and "👉 cos 0" in texts(second)
        assert "Saqlash va yakunlash" in buttons(second)

        quiz(h, "pick", "3", 0)
        quiz(h, "write", "4")
        assert "4-savol javobi: 12" in texts(h.text("12"))
        quiz(h, "pick", "5.1", 1)
        quiz(h, "pick", "5.2", 0)
        assert "Yakunlash va yuborish" in buttons(quiz(h, "next"))
        assert not site.finished

        quiz(h, "finish")
        result = texts(quiz(h, "finish_yes"))
        assert site.finished and site.rejected == []
        assert "5.00 out of 5.00" in result
        assert get_session(OWNER) is None

        course = MoodleCb(action="open_course", id=COURSE).pack()
        assert "✅ ishlangan\n" in texts(h.press(course))
        assert "ochiq topshiriq yo'q" in texts(h.press(MoodleCb(action="sync").pack()))
        assert "✅ ishlangan: 5 / 5" in texts(h.press(course))


def test_course_notebook_goes_back_to_subjects(tmp_path: Path):
    with FakeMoodle() as site:
        h = connect(tmp_path, site)
    course = h.store.moodle_course(OWNER, COURSE)  # type: ignore[attr-defined]
    card = h.press(ui.Book(action="open", id=course.notebook_id).pack())
    assert "⬅️ Fanlar" in buttons(card) and "⬅️ Daftarlar" not in buttons(card)
    subjects = h.press(ui.Book(action="list", id=course.notebook_id).pack())
    assert "fanlar bo'yicha" in texts(subjects) and "📘 Oliy matematika · 1" in buttons(subjects)

    h.press(ui.NewBook(subject="fizika", sheets=12).pack())
    own = h.store.active(OWNER)
    assert own is not None
    assert "⬅️ Daftarlar" in buttons(h.press(ui.Book(action="open", id=own.id).pack()))
    assert "Daftarlaringiz" in texts(h.press(ui.Book(action="list").pack()))


def test_wrong_answers_are_sent_as_chosen(tmp_path: Path):
    with FakeMoodle(pages=((1, 2),)) as site:
        h = connect(tmp_path, site)
        quiz(h, "start")
        quiz(h, "pick", "1", 0)
        quiz(h, "next")
        assert "0.00 out of 2.00" in texts(quiz(h, "finish_yes"))


def test_timed_quiz_starts_only_after_confirmation(tmp_path: Path):
    with FakeMoodle(timed=True) as site:
        h = connect(tmp_path, site)
        warning = quiz(h, "start")
        assert "time limit of 20 mins" in texts(warning)
        assert "Ha, boshlash" in buttons(warning)
        assert not site.started and get_session(OWNER) is None

        assert "2 + 2 nechiga teng?" in texts(quiz(h, "start_yes"))
        assert site.started


def test_lost_connection_keeps_answers_and_never_claims_success(tmp_path: Path):
    with FakeMoodle() as site:
        h = connect(tmp_path, site)
        quiz(h, "start")
        quiz(h, "pick", "1", 1)
    calls = quiz(h, "next")
    assert "aloqa uzildi" in texts(calls)
    session = get_session(OWNER)
    assert session is not None and session.answers["1"] == ["1"] and not session.busy
    assert "natija" not in texts(quiz(h, "finish_yes"))


def test_menu_button_cancels_typed_answer(tmp_path: Path):
    with FakeMoodle(pages=((4,),)) as site:
        h = connect(tmp_path, site)
        quiz(h, "start")
        quiz(h, "write", "4")
        h.text(ui.L.moodle)
        h.text("daftarga yoziladigan matn")
        session = get_session(OWNER)
        assert session is not None and "4" not in session.answers
