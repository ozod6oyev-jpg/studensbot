"""Kunlar bo'yicha ko'rinish, «hozir boshlash» va avtomatik triggerlar."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import GetChat, SendMessage, TelegramMethod
from aiogram.types import Chat

from daftar.bot import ui
from daftar.bot.moodle import SYNCING, load_boards
from daftar.bot.moodle_board import CourseBoard, MoodleCb, build_board
from daftar.bot.moodle_days import day_view, days_view, time_left
from daftar.bot.moodle_triggers import Triggers
from daftar.bot.quiz import QuizCb, clear_session
from daftar.engine.style import Paper
from daftar.moodle.dates import TASHKENT
from daftar.store import MoodleCourse, MoodleItem, MoodleProfile
from tests.fake_moodle import COURSE, QUIZ, FakeMoodle
from tests.test_bot import OWNER, STRANGER, Harness
from tests.test_quiz_flow import buttons, connect, texts

NOW = datetime(2026, 12, 26, 12, 0, tzinfo=TASHKENT)


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    yield
    clear_session(OWNER)
    SYNCING.clear()


def item(i: int, title: str, closes: str | None, kind: str = "assign", course: int = 1, **extra: Any) -> MoodleItem:
    return MoodleItem(OWNER, i, course, kind, title, closes_at=closes, site_status=extra.pop("site", "none"), **extra)


def boards() -> list[CourseBoard]:
    fizika = [
        item(1, "Laboratoriya", "27 December 2026, 11:59 PM"),
        item(2, "Topshirilgan", "27 December 2026, 11:59 PM", site="submitted"),
        item(3, "Oraliq test", "28 December 2026, 9:00 AM", "quiz", opens_at="28 December 2026, 8:00 AM"),
        item(4, "O'tib ketgan", "26 December 2026, 11:00 AM"),
    ]
    din = [item(5, "Mustaqil ish", "1 January 2027, 12:00 AM", course=2), item(6, "Muddatsiz", None, course=2)]
    return [build_board(MoodleCourse(OWNER, 1, "Fizika"), fizika, NOW), build_board(MoodleCourse(OWNER, 2, "Din"), din, NOW)]


def test_days_start_from_tashkent_now():
    text, markup = days_view(boards(), NOW)
    assert "🕐 Hozir: 26-dekabr, shanba, 12:00 (Toshkent)" in text and "Bugun topshiradigan narsa yo'q." in text
    assert "📌 Ertaga, 27-dekabr — 1 ta\n     📝 Laboratoriya · Fizika" in text
    assert "Topshirilgan" not in text and "O'tib ketgan" not in text and "ko'rsatilmagan: 1 ta" in text
    rows = [row[0] for row in markup.inline_keyboard]
    # 1-yanvar 00:00 — amalda 31-dekabr kechasi
    assert [b.text for b in rows] == [
        "Ertaga, 27-dekabr · 1", "28-dekabr, dushanba · 1", "31-dekabr, payshanba · 1", "⬅️ Fanlar",
    ]  # fmt: skip
    assert rows[0].callback_data == MoodleCb(action="day", id=20261227).pack()


def test_day_shows_subject_deadline_and_start():
    text, markup = day_view(boards(), 20261227, NOW)
    assert text.split("\n")[:6] == [
        "📅 Ertaga, 27-dekabr — 1 ta",
        "",
        "1. 📝 Laboratoriya",
        "     📘 Fizika",
        "     ⏰ 23:59 gacha — 1 kun 11 soat qoldi",
        "     ❌ topshirilmagan",
    ]
    start = markup.inline_keyboard[0][0]
    assert start.text == "▶️ 1. 📝 Laboratoriya" and start.callback_data == MoodleCb(action="begin", id=1).pack()
    assert "yarim tungacha (24:00) — 5 kun 12 soat qoldi" in day_view(boards(), 20261231, NOW)[0]

    locked, markup = day_view(boards(), 20261228, NOW)
    assert "🔒 28-dek 08:00 da ochiladi" in locked and markup.inline_keyboard[0][0].text.startswith("🔒")
    assert "qolmadi" in day_view(boards(), 20270115, NOW)[0]


def test_views_fit_telegram_limits():
    many = [item(i, "x" * 200, f"{1 + i % 28} January 2027, 11:59 PM", site="draft") for i in range(200)]
    board = [build_board(MoodleCourse(OWNER, 1, "F" * 140), many, NOW)]
    assert len(days_view(board, NOW)[0]) < 4000
    same = [replace(m, closes_at="1 January 2027, 11:59 PM") for m in many]
    text, markup = day_view([build_board(MoodleCourse(OWNER, 1, "F" * 140), same, NOW)], 20270101, NOW)
    assert len(text) < 4000 and "yana 185 ta" in text and len(markup.inline_keyboard) == 16


def test_time_left():
    assert time_left(timedelta(hours=3, minutes=5)) == "3 soat 5 daqiqa qoldi"
    assert time_left(timedelta(minutes=40, seconds=30)) == "40 daqiqa qoldi" and time_left(timedelta(days=2)) == "2 kun qoldi"


def test_begin_assignment_selects_course_notebook(tmp_path: Path):
    with FakeMoodle() as site:
        h = connect(tmp_path, site)
        h.press(ui.NewBook(subject="kimyo", sheets=12).pack())
        h.store.upsert_moodle_item(item(9, "Uy ishi", "1 January 2099, 9:00 AM", course=COURSE))  # type: ignore[attr-defined]
        assert "Uy ishi" in texts(h.press(MoodleCb(action="days").pack()))
        calls = h.press(MoodleCb(action="begin", id=9).pack())
        course = h.store.moodle_course(OWNER, COURSE)  # type: ignore[attr-defined]
        assert h.store.active_id(OWNER) == course.notebook_id
        assert "▶️ Boshladik: Uy ishi" in texts(calls) and "o'zingiz yuklaysiz" in texts(calls)

        # Test bir bosishda boshlanib ketmaydi: avval ma'lumoti va boshlash tugmasi chiqadi
        assert "Testni chatda yechish" in buttons(h.press(MoodleCb(action="begin", id=QUIZ).pack()))
        assert not site.started


class Clock:
    """Trigger aylanishini berilgan vaqtda bajaradi va shu paytda ketgan so'rovlarni qaytaradi."""

    def __init__(self, h: Harness, minutes: int = 60, *, greeted: bool = True) -> None:
        self.h = h
        if greeted:  # testlar haqiqiy 1-yanvarda yuritilsa ham tabrik aralashmasin
            for year in (datetime.now(TASHKENT).year, datetime.now(TASHKENT).year + 1):
                h.store.mark_sent(OWNER, f"new-year-{year}")
        self.triggers = Triggers(h.bot, h.store, replace(h.dp["config"], moodle_sync_minutes=minutes))

    def at(self, now: datetime) -> list[TelegramMethod[Any]]:
        start = len(self.h.session.calls)
        asyncio.run(self.triggers.tick(now))
        return self.h.session.calls[start:]


