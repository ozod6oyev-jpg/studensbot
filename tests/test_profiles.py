"""Profil ulash: saytda tekshirish, ma'lumotni chatga chiqarish, Telegram ID ga biriktirish."""

from __future__ import annotations

from pathlib import Path

from aiogram.methods import DeleteMessage

from daftar.bot import ui
from daftar.bot.moodle import MoodleCb
from tests.fake_moodle import PASSWORD, USER, FakeMoodle
from tests.test_bot import OWNER, STRANGER, Harness, sent
from tests.test_quiz_flow import buttons, texts


def login(h: Harness, site: FakeMoodle, password: str = PASSWORD, chat_id: int = OWNER) -> str:
    h.text(ui.L.moodle, chat_id)
    h.press(MoodleCb(action="setup").pack(), chat_id)
    h.text(site.url, chat_id)
    h.text(USER, chat_id)
    calls = h.text(password, chat_id)
    assert sent(calls, DeleteMessage), "parol xabari chatdan o'chirilishi kerak"
    return texts(calls)


def act(h: Harness, action: str, target: int = 0, chat_id: int = OWNER) -> str:
    calls = h.press(MoodleCb(action=action, id=target).pack(), chat_id)
    return texts(calls) + "\n" + buttons(calls)


def test_password_is_checked_and_profile_shown(tmp_path: Path):
    with FakeMoodle() as site:
        h = Harness(tmp_path)
        assert "Profil saqlanmadi" in login(h, site, "xato-parol")
        assert h.store.moodle_profile(OWNER) is None  # type: ignore[attr-defined]

        shown = texts(h.text(PASSWORD))
        assert "🎓 Ali Valiyev" in shown and "Email address: ali@example.uz" in shown
        assert "1. Oliy matematika" in shown and PASSWORD not in shown
        assert "sizga biriktirildi" in act(h, "attach_self")
        assert PASSWORD not in h.store.moodle_profile(OWNER).secret  # type: ignore[attr-defined]


def test_attached_person_enters_own_profile_on_start(tmp_path: Path):
    with FakeMoodle() as site:
        h = Harness(tmp_path)
        assert h.text("/start", STRANGER) == []
        login(h, site)
        assert "faqat raqamlardan" in texts(h.text("@ali"))
        assert f"{STRANGER} ga biriktirildi" in texts(h.text(str(STRANGER)))
        assert h.store.moodle_profile(OWNER) is None  # type: ignore[attr-defined]

        calls = h.text("/start", STRANGER)
        assert "🎓 Ali Valiyev" in texts(calls) and "Oliy matematika" in texts(calls)
        assert "Hozir sinxronlash" in buttons(calls) and "Profillar" not in buttons(calls)

        # Biriktirilgan odam boshqalarning profilini ko'ra olmaydi va hech kimga ruxsat bera olmaydi
        assert act(h, "profiles", chat_id=STRANGER).strip() == ""
        assert act(h, "open_profile", STRANGER, chat_id=STRANGER).strip() == ""
        login(h, site, chat_id=STRANGER)
        assert "biriktirilsin" not in texts(h.text("777777", STRANGER))
        assert h.store.members() == [STRANGER]

        assert str(STRANGER) in act(h, "profiles")
        assert "Uzilsinmi" in act(h, "detach", STRANGER)
        act(h, "detach_yes", STRANGER)
        assert h.text("/start", STRANGER) == []


def test_replacing_someones_profile_needs_second_confirmation(tmp_path: Path):
    with FakeMoodle() as site:
        h = Harness(tmp_path)
        login(h, site)
        h.text(str(STRANGER))
        old = h.store.moodle_profile(STRANGER)  # type: ignore[attr-defined]
        old.username = "boshqa"
        h.store.save_moodle_profile(old)  # type: ignore[attr-defined]
        login(h, site)
        assert "allaqachon" in texts(h.text(str(STRANGER)))
        assert h.store.moodle_profile(STRANGER).username == "boshqa"  # type: ignore[attr-defined]
        assert "biriktirildi" in texts(h.text(str(STRANGER)))
        assert h.store.moodle_profile(STRANGER).username == USER  # type: ignore[attr-defined]


def test_start_reports_unreachable_site(tmp_path: Path):
    with FakeMoodle() as site:
        h = Harness(tmp_path)
        login(h, site)
        act(h, "attach_self")
    assert "Profilga kirib bo'lmadi" in texts(h.text("/start"))
