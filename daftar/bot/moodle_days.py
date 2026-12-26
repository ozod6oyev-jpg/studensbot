"""Eng yaqin topshiriqlar kunlar bo'yicha (Toshkent vaqti): kunlar → kun ichidagi topshiriqlar → boshlash."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from daftar.bot.moodle_board import ICONS, CourseBoard, MoodleCb, cut
from daftar.moodle.dates import TASHKENT, parse_moodle_date
from daftar.moodle.status import status_label
from daftar.store import MoodleCourse, MoodleItem

WEEKDAYS = ("dushanba", "seshanba", "chorshanba", "payshanba", "juma", "shanba", "yakshanba")
MONTHS = (
    "yanvar", "fevral", "mart", "aprel", "may", "iyun",
    "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr",
)  # fmt: skip
MAX_DAYS = 10
MAX_TITLES = 4
MAX_DAY_ITEMS = 15

Task = tuple[MoodleCourse, MoodleItem, datetime]


def deadline_day(closes: datetime) -> date:
    """00:00 dagi muddat oldingi kunniki: «1-yanvar 00:00» — aslida 31-dekabr yarim tungacha."""
    return (closes - timedelta(minutes=1)).date()


def deadline_time(closes: datetime) -> str:
    return "yarim tungacha (24:00)" if (closes.hour, closes.minute) == (0, 0) else f"{closes:%H:%M} gacha"


def time_left(delta: timedelta) -> str:
    minutes = max(0, int(delta.total_seconds() // 60))
    days, hours = minutes // 1440, minutes % 1440 // 60
    if days:
        return f"{days} kun {hours} soat qoldi" if hours else f"{days} kun qoldi"
    return f"{hours} soat {minutes % 60} daqiqa qoldi" if hours else f"{minutes} daqiqa qoldi"


def day_name(day: date, today: date) -> str:
    text = f"{day.day}-{MONTHS[day.month - 1]}"
    near = {0: "Bugun", 1: "Ertaga"}.get((day - today).days)
    return f"{near}, {text}" if near else f"{text}, {WEEKDAYS[day.weekday()]}"


def by_days(boards: list[CourseBoard], now: datetime) -> dict[date, list[Task]]:
    """Muddati hali o'tmagan, bajarilmagan topshiriqlar — tugash kuni bo'yicha."""
    tasks: list[Task] = []
    for board in boards:
        for item in (*board.todo, *board.upcoming):
            closes = parse_moodle_date(item.closes_at)
            if closes is not None and closes > now:
                tasks.append((board.course, item, closes))
    days: dict[date, list[Task]] = {}
    for task in sorted(tasks, key=lambda t: t[2]):
        days.setdefault(deadline_day(task[2]), []).append(task)
    return days


def days_view(boards: list[CourseBoard], now: datetime | None = None) -> tuple[str, InlineKeyboardMarkup]:
    now = now or datetime.now(TASHKENT)
    today, days = now.date(), by_days(boards, now)
    lines = [
        "📅 Eng yaqin topshiriqlar",
        f"🕐 Hozir: {now.day}-{MONTHS[now.month - 1]}, {WEEKDAYS[now.weekday()]}, {now:%H:%M} (Toshkent)",
    ]
    if today not in days:
        lines.extend(["", "Bugun topshiradigan narsa yo'q."])
    kb = InlineKeyboardBuilder()
    for day, tasks in list(days.items())[:MAX_DAYS]:
        lines.extend(["", f"📌 {day_name(day, today)} — {len(tasks)} ta"])
        lines.extend(
            f"     {ICONS.get(item.kind, '📄')} {cut(item.title, 42)} · {cut(course.fullname, 20)}"
            for course, item, _ in tasks[:MAX_TITLES]
        )
        if len(tasks) > MAX_TITLES:
            lines.append(f"     … yana {len(tasks) - MAX_TITLES} ta")
        kb.button(
            text=f"{day_name(day, today)} · {len(tasks)}", callback_data=MoodleCb(action="day", id=int(f"{day:%Y%m%d}"))
        )
    undated = sum(parse_moodle_date(item.closes_at) is None for board in boards for item in board.todo)
    if undated:
        lines.extend(["", f"♾ Muddati ko'rsatilmagan: {undated} ta («🟢 Hozir ochiq» ro'yxatida)"])
    if days:
        lines.extend(["", "Kunni tanlang 👇"])
    kb.button(text="⬅️ Fanlar", callback_data=MoodleCb(action="courses"))
    kb.adjust(1)
    return "\n".join(lines)[:4000], kb.as_markup()


def task_lines(number: int, task: Task, now: datetime) -> list[str]:
    course, item, closes = task
    label = status_label(item, now)
    return [
        f"{number}. {ICONS.get(item.kind, '📄')} {cut(item.title, 60)}{' 📎' if item.attachments else ''}",
        f"     📘 {cut(course.fullname, 60)}",
        f"     ⏰ {deadline_time(closes)} — {time_left(closes - now)}",
        *([f"     {label}"] if label else []),
    ]


def start_button(kb: InlineKeyboardBuilder, number: int, item: MoodleItem, now: datetime) -> None:
    opens = parse_moodle_date(item.opens_at)
    locked = opens is not None and opens > now
    kb.button(
        text=f"{'🔒' if locked else '▶️'} {number}. {ICONS.get(item.kind, '📄')} {cut(item.title, 40)}",
        callback_data=MoodleCb(action="open_item" if locked else "begin", id=item.moodle_item_id),
    )


def day_view(boards: list[CourseBoard], key: int, now: datetime | None = None) -> tuple[str, InlineKeyboardMarkup]:
    """`key` — YYYYMMDD ko'rinishidagi kun."""
    now = now or datetime.now(TASHKENT)
    day = date(key // 10000, key // 100 % 100, key % 100)
    tasks = by_days(boards, now).get(day, [])
    lines, kb = [f"📅 {day_name(day, now.date())} — {len(tasks)} ta"], InlineKeyboardBuilder()
    for number, task in enumerate(tasks[:MAX_DAY_ITEMS], start=1):
        lines.extend(["", *task_lines(number, task, now)])
        start_button(kb, number, task[1], now)
    if len(tasks) > MAX_DAY_ITEMS:
        lines.extend(["", f"… yana {len(tasks) - MAX_DAY_ITEMS} ta («🟢 Hozir ochiq» ro'yxatida)"])
    lines.extend(["", "▶️ Hozir boshlash uchun topshiriqni bosing 👇" if tasks else "Bu kunga topshiriq qolmadi."])
    kb.button(text="⬅️ Kunlar", callback_data=MoodleCb(action="days"))
    kb.adjust(1)
    return "\n".join(lines)[:4000], kb.as_markup()