def with_task(h: Harness, closes: str, **extra: Any) -> None:
    h.store.save_moodle_profile(MoodleProfile(OWNER, "http://localhost:1", "u"))  # type: ignore[attr-defined]
    book = h.store.create_notebook(OWNER, sheets=12, paper=Paper.GRID, title="Fizika")
    h.store.upsert_moodle_course(MoodleCourse(OWNER, 1, "Fizika", notebook_id=book.id))  # type: ignore[attr-defined]
    h.store.upsert_moodle_item(item(1, "Laboratoriya", closes))  # type: ignore[attr-defined]
    h.store.set_site_status(OWNER, 1, extra.get("site", "none"))


def test_reminders_at_24_and_3_hours_once(tmp_path: Path):
    h = Harness(tmp_path)
    with_task(h, "27 December 2026, 11:59 PM")
    clock, end = Clock(h, 0), datetime(2026, 12, 27, 23, 59, tzinfo=TASHKENT)
    assert clock.at(end - timedelta(hours=30)) == []
    assert clock.at(end - timedelta(hours=23)) == [], "tunda bezovta qilinmaydi"
    morning = clock.at(datetime(2026, 12, 27, 8, 0, tzinfo=TASHKENT))
    assert "⏰ Muddat yaqinlashdi!" in texts(morning) and "15 soat 59 daqiqa qoldi" in texts(morning)
    assert "▶️ 1. 📝 Laboratoriya" in buttons(morning)
    assert clock.at(end - timedelta(hours=10)) == []
    assert "2 soat 59 daqiqa" in texts(clock.at(end - timedelta(hours=2, minutes=59)))
    assert Clock(h, 0).at(end - timedelta(hours=1)) == [], "qayta ishga tushganda takrorlanmaydi"
    assert clock.at(end + timedelta(hours=1)) == []

    h.store.upsert_moodle_item(item(1, "Laboratoriya", "29 December 2026, 11:59 PM"))  # type: ignore[attr-defined]
    assert "Muddat yaqinlashdi" in texts(clock.at(datetime(2026, 12, 29, 12, 0, tzinfo=TASHKENT))), "uzaytirilgan muddat"


