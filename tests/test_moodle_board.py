"""Topshiriqlar fanlar bo'yicha: sanalar, tartib, bitta xabarda ko'rinish."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

import pytest

from daftar.bot.moodle_board import (
    MoodleCb,
    agenda_view,
    board_keyboard,
    board_text,
    build_board,
    course_keyboard,
    course_text,
    sort_boards,
)
from daftar.moodle.dates import TASHKENT, parse_moodle_date, short_date
from daftar.moodle.parser import parse_assignment_html
from daftar.moodle.status import status_label
from daftar.store import MoodleCourse, MoodleItem
from daftar.store.db import MIGRATIONS, connect

NOW = datetime(2026, 12, 26, 12, 0, tzinfo=TASHKENT)


@pytest.mark.parametrize(
    ("text", "short"),
    [
        ("Sunday, 27 December 2026, 11:59 PM", "27-dek 23:59"),
        ("Sunday, 10 January 2027, 12:00 AM", "10-yan 00:00"),
        ("воскресенье, 27 декабря 2026, 23:59", "27-dek 23:59"),
        ("Yakshanba, 7 Iyun 2026, 09:05", "7-iyn 09:05"),
        ("2026-12-30 08:00", "30-dek 08:00"),
        ("5 мая 2026", "5-may 23:59"),
    ],
)
def test_dates_in_three_languages(text: str, short: str):
    moment = parse_moodle_date(text)
    assert moment is not None and short_date(moment) == short


@pytest.mark.parametrize("text", [None, "", "course index", "40 December 2026", "3 olma 2026"])
def test_not_a_date(text: str | None):
    assert parse_moodle_date(text) is None


def page(body: str, kind: str = "assign"):
    return parse_assignment_html(body, "https://x.uz", course_id=1, item_id=2, title="T", url="u", kind=kind)


def test_drawer_button_is_not_opening_date():
    drawer = "<button>Open course index</button> <div>Fizika</div> <div><strong>{}</strong> Tuesday, 5 January 2027, 11:59 PM</div>"
    quiz = page(drawer.format("Closes:"), "quiz")
    assert quiz.opens_at is None and quiz.closes_at == "5 January 2027, 11:59 PM"
    both = page("<strong>Opened:</strong> Monday, 7 December 2026, 12:00 AM <strong>Due:</strong> 8 December 2026, 1:00 PM")
    assert (both.opens_at, both.closes_at) == ("7 December 2026, 12:00 AM", "8 December 2026, 1:00 PM")


@pytest.mark.parametrize(
    ("kind", "body", "status", "grade"),
    [
        ("assign", '<td class="submissionstatussubmitted cell c1">Submitted for grading</td>', "submitted", ""),
        ("assign", '<td class="submissionstatusdraft cell c1">Draft</td>', "draft", ""),
        ("assign", '<td class="cell c1">No submissions have been made yet</td>', "none", ""),
        (
            "assign",
            '<td class="submissionstatussubmitted">Yuborilgan</td><td class="submissiongraded">Baholangan</td>'
            '<div class="feedback"><table><tr><th>Baho</th><td>85,50&nbsp;/ 100,00</td></tr></table></div>',
            "graded",
            "85.5 / 100",
        ),
        ("assign", '<td class="submissionnotgraded cell">Not graded</td>', "none", ""),
        ("quiz", '<table class="quizattemptsummary"><td>In progress</td></table>', "in_progress", ""),
        ("quiz", '<table class="quizattemptsummary"><td>Finished</td></table>', "finished", ""),
        ("quiz", "<p>Attempts allowed: 1. Grade to pass: 5.00 out of 10.00</p>", "none", ""),
        ("resource", "<p>kitob</p>", "", ""),
    ],
)
def test_status_is_read_from_site(kind: str, body: str, status: str, grade: str):
    parsed = page(body.replace("&nbsp;", " "), kind)
    assert (parsed.site_status, parsed.site_grade) == (status, grade)


def test_status_labels():
    def label(kind: str, status: str, grade: str = "", opens: str | None = None) -> str:
        entry = MoodleItem(1, 1, 1, kind, "t", opens_at=opens, site_status=status, site_grade=grade)
        return status_label(entry, NOW)

    assert label("assign", "graded", "85 / 100") == "✅ baholangan: 85 / 100"
    assert label("assign", "none") == "❌ topshirilmagan" and label("quiz", "none") == "❌ ishlanmagan"
    assert label("quiz", "none", opens="3 January 2027, 9:00 AM") == "🔒 3-yan 09:00 da ochiladi"
    assert label("quiz", "") == ""


def item(
    i: int, title: str, closes: str | None = None, kind: str = "assign", status: str = "notified", site: str = "none",
    opens: str | None = None,
) -> MoodleItem:
    return MoodleItem(1, i, 10, kind, title, opens_at=opens, closes_at=closes, status=status, site_status=site)


def test_course_page_is_ordered_by_deadline():
    board = build_board(
        MoodleCourse(1, 10, "Fizika", notebook_id="nb"),
        [
            item(1, "muddatsiz"),
            item(2, "kechroq", "5 January 2027, 11:59 PM", "quiz", "new"),
            item(3, "o'tgan", "10 December 2026, 9:18 AM", "quiz"),
            item(4, "yaqin", "27 December 2026, 11:59 PM"),
            item(5, "topshirilgan", "27 December 2026, 11:59 PM", site="graded"),
            item(6, "kitob", kind="resource", site=""),
            item(7, "ochilmagan", "9 January 2027, 9:00 AM", "quiz", opens="3 January 2027, 9:00 AM"),
        ],
        NOW,
    )
    assert [i.moodle_item_id for i in board.ordered] == [4, 2, 1, 7, 3, 5, 6]
    text = course_text(board, NOW)
    assert text.split("\n") == [
        "📘 Fizika",
        "",
        "🟢 Hozir ochiq (3)",
        "1. 📝 yaqin",
        "     ❌ topshirilmagan · ⏰ 27-dek 23:59",
        "2. 🆕 🧪 kechroq",
        "     ❌ ishlanmagan · ⏰ 5-yan 23:59",
        "3. 📝 muddatsiz",
        "     ❌ topshirilmagan",
        "",
        "🔜 Oldinda — hali ochilmagan (1)",
        "4. 🧪 ochilmagan",
        "     🔒 3-yan 09:00 da ochiladi · ⏰ 9-yan 09:00",
        "",
        "⌛ Muddati o'tgan (1)",
        "5. 🧪 o'tgan",
        "     ❌ ishlanmagan · ⏰ 10-dek 09:18",
        "",
        "✅ Bajarilgan (1)",
        "6. 📝 topshirilgan",
        "     ✅ baholangan",
        "",
        "📄 Materiallar (1)",
        "7. 📄 kitob",
        "",
        "Ochish uchun topshiriqni bosing 👇",
    ]
    labels = [row[0].text for row in course_keyboard(board).inline_keyboard]
    assert labels[0] == "1. 📝 yaqin" and labels[3] == "4. 🧪 ochilmagan"
    assert labels[-2:] == ["📓 Fan daftari", "⬅️ Fanlar"] and len(labels) == 9


def test_agenda_joins_all_subjects():
    def course(i: int, name: str, *items: MoodleItem):
        return build_board(MoodleCourse(1, i, name), list(items), NOW)

    boards = [
        course(1, "Kimyo", item(1, "muddatsiz"), item(2, "keyin", "9 January 2027, 9:00 AM")),
        course(2, "Fizika", item(3, "lab", "27 December 2026, 11:59 PM"), item(4, "oraliq", opens="3 January 2027, 9:00 AM")),
    ]
    text, markup = agenda_view(boards, "open", now=NOW)
    assert text.startswith("🟢 Hozir ochiq topshiriqlar (3)")
    assert "1. 📝 lab\n     📘 Fizika\n     ❌ topshirilmagan · ⏰ 27-dek 23:59\n2. 📝 keyin\n     📘 Kimyo" in text
    assert [r[0].text for r in markup.inline_keyboard] == [
        "1. 📝 lab · Fizika", "2. 📝 keyin · Kimyo", "3. 📝 muddatsiz · Kimyo", "⬅️ Fanlar",
    ]  # fmt: skip
    assert markup.inline_keyboard[0][0].callback_data == MoodleCb(action="open_item", id=3).pack()

    later, _ = agenda_view(boards, "next", now=NOW)
    assert "(1)" in later and "1. 📝 oraliq\n     📘 Fizika\n     🔒 3-yan 09:00 da ochiladi" in later
    assert "Hozircha yo'q" in agenda_view([], "next")[0]


def test_agenda_pages():
    items = [item(i, "y" * 200, "5 January 2027, 11:59 PM", site="draft") for i in range(23)]
    boards = [build_board(MoodleCourse(1, 1, "F" * 140), items, NOW)]
    seen: list[str] = []
    for page_number, turns in ((0, ["Keyingi ▶️"]), (1, ["◀️ Oldingi", "Keyingi ▶️"]), (2, ["◀️ Oldingi"])):
        text, markup = agenda_view(boards, "open", page_number, NOW)
        assert f"{page_number + 1}/3-sahifa" in text and len(text) < 4000
        assert [b.text for b in markup.inline_keyboard[-2]] == turns
        seen += [r[0].callback_data for r in markup.inline_keyboard[:-2]]  # type: ignore[misc]
    assert len(seen) == len(set(seen)) == 23


def test_board_lists_each_subject_once_nearest_deadline_first():
    def course(i: int, name: str, *items: MoodleItem):
        return build_board(MoodleCourse(1, i, name), list(items), NOW)

    boards = sort_boards(
        [
            course(1, "Bo'sh fan"),
            course(2, "Xorijiy til", item(1, "Homework 1"), item(2, "test 1", kind="quiz")),
            course(3, "Fizika", item(3, "lab", "27 December 2026, 11:59 PM", status="new")),
        ]
    )
    text = board_text(boards, "Sarlavha", hidden=2)
    assert text.index("Fizika") < text.index("Xorijiy til") < text.index("Bo'sh fan")
    assert "🆕 1 · 📝 1 topshiriq · ⏰ 27-dek 23:59" in text and "📝 1 topshiriq · 🧪 1 test" in text
    assert "ochiq topshiriq yo'q" in text and "Yana 2 ta fan bor" in text
    labels = [row[0].text for row in board_keyboard(boards).inline_keyboard]
    assert labels == ["📅 Eng yaqin topshiriqlar", "🟢 Hozir ochiq · 3", "📘 Fizika · 1", "📘 Xorijiy til · 2", "📘 Bo'sh fan", "⬅️ Moodle"]
    assert board_keyboard(boards).inline_keyboard[1][1].text == "🔜 Oldinda · 0"


def test_long_lists_fit_telegram_limits():
    board = build_board(MoodleCourse(1, 10, "F" * 140, notebook_id="n" * 12), [item(i, "x" * 200, "5 January 2027, 11:59 PM", site="draft") for i in range(90)], NOW)
    assert len(course_text(board)) < 4000 and "yana 65 ta" in course_text(board)
    assert sum(len(row) for row in course_keyboard(board).inline_keyboard) <= 100
    assert len(board_text([board] * 60, "S")) <= 4000


def test_migration_cleans_wrong_dates(tmp_path: Path):
    path = tmp_path / "old.sqlite3"
    old = sqlite3.connect(path)
    for script in MIGRATIONS[:3]:
        old.executescript(script)
    old.execute("PRAGMA user_version = 3")
    add = "INSERT INTO moodle_items (chat_id, moodle_item_id, moodle_course_id, kind, title, opens_at, closes_at, updated_at) VALUES (1, ?, 1, 'quiz', 't', ?, ?, 0)"
    old.execute(add, (1, "course index", "s: Tuesday, 5 January 2027, 11:59 PM"))
    old.execute(add, (2, "7 December 2026, 9:00 AM", None))
    old.commit()
    old.close()
    rows = [tuple(r) for r in connect(path).execute("SELECT opens_at, closes_at FROM moodle_items ORDER BY moodle_item_id")]
    assert rows == [(None, "Tuesday, 5 January 2027, 11:59 PM"), ("7 December 2026, 9:00 AM", None)]
