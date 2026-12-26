"""Moodle moduli, saqlash va bot oqimlari uchun testlar."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from daftar.bot import ui
from daftar.bot.moodle import MoodleCb
from daftar.engine.style import Paper
from daftar.moodle.parser import (
    extract_file_text,
    parse_assignment_html,
    parse_course_items_html,
    parse_courses_html,
    parse_login_form,
)
from daftar.moodle.secrets import reveal_secret, seal_secret
from daftar.moodle.sync import (
    ensure_course_notebook,
    format_item_notification,
    matches_subject_filter,
)
from daftar.store import MoodleAttachment, MoodleCourse, MoodleItem, MoodleProfile, Store


def test_secret_roundtrip_and_wrong_key():
    sealed = seal_secret("my-pass-123", "secret-key")
    assert sealed.startswith("enc1:")
    assert "my-pass-123" not in sealed
    assert reveal_secret(sealed, "secret-key") == "my-pass-123"
    with pytest.raises(ValueError):
        reveal_secret(sealed, "other-key")


def test_parse_login_form_token_and_captcha():
    html = """
    <form id="login" action="/login/index.php" method="post">
      <input type="hidden" name="logintoken" value="abc123token" />
      <input name="username" />
      <input name="password" type="password" />
    </form>
    """
    info = parse_login_form(html, "https://masofaviy.tstu.uz")
    assert info.action == "https://masofaviy.tstu.uz/login/index.php"
    assert info.logintoken == "abc123token"
    assert info.has_captcha is False

    captcha_html = html + '<div class="g-recaptcha" data-sitekey="x"></div>'
    assert parse_login_form(captcha_html, "https://masofaviy.tstu.uz").has_captcha is True


def test_parse_courses_and_subject_filter():
    html = """
    <a href="/course/view.php?id=10">Oliy matematika</a>
    <a href="/course/view.php?id=11">Fizika 1</a>
    <a href="/course/view.php?id=1">Bosh sahifa</a>
    """
    courses = parse_courses_html(html, "https://masofaviy.tstu.uz")
    assert [(c.course_id, c.fullname) for c in courses] == [
        (10, "Oliy matematika"),
        (11, "Fizika 1"),
    ]
    assert matches_subject_filter("Oliy matematika", "matematika") is True
    assert matches_subject_filter("Fizika 1", "matematika") is False
    assert matches_subject_filter("Fizika 1", "all") is True


def test_parse_course_items_and_assignment_details():
    course_html = """
    <a href="/mod/assign/view.php?id=101">1-topshiriq Assignment</a>
    <a href="/mod/quiz/view.php?id=102">1-oraliq test Quiz</a>
    <a href="/mod/resource/view.php?id=103">Ma'ruza File</a>
    """
    items = parse_course_items_html(course_html, "https://masofaviy.tstu.uz", 10)
    assert [(i.item_id, i.kind, i.title) for i in items] == [
        (101, "assign", "1-topshiriq"),
        (102, "quiz", "1-oraliq test"),
        (103, "resource", "Ma'ruza"),
    ]

    assign_html = """
    <div id="intro"><p>1-5 misollarni yeching.</p></div>
    <div class="activity-dates">
      <div>Ochilgan: 2026-12-20 09:00</div>
      <div>Tugaydi: 2026-12-30 23:59</div>
    </div>
    <a href="https://masofaviy.tstu.uz/pluginfile.php/1/mod_assign/introattachment/0/variant1.pdf">variant1.pdf</a>
    """
    parsed = parse_assignment_html(
        assign_html,
        "https://masofaviy.tstu.uz",
        course_id=10,
        item_id=101,
        title="1-topshiriq",
        url="https://masofaviy.tstu.uz/mod/assign/view.php?id=101",
    )
    assert "1-5 misollarni yeching." in parsed.description
    assert parsed.opens_at == "2026-12-20 09:00"
    assert parsed.closes_at == "2026-12-30 23:59"
    assert len(parsed.attachments) == 1
    assert parsed.attachments[0].name == "variant1.pdf"


def test_extract_file_text_txt_and_docx(tmp_path: Path):
    txt = tmp_path / "vazifa.txt"
    txt.write_text("Integralni hisoblang", encoding="utf-8")
    assert extract_file_text(txt) == "Integralni hisoblang"

    docx = tmp_path / "vazifa.docx"
    with zipfile.ZipFile(docx, "w") as zf:
        zf.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body><w:p><w:r><w:t>Matritsa determinanti</w:t></w:r></w:p></w:body></w:document>",
        )
    assert extract_file_text(docx) == "Matritsa determinanti"


def test_store_moodle_and_96_sheet_course_notebook(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    chat_id = 42
    profile = MoodleProfile(
        chat_id=chat_id,
        base_url="https://masofaviy.tstu.uz",
        username="student01",
        secret=seal_secret("pw", "k"),
    )
    store.save_moodle_profile(profile)  # type: ignore[attr-defined]
    loaded = store.moodle_profile(chat_id)  # type: ignore[attr-defined]
    assert loaded is not None and loaded.username == "student01"

    course = store.upsert_moodle_course(  # type: ignore[attr-defined]
        MoodleCourse(chat_id=chat_id, moodle_course_id=10, fullname="Oliy matematika")
    )
    notebook, created = ensure_course_notebook(store, course)
    assert created is True
    assert notebook.sheets == 96
    assert notebook.paper == Paper.GRID
    assert ensure_course_notebook(store, course) == (notebook, False)

    item = MoodleItem(
        chat_id=chat_id,
        moodle_item_id=101,
        moodle_course_id=10,
        kind="assign",
        title="1-topshiriq",
        url="https://masofaviy.tstu.uz/mod/assign/view.php?id=101",
        description="1-5 misollar",
        opens_at="2026-12-20",
        closes_at="2026-12-30",
        attachments=[MoodleAttachment(name="variant1.pdf", url="https://masofaviy.tstu.uz/pluginfile.php/a")],
        ai_summary="Qisqa tahlil",
    )
    stored, is_new = store.upsert_moodle_item(item)  # type: ignore[attr-defined]
    assert is_new is True
    text = format_item_notification(course, stored)
    assert "Oliy matematika" in text
    assert "2026-12-30" in text
    assert "variant1.pdf" in text
    assert "Aniq nima qilinishini yozing" in text


def test_bot_moodle_menu_and_setup(tmp_path: Path):
    from dataclasses import replace

    from tests.fake_moodle import PASSWORD, USER, FakeMoodle
    from tests.test_bot import OWNER, Harness, texts

    with FakeMoodle() as site:
        h = Harness(tmp_path)
        h.dp["config"] = replace(h.dp["config"], moodle_default_url=site.url)
        assert "ulanmagan" in texts(h.text(ui.L.moodle))
        h.press(MoodleCb(action="setup").pack())
        h.text(".")  # standart manzil
        h.text(USER)
        h.text(PASSWORD)
        assert "sizga biriktirildi" in texts(h.press(MoodleCb(action="attach_self").pack()))
        profile = h.store.moodle_profile(OWNER)  # type: ignore[attr-defined]
        assert profile is not None
        assert (profile.username, profile.base_url) == (USER, site.url)
        assert profile.secret.startswith("enc1:") and PASSWORD not in profile.secret