def test_late_first_reminder_does_not_repeat_as_daily(tmp_path: Path):
    h = Harness(tmp_path)
    with_task(h, "26 December 2026, 2:00 PM")
    clock = Clock(h, 0)
    assert len(clock.at(NOW)) == 1 and clock.at(NOW + timedelta(minutes=1)) == []


def test_done_task_is_not_reminded(tmp_path: Path):
    h = Harness(tmp_path)
    with_task(h, "26 December 2026, 2:00 PM", site="submitted")
    assert Clock(h, 0).at(NOW) == []


def test_blocked_chat_does_not_break_or_repeat(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    h = Harness(tmp_path)
    with_task(h, "26 December 2026, 2:00 PM")
    real, tries = h.session.make_request, []

    async def blocked(bot: Any, method: Any, timeout: int | None = None) -> Any:
        if isinstance(method, SendMessage):
            tries.append(method)
            raise TelegramForbiddenError(method=method, message="bot was blocked by the user")
        return await real(bot, method, timeout)

    monkeypatch.setattr(h.session, "make_request", blocked)
    clock = Clock(h, 0)
    clock.at(NOW)
    clock.at(NOW + timedelta(minutes=1))
    assert len(tries) == 1


def test_auto_sync_announces_only_new_items(tmp_path: Path):
    with FakeMoodle() as site:
        h = connect(tmp_path, site)
        clock, now = Clock(h), datetime.now(TASHKENT)
        logins = site.logins
        assert clock.at(now) == [] and site.logins == logins, "yaqinda sinxronlangan"
        assert clock.at(now + timedelta(minutes=61)) == [] and site.logins == logins + 1

        h.store.conn.execute("DELETE FROM moodle_items")
        calls = clock.at(now + timedelta(minutes=125))
        assert "🔔 Yangi topshiriq va testlar: 1 ta" in texts(calls) and "📘 Oliy matematika · 1" in buttons(calls)

        h.press(QuizCb(action="start", item_id=QUIZ).pack())
        before = site.logins
        clock.at(now + timedelta(minutes=300))
        assert site.logins == before, "test ishlanayotganda sayt sessiyasiga tegilmaydi"


def test_wrong_password_stops_auto_sync_and_tells_once(tmp_path: Path):
    with FakeMoodle() as site:
        h = connect(tmp_path, site)
        h.store.conn.execute("UPDATE moodle_profiles SET username = 'eski'")
        clock, now, logins = Clock(h), datetime.now(TASHKENT), site.logins
        assert "Avtomatik tekshiruv to'xtadi" in texts(clock.at(now + timedelta(hours=2)))
        assert clock.at(now + timedelta(hours=4)) == [] and site.logins == logins + 1


def test_new_year_greeting_reaches_every_user_by_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Egasi (Moodle profilisiz), profil biriktirilgan odam va profili o'chgan a'zo — har kim o'z ismi bilan."""
    h = Harness(tmp_path)
    h.store.save_moodle_profile(MoodleProfile(STRANGER, "http://localhost:1", "u", full_name="O‘KTAM ALIYEV"))  # type: ignore[attr-defined]
    h.store.add_member(STRANGER, OWNER)
    h.store.add_member(7777, OWNER)
    real, names = h.session.make_request, {OWNER: "Bunyod", 7777: "Malika"}

    async def with_names(bot: Any, method: Any, timeout: int | None = None) -> Any:
        if isinstance(method, GetChat):
            return Chat(id=int(method.chat_id), type="private", first_name=names[int(method.chat_id)])
        return await real(bot, method, timeout)

    monkeypatch.setattr(h.session, "make_request", with_names)
    calls = Clock(h, 0, greeted=False).at(datetime(2027, 1, 1, 0, 0, tzinfo=TASHKENT))
    greeted = {c.chat_id: c.text.split("!")[0] for c in calls if isinstance(c, SendMessage)}
    start = "🎄✨ Yangi yil muborak, "
    assert greeted == {OWNER: start + "Bunyod", STRANGER: start + "O‘ktam", 7777: start + "Malika"}


def test_new_year_greeting_once_per_person(tmp_path: Path):
    h = Harness(tmp_path)
    h.store.save_moodle_profile(MoodleProfile(STRANGER, "http://localhost:1", "u", full_name="SARVARJON ASXATOV"))  # type: ignore[attr-defined]
    midnight = datetime(2027, 1, 1, 0, 0, tzinfo=TASHKENT)
    clock = Clock(h, 0, greeted=False)
    assert clock.at(midnight - timedelta(minutes=1)) == []
    calls = clock.at(midnight)
    assert [c.chat_id for c in calls if isinstance(c, SendMessage)] == [OWNER, STRANGER]
    assert "Yangi yil muborak!" in texts(calls) and "Yangi yil muborak, Sarvarjon!" in texts(calls)
    assert "2027-yil" in texts(calls)
    assert clock.at(midnight + timedelta(minutes=1)) == []
    assert Clock(h, 0, greeted=False).at(midnight + timedelta(hours=9)) == [], "qayta ishga tushganda takrorlanmaydi"
    late = clock.at(datetime(2028, 1, 1, 15, 0, tzinfo=TASHKENT))
    assert sum(isinstance(c, SendMessage) for c in late) == 2, "keyingi yil, kechikib bo'lsa ham"
    assert clock.at(datetime(2029, 1, 2, 0, 0, tzinfo=TASHKENT)) == []


def test_own_deadline_survives_sync(tmp_path: Path):
    """Saytda muddati yo'q testga qo'yilgan muddat sinxronlashdan keyin ham qoladi; saytniki chiqsa, o'shanisi olinadi."""
    with FakeMoodle() as site:
        h = connect(tmp_path, site)
        h.store.conn.execute("UPDATE moodle_items SET closes_at = '1 January 2027, 12:00 AM'")
        h.press(MoodleCb(action="sync").pack())
        assert h.store.moodle_item(OWNER, QUIZ).closes_at == "1 January 2027, 12:00 AM"  # type: ignore[attr-defined]
        site.closes = "Sunday, 10 January 2027, 9:00 AM"
        h.press(MoodleCb(action="sync").pack())
        assert h.store.moodle_item(OWNER, QUIZ).closes_at == "10 January 2027, 9:00 AM"  # type: ignore[attr-defined]


def test_sync_result_does_not_undo_user_changes(tmp_path: Path):
    h = Harness(tmp_path)
    with_task(h, "26 December 2026, 2:00 PM")
    h.store.delete_moodle_profile(OWNER)  # type: ignore[attr-defined]
    h.store.mark_synced(OWNER, "u", 1.0, None)
    assert h.store.moodle_profile(OWNER) is None  # type: ignore[attr-defined]
    assert load_boards(h.store, OWNER) == ([], 0)
