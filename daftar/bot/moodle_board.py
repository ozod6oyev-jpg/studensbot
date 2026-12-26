"""Moodle topshiriqlari chatda: bitta xabarda fanlar ro'yxati, fan ichida — tartiblangan topshiriqlar."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from daftar.bot import ui
from daftar.moodle.dates import TASHKENT, parse_moodle_date, short_date
from daftar.moodle.status import is_done, status_label
from daftar.store import MoodleCourse, MoodleItem

ICONS = {"assign": "📝", "quiz": "🧪"}
MAX_COURSES = 25
MAX_ITEMS = 25
PAGE = 10
"""Umumiy ro'yxatning bir sahifasidagi topshiriqlar."""


class MoodleCb(CallbackData, prefix="mdl"):
    action: str
    """menu | setup | sync | courses | agenda | days | day | begin | filter | open_course | open_item | delete | delete_yes
    | attach_self | profiles | open_profile | detach | detach_yes (oxirgi beshtasi — faqat bot egasiga)"""
    id: int = 0
    value: str = ""


def cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


@dataclass
class CourseBoard:
    """Bitta fan topshiriqlari. `todo` — hozir ochiqlari: avval yaqin muddatlilari, keyin muddatsizlari."""

    course: MoodleCourse
    todo: list[MoodleItem] = field(default_factory=list)
    upcoming: list[MoodleItem] = field(default_factory=list)
    """Hali ochilmaganlari, ochilish vaqti bo'yicha."""
    overdue: list[MoodleItem] = field(default_factory=list)
    done: list[MoodleItem] = field(default_factory=list)
    materials: list[MoodleItem] = field(default_factory=list)
    deadline: datetime | None = None
    """Bajarilmaganlar ichidagi eng yaqin muddat."""

    @property
    def fresh(self) -> int:
        return sum(item.status == "new" for item in (*self.todo, *self.upcoming, *self.overdue))

    @property
    def ordered(self) -> list[MoodleItem]:
        return [*self.todo, *self.upcoming, *self.overdue, *self.done, *self.materials]


def build_board(course: MoodleCourse, items: list[MoodleItem], now: datetime | None = None) -> CourseBoard:
    now = now or datetime.now(TASHKENT)
    board = CourseBoard(course)
    dated: list[tuple[datetime, MoodleItem]] = []
    undated: list[MoodleItem] = []
    later: list[tuple[datetime, MoodleItem]] = []
    for item in items:
        opens, closes = parse_moodle_date(item.opens_at), parse_moodle_date(item.closes_at)
        if item.kind not in ICONS:
            board.materials.append(item)
        elif is_done(item):
            board.done.append(item)
        elif opens is not None and opens > now:
            later.append((opens, item))
        elif closes is None:
            undated.append(item)
        elif closes < now:
            board.overdue.append(item)
        else:
            dated.append((closes, item))
    dated.sort(key=lambda pair: pair[0])
    board.todo = [item for _, item in dated] + undated
    board.upcoming = [item for _, item in sorted(later, key=lambda pair: pair[0])]
    board.deadline = dated[0][0] if dated else None
    return board


def sort_boards(boards: list[CourseBoard]) -> list[CourseBoard]:
    """Muddati yaqin fan birinchi, keyin ishi borlari, oxirida hammasi bajarilganlari."""
    far = datetime.max.replace(tzinfo=TASHKENT)
    return sorted(boards, key=lambda b: (b.deadline or far, not b.todo, b.course.fullname.casefold()))


def _course_line(board: CourseBoard) -> str:
    later = [f"🔜 oldinda {len(board.upcoming)}"] if board.upcoming else []
    if not board.todo:
        missed = [f"⌛ muddati o'tgan: {len(board.overdue)}"] if board.overdue else []
        tail = " · ".join([*later, *missed]) or "✅ ochiq topshiriq yo'q"
        return f"📘 {board.course.fullname}\n     {tail}"
    assigns = sum(item.kind == "assign" for item in board.todo)
    quizzes = len(board.todo) - assigns
    parts = [f"🆕 {board.fresh}"] if board.fresh else []
    parts += [f"📝 {assigns} topshiriq"] if assigns else []
    parts += [f"🧪 {quizzes} test"] if quizzes else []
    parts += [f"⏰ {short_date(board.deadline)}"] if board.deadline else []
    parts += later
    return f"📘 {board.course.fullname}\n     {' · '.join(parts)}"


def board_text(boards: list[CourseBoard], header: str, hidden: int = 0) -> str:
    lines = [header, ""]
    lines.extend(_course_line(board) for board in boards[:MAX_COURSES])
    if hidden:
        lines.extend(["", f"ℹ️ Yana {hidden} ta fan bor: «📚 Barcha fanlar» ni bosib, qayta sinxronlang."])
    lines.extend(["", "Fanni tanlang 👇"])
    return "\n".join(lines)[:4000]


def _open_button(kb: InlineKeyboardBuilder, number: int, item: MoodleItem, suffix: str = "") -> None:
    """Tugmada topshiriqning nomi turadi: qaysi biri ochilishi bosishdan oldin ko'rinadi."""
    title = cut(item.title, 28 if suffix else 45)
    kb.button(
        text=f"{number}. {ICONS.get(item.kind, '📄')} {title}{suffix}",
        callback_data=MoodleCb(action="open_item", id=item.moodle_item_id),
    )


def _item_lines(number: int, item: MoodleItem, now: datetime | None, course: str = "") -> list[str]:
    closes = parse_moodle_date(item.closes_at)
    fresh = "🆕 " if item.status == "new" and not is_done(item) else ""
    files = " 📎" if item.attachments else ""
    lines = [f"{number}. {fresh}{ICONS.get(item.kind, '📄')} {cut(item.title, 60)}{files}"]
    if course:
        lines.append(f"     📘 {cut(course, 60)}")
    label = status_label(item, now)
    details = [label] if label else []
    details += [f"⏰ {short_date(closes)}"] if closes and not is_done(item) else []
    if details:
        lines.append(f"     {' · '.join(details)}")
    return lines


def agenda(boards: list[CourseBoard], which: str) -> list[tuple[MoodleCourse, MoodleItem]]:
    """Barcha fanlar bo'yicha bitta ro'yxat: `open` — muddati bo'yicha, `next` — ochilish vaqti bo'yicha."""
    far = datetime.max.replace(tzinfo=TASHKENT)
    pairs = [(b.course, item) for b in boards for item in (b.upcoming if which == "next" else b.todo)]
    return sorted(
        pairs, key=lambda p: parse_moodle_date(p[1].opens_at if which == "next" else p[1].closes_at) or far
    )


def agenda_view(
    boards: list[CourseBoard], which: str, page: int = 0, now: datetime | None = None
) -> tuple[str, InlineKeyboardMarkup]:
    pairs = agenda(boards, which)
    pages = max(1, -(-len(pairs) // PAGE))
    page = min(max(page, 0), pages - 1)
    title = "🔜 Oldinda — hali ochilmagan" if which == "next" else "🟢 Hozir ochiq topshiriqlar"
    lines = [f"{title} ({len(pairs)})" + (f" · {page + 1}/{pages}-sahifa" if pages > 1 else ""), ""]
    kb, rows = InlineKeyboardBuilder(), []
    for number, (course, item) in enumerate(pairs[page * PAGE : (page + 1) * PAGE], start=page * PAGE + 1):
        lines.extend(_item_lines(number, item, now, course.fullname))
        _open_button(kb, number, item, f" · {cut(course.fullname, 18)}")
        rows.append(1)
    lines.extend(["", "Ochish uchun topshiriqni bosing 👇"] if pairs else ["Hozircha yo'q."])
    turns = [("◀️ Oldingi", page - 1)] if page else []
    turns += [("Keyingi ▶️", page + 1)] if page + 1 < pages else []
    for text, target in turns:
        kb.button(text=text, callback_data=MoodleCb(action="agenda", id=target, value=which))
    if turns:
        rows.append(len(turns))
    kb.button(text="⬅️ Fanlar", callback_data=MoodleCb(action="courses"))
    kb.adjust(*rows, 1)
    return "\n".join(lines)[:4000], kb.as_markup()


def board_keyboard(boards: list[CourseBoard]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📅 Eng yaqin topshiriqlar", callback_data=MoodleCb(action="days"))
    for text, which in (("🟢 Hozir ochiq", "open"), ("🔜 Oldinda", "next")):
        kb.button(
            text=f"{text} · {len(agenda(boards, which))}", callback_data=MoodleCb(action="agenda", value=which)
        )
    for board in boards[:MAX_COURSES]:
        count = f" · {len(board.todo)}" if board.todo else ""
        kb.button(
            text=f"📘 {cut(board.course.fullname, 40)}{count}",
            callback_data=MoodleCb(action="open_course", id=board.course.moodle_course_id),
        )
    kb.button(text="⬅️ Moodle", callback_data=MoodleCb(action="menu"))
    kb.adjust(1, 2, 1)
    return kb.as_markup()


def course_text(board: CourseBoard, now: datetime | None = None) -> str:
    lines, number = [f"📘 {board.course.fullname}"], 0
    for title, items in (
        ("🟢 Hozir ochiq", board.todo),
        ("🔜 Oldinda — hali ochilmagan", board.upcoming),
        ("⌛ Muddati o'tgan", board.overdue),
        ("✅ Bajarilgan", board.done),
        ("📄 Materiallar", board.materials),
    ):
        shown = items[: max(0, MAX_ITEMS - number)]
        if not shown:
            continue
        lines.extend(["", f"{title} ({len(items)})"])
        for item in shown:
            number += 1
            lines.extend(_item_lines(number, item, now))
    if not number:
        lines.extend(["", "Bu fanda hozircha topshiriq yoki test yo'q."])
        return "\n".join(lines)
    if len(board.ordered) > number:
        lines.append(f"… yana {len(board.ordered) - number} ta")
    if any(not item.site_status for item in (*board.todo, *board.overdue)):
        lines.extend(["", "ℹ️ Holatlar keyingi «🔄 Hozir sinxronlash» dan keyin ko'rinadi."])
    lines.extend(["", "Ochish uchun topshiriqni bosing 👇"])
    return "\n".join(lines)[:4000]


def course_keyboard(board: CourseBoard) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    items = board.ordered[:MAX_ITEMS]
    for number, item in enumerate(items, start=1):
        _open_button(kb, number, item)
    if board.course.notebook_id:
        kb.button(text="📓 Fan daftari", callback_data=ui.Book(action="open", id=board.course.notebook_id))
    kb.button(text="⬅️ Fanlar", callback_data=MoodleCb(action="courses"))
    kb.adjust(1)
    return kb.as_markup()
