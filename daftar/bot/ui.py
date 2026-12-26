"""Bot interfeysi: tugma nomlari, matnlar va klaviaturalar — hammasi bir joyda."""

from __future__ import annotations

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from daftar.engine.fonts import CATEGORIES, LIBRARY
from daftar.engine.style import INKS, Paper
from daftar.notebook import SUBJECTS, Subject
from daftar.notebook.gallery import ENGLISH_FONTS, PAGE_SIZE, font_pages
from daftar.photo import LIGHTS
from daftar.store import SHEET_CHOICES, Notebook, Prefs

# ---------------------------------------------------------------------------- pastki menyu


class L:
    """Pastki menyu tugmalari."""

    write = "✍️ Matn kiritish"
    books = "📚 Daftarlar"
    new_book = "➕ Yangi daftar"
    settings = "⚙️ Sozlamalar"
    moodle = "🎓 Moodle"
    help = "ℹ️ Yordam"


MENU_LABELS = frozenset({L.write, L.books, L.new_book, L.settings, L.moodle, L.help})


def main_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=L.write), KeyboardButton(text=L.books)],
            [KeyboardButton(text=L.new_book), KeyboardButton(text=L.settings)],
            [KeyboardButton(text=L.moodle), KeyboardButton(text=L.help)],
        ],
        resize_keyboard=True,
    )


# ---------------------------------------------------------------------------- callback ma'lumotlari


class Book(CallbackData, prefix="nb"):
    action: str
    """open | write | last | pdf | undo | rename | delete | delete_yes | list"""
    id: str = ""


class NewBook(CallbackData, prefix="new"):
    subject: str = ""
    sheets: int = 0


class Guide(CallbackData, prefix="guide"):
    topic: str
    """math"""


class Pos(CallbackData, prefix="pos"):
    skip: int = 0
    new_side: bool = False
    reset: bool = False


class Set(CallbackData, prefix="set"):
    key: str
    """menu | ink | font | font_page | english | english_page | size | gap | wobble | math | send | shuffle |
    view | light | drawing | chat_id"""
    value: str = ""


# ---------------------------------------------------------------------------- yozuv sozlamalari

PAPER_LONG = {Paper.LINED: "yo'l-yo'l daftar", Paper.GRID: "katak daftar", Paper.PLAIN: "toza (A4) varaq"}
VIEWS = {"photo": "daftar surati", "scan": "toza varaq"}
DRAWINGS = {"pencil": "qalamda", "pen": "ruchkada"}
SIZES = (26, 30, 34, 38, 42, 46, 52)
WOBBLES = (("Tekis", 0.25), ("O'rtacha", 0.55), ("Jonli", 0.85))
GAPS = (("Zich", 1.45), ("O'rtacha", 1.65), ("Keng", 1.9))
"""Qator oralig'i — shrift o'lchamiga nisbatan."""


def nearest(options: tuple[tuple[str, float], ...], value: float) -> str:
    return min(options, key=lambda item: abs(item[1] - value))[0]


def gap_for(prefs: Prefs, ratio: float) -> float:
    return round(prefs.font_size * ratio)


def mark(text: str, selected: bool) -> str:
    return f"✅ {text}" if selected else text


# ---------------------------------------------------------------------------- matnlar


def welcome() -> str:
    return "\n".join(
        [
            "👋 Assalomu alaykum! Matningizni haqiqiy daftar varaqasidek qo'lda yozib beraman.",
            "",
            f"{L.new_book} — fanni va varaqlar sonini tanlaysiz, qog'ozi fanga mos bo'ladi.",
            f"{L.write} — yozish joyini tanlash; keyin shunchaki matn yuborasiz.",
            f"{L.books} — daftarlar: yozish, PDF, orqaga qaytarish, nom, o'chirish.",
            f"{L.settings} — siyoh, {len(LIBRARY)} shrift, o'lcham, qator oralig'i, matematika.",
            f"{L.help} — formulalar va qisqa qo'llanma.",
        ]
    )


def help_text() -> str:
    return "\n".join(
        [
            "ℹ️ Qo'llanma",
            "",
            "Matn yuborasiz — u faol daftarning oxirgi yozuvi tagidan davom etadi. Bet to'lsa,",
            "keyingi betga o'tadi. Har bet ochiq daftar surati bo'lib keladi; har daftarning",
            "qog'ozi va muqovasi, har suratning burchagi va yorug'ligi o'zgacha.",
            "Sarlavha o'rtada: qator boshiga # qo'ying (# 1-laboratoriya ishi).",
            "Xat boshi uchun qator boshiga Tab (yoki 4 ta bo'shliq o'rniga Tab) qo'ying.",
            "",
            "Matematika — oddiy yozasiz, daftarda qoidasi bilan chiqadi:",
            "• kasr: 1/2, (x+1)/(x-2), aralash son: 2 1/2",
            "• daraja va indeks: x^2, x^(n+1), a_n, x1 • ildiz: √16, √(x+1), ³√27",
            "• belgilar: >= <= != +- -> * || _|_ oo • modul: |x - 3|",
            "• limit: lim x->0 (sin x)/x • integral: ∫_0^1 x^2 dx • yig'indi: sum_(n=1)^oo 1/n^2",
            "• hosila: f'(x), dy/dx • vektor: vec(a), vec(AB) • burchak: ∠ABC = 90°",
            "• matritsa: (1 2; 3 4), determinant: |1 2; 3 4|",
            "• sistema: { x + y = 5; x - y = 1 (yoki har qatori { bilan)",
            "• LaTeX ham ishlaydi: \\frac{a}{b}, \\sqrt[3]{x}, \\vec{F}; aniq formula uchun $...$",
            "Hammasi rasmda — pastdagi tugmada.",
            "",
            "Fizika masalasi — ustunlarga o'zi joylashadi (Berilgan | XBS | Yechish):",
            "Berilgan:",
            "r = 10 sm = 0,1 m",
            "m = 2 kg",
            "Topish kerak: F = ?",
            "Yechish:",
            "F = mg = 2*9,8 = 19,6 N",
            "Bet oxirida joy yetmasa, masala maydaroq yozilib, shu betga sig'diriladi.",
            "Birliklar oddiy yoziladi: 9,8 m/s2, 10^3 kg/m3, N*m, J/(kg*K), 20 mkF.",
            "",
            "Ingliz tili daftarida harflar ulanmaydi, bosmaga yaqin yoziladi (shrifti sozlamada):",
            "• transkripsiya: though [ðəʊ], measure [ˈmeʒə] • belgi: ✓ ✗ • bo'sh joy: ____",
            "• tagiga chizish: so'zni belgilab, «Underline» qiling yoki __so'z__ deb yozing (com__pu__ter)",
            "• test javoblari bir qatorda: A) go B) went C) gone",
            "",
            "Jadval — har qatori alohida qatorda:",
            "| № | Yo'l, m | Vaqt, s |",
            "| 1 | 0,2 | 1/2 |",
            "Kataklarni birlashtirish: << — chapdagisi bilan, ^^ — tepadagisi bilan.",
            "",
            "Chizmalar — alohida qatorda, kvadrat qavsda:",
            "• [grafik y=x^2 y=x+2 x=-3..3 soha=-1..2] • [grafik nuqtalar (0,0) (1,1) (2,4) o'qlar=t,S]",
            "• [vektor a=(3;1) b=(1;2) yig'indi] • [koordinata A(1;1) B(5;1) C(2;4) ABC] • [fazo A(2;3;4)]",
            "• [o'q (-2;5] x>7] • [o'q -2 (3) + - +] • [birlik aylana 60] • [to'plam A∩B]",
            "• [uchburchak ABC AB=3 BC=5 AC=4] • [uchburchak ABC A=50 C=60 h=h]",
            "• [kvadrat a=5] • [to'rtburchak a=8 b=5] • [romb a=5 d=1] • [trapetsiya h=4]",
            "• [aylana O r=5] • [burchak ABC B=40] • [kesma AB AB=7] • [ko'pburchak n=6]",
            "• [nur AB] • [parallel a b c burchak=60] • [perpendikulyar a b]",
            "• [kub a=5] • [parallelepiped a=7 b=2 c=4] • [piramida h=6] • [konus r=3 h=5]",
            "• [silindr r=3 h=8] • [shar r=4]",
            "Fizika chizmalari:",
            "• [kuchlar N mg F Fishq] • [qiya tekislik 30 N mg Fishq] • [blok m1 m2 T mg]",
            "• [mayatnik l 30 T mg] • [prujina k m F] • [richag F1 F2 l1 l2] • [otish 45 v0 H L] • [aylanma v a R]",
            "• [zanjir ε,r R1 (R2 | R3) A K] — | parallel, yonma-yon — ketma-ket",
            "• [zaryadlar +Q1 -Q2 r=1,5 m F] • [maydon +Q -Q] • [magnit]",
            "• [linza F=2 d=3] • [ko'zgu 30] • [sinish 45 n=1,5]",
            "• [grafik S=2t^2 t=0..3 o'qlar=t,s;S,m] • [jarayon 1(1;4) 2(3;4) 3(3;1) 1-2-3-1]",
            "Qalamda yozish: \\qalam{matn}. Shakl va jadval ham qalamda (sozlamada o'zgaradi).",
            "",
            "Katak daftarda raqamlar kataklarga, kasr chizig'i katak chizig'iga tushadi.",
        ]
    )


def help_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📐 Yozish namunalari (rasmda)", callback_data=Guide(topic="math"))
    return kb.as_markup()


def settings_text(prefs: Prefs) -> str:
    font = LIBRARY.get(prefs.font)
    category = CATEGORIES.get(font.category, ("", ""))[0] if font else ""
    return "\n".join(
        [
            "⚙️ Sozlamalar (yangi yozuvlar shu bilan yoziladi)",
            "",
            f"• Siyoh: {INKS[prefs.ink].label}",
            f"• Shrift: {font.family if font else prefs.font} — {category}",
            f"• Ingliz tili daftarida: {LIBRARY[prefs.english_font].family} — harflar ulanmaydi",
            f"• O'lcham: {prefs.font_size:g}px",
            f"• Qator oralig'i (katak va toza varaqda): {prefs.line_gap:g}px",
            f"• Qo'l tebranishi: {nearest(WOBBLES, prefs.wobble)}",
            f"• Matematika: {'yoniq' if prefs.math else 'o`chiq'} • Yuborish: "
            + ("fayl" if prefs.send_as == "file" else "rasm"),
            f"• Ko'rinish: {VIEWS[prefs.view]} • Yorug'lik: {LIGHTS[prefs.light]}",
            f"• Shakl va jadval: {DRAWINGS[prefs.drawing]}",
        ]
    ).replace("`", "'")


def book_line(notebook: Notebook, active: bool) -> str:
    return f"{'✅ ' if active else '📖 '}{notebook.title} • {notebook.used}/{notebook.capacity}"


def card_text(notebook: Notebook, active: bool) -> str:
    return "\n".join(
        [
            f"📓 {notebook.title}{' (faol)' if active else ''}",
            "",
            f"• {notebook.sheets} varaq, {PAPER_LONG[notebook.paper]}",
            f"• Yozilgan: {notebook.used} bet / {notebook.capacity}",
        ]
    )


def position_text(notebook: Notebook, state: dict) -> str:
    position = state.get("position") or {}
    if position.get("new_side"):
        where = "yangi (bo'sh) betdan"
    elif position.get("skip"):
        where = f"oxirgi yozuvdan {position['skip']} qator tashlab"
    else:
        where = "oxirgi yozuvning tagidan"
    page = f"{max(notebook.used, 1)}-bet" if notebook.used else "1-bet"
    return "\n".join(
        [
            f"✍️ «{notebook.title}» — {page}, {notebook.used}/{notebook.capacity} bet band.",
            f"Keyingi yozuv: {where}.",
            "",
            "Matnni yuboring.",
        ]
    )


# ---------------------------------------------------------------------------- tugmalar


def books_keyboard(notebooks: list[Notebook], active_id: str | None) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for notebook in notebooks:
        kb.button(
            text=book_line(notebook, notebook.id == active_id),
            callback_data=Book(action="open", id=notebook.id),
        )
    kb.button(text=L.new_book, callback_data=NewBook())
    kb.adjust(1)
    return kb.as_markup()


def card_keyboard(notebook: Notebook, course: bool = False) -> InlineKeyboardMarkup:
    """`course` — Moodle fanining daftari: orqaga tugmasi daftarlarga emas, fanlarga qaytaradi."""
    kb = InlineKeyboardBuilder()
    kb.button(text="✍️ Shu daftarga yozish", callback_data=Book(action="write", id=notebook.id))
    kb.button(text="👁 Oxirgi bet", callback_data=Book(action="last", id=notebook.id))
    kb.button(text="⬇️ PDF", callback_data=Book(action="pdf", id=notebook.id))
    kb.button(text="↩️ Qaytarish", callback_data=Book(action="undo", id=notebook.id))
    kb.button(text="✏️ Nomini o'zgartirish", callback_data=Book(action="rename", id=notebook.id))
    kb.button(text="🗑 O'chirish", callback_data=Book(action="delete", id=notebook.id))
    kb.button(
        text="⬅️ Fanlar" if course else "⬅️ Daftarlar",
        callback_data=Book(action="list", id=notebook.id if course else ""),
    )
    kb.adjust(2, 2, 2, 1)
    return kb.as_markup()


def delete_keyboard(notebook: Notebook) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Ha, o'chirish", callback_data=Book(action="delete_yes", id=notebook.id))
    kb.button(text="❌ Bekor qilish", callback_data=Book(action="open", id=notebook.id))
    kb.adjust(2)
    return kb.as_markup()


def after_write_keyboard(notebook: Notebook) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="↩️ Qaytarish", callback_data=Book(action="undo", id=notebook.id))
    kb.button(text="⬇️ PDF", callback_data=Book(action="pdf", id=notebook.id))
    kb.button(text="📍 Yozish joyi", callback_data=Book(action="write", id=notebook.id))
    kb.adjust(3)
    return kb.as_markup()


def position_keyboard(state: dict) -> InlineKeyboardMarkup:
    position = state.get("position") or {}
    kb = InlineKeyboardBuilder()
    kb.button(text=mark("⬇️ Tagidan", not position), callback_data=Pos(reset=True))
    for n in (1, 2, 3):
        kb.button(text=mark(f"⏭ {n} qator", position.get("skip") == n), callback_data=Pos(skip=n))
    kb.button(text=mark("➕ Yangi betdan", bool(position.get("new_side"))), callback_data=Pos(new_side=True))
    kb.button(text="📚 Boshqa daftar", callback_data=Book(action="list"))
    kb.adjust(4, 2)
    return kb.as_markup()


NEW_BOOK_TEXT = "➕ Yangi daftar — qaysi fandan?"


def subjects_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for subject in SUBJECTS.values():
        kb.button(text=f"{subject.icon} {subject.title}", callback_data=NewBook(subject=subject.id))
    kb.adjust(2, 2, 1)
    return kb.as_markup()


def sheets_keyboard(subject: Subject) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for sheets in SHEET_CHOICES:
        kb.button(text=f"{sheets} varaq", callback_data=NewBook(subject=subject.id, sheets=sheets))
    kb.button(text="⬅️ Fanlar", callback_data=NewBook())
    kb.adjust(len(SHEET_CHOICES), 1)
    return kb.as_markup()


def settings_keyboard(prefs: Prefs) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🖋 Siyoh rangi", callback_data=Set(key="menu", value="ink"))
    kb.button(text="✍️ Shrift", callback_data=Set(key="font_page", value="0"))
    kb.button(text="🇬🇧 Ingliz tili shrifti", callback_data=Set(key="english_page"))
    kb.button(text="🔠 O'lcham", callback_data=Set(key="menu", value="size"))
    kb.button(text="📏 Qator oralig'i", callback_data=Set(key="menu", value="gap"))
    kb.button(text="〰️ Qo'l tebranishi", callback_data=Set(key="menu", value="wobble"))
    kb.button(
        text=f"🔢 Matematika: {'yoniq' if prefs.math else 'o`chiq'}".replace("`", "'"),
        callback_data=Set(key="math", value="off" if prefs.math else "on"),
    )
    kb.button(
        text=f"🖼 Yuborish: {'fayl' if prefs.send_as == 'file' else 'rasm'}",
        callback_data=Set(key="send", value="photo" if prefs.send_as == "file" else "file"),
    )
    kb.button(
        text=f"📷 Ko'rinish: {VIEWS[prefs.view]}",
        callback_data=Set(key="view", value="scan" if prefs.view == "photo" else "photo"),
    )
    kb.button(
        text=f"✏️ Shakllar: {DRAWINGS[prefs.drawing]}",
        callback_data=Set(key="drawing", value="pen" if prefs.drawing == "pencil" else "pencil"),
    )
    kb.button(text="💡 Yorug'lik", callback_data=Set(key="menu", value="light"))
    kb.button(text="🎲 Boshqacha yozsin", callback_data=Set(key="shuffle"))
    kb.button(text="🆔 Chat ID", callback_data=Set(key="chat_id"))
    kb.adjust(2)
    return kb.as_markup()


def _back(kb: InlineKeyboardBuilder) -> None:
    kb.button(text="⬅️ Sozlamalar", callback_data=Set(key="menu", value="main"))


def ink_keyboard(prefs: Prefs) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for ink in INKS.values():
        kb.button(text=mark(ink.label, ink.id == prefs.ink), callback_data=Set(key="ink", value=ink.id))
    _back(kb)
    kb.adjust(2)
    return kb.as_markup()


def size_keyboard(prefs: Prefs) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for size in SIZES:
        kb.button(
            text=mark(str(size), size == prefs.font_size), callback_data=Set(key="size", value=str(size))
        )
    _back(kb)
    kb.adjust(4, 3, 1)
    return kb.as_markup()


def gap_keyboard(prefs: Prefs) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    current = nearest(GAPS, prefs.line_gap / prefs.font_size)
    for name, ratio in GAPS:
        kb.button(
            text=mark(f"{name} ({gap_for(prefs, ratio)}px)", name == current),
            callback_data=Set(key="gap", value=name),
        )
    _back(kb)
    kb.adjust(3, 1)
    return kb.as_markup()


def wobble_keyboard(prefs: Prefs) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    current = nearest(WOBBLES, prefs.wobble)
    for name, _ in WOBBLES:
        kb.button(text=mark(name, name == current), callback_data=Set(key="wobble", value=name))
    _back(kb)
    kb.adjust(3, 1)
    return kb.as_markup()


def _choice_keyboard(key: str, options: dict[str, str], current: str, columns: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for value, name in options.items():
        kb.button(text=mark(name, value == current), callback_data=Set(key=key, value=value))
    _back(kb)
    full, rest = divmod(len(options), columns)
    kb.adjust(*[columns] * full, *([rest] if rest else []), 1)
    return kb.as_markup()


def light_keyboard(prefs: Prefs) -> InlineKeyboardMarkup:
    return _choice_keyboard("light", LIGHTS, prefs.light, 3)


def english_font_keyboard(prefs: Prefs) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for i, font_id in enumerate(ENGLISH_FONTS):
        name = f"{i + 1}. {LIBRARY[font_id].family}"
        kb.button(
            text=mark(name, font_id == prefs.english_font), callback_data=Set(key="english", value=font_id)
        )
    _back(kb)
    kb.adjust(2)
    return kb.as_markup()


def font_keyboard(prefs: Prefs, page: int) -> InlineKeyboardMarkup:
    pages = font_pages()
    kb = InlineKeyboardBuilder()
    first = page * PAGE_SIZE
    for i, font_id in enumerate(pages[page]):
        name = f"{first + i + 1}. {LIBRARY[font_id].family}"
        kb.button(text=mark(name, font_id == prefs.font), callback_data=Set(key="font", value=font_id))
    nav = 0
    if page > 0:
        kb.button(text="⬅️ Oldingi", callback_data=Set(key="font_page", value=str(page - 1)))
        nav += 1
    if page + 1 < len(pages):
        kb.button(text="Keyingi ➡️", callback_data=Set(key="font_page", value=str(page + 1)))
        nav += 1
    _back(kb)
    kb.adjust(*([2] * ((len(pages[page]) + 1) // 2)), *([nav] if nav else []), 1)
    return kb.as_markup()


SUBMENU_TEXT = {
    "ink": "🖋 Siyoh rangini tanlang:",
    "size": "🔠 Harf o'lchamini tanlang (px):",
    "gap": "📏 Katak daftar va toza varaq uchun qatorlar oralig'ini tanlang.\n"
    "Yo'l-yo'l daftarda chiziqlar tayyor: betda 23 ta, orasi 8 mm.",
    "wobble": "〰️ Qo'l tebranishi — yozuv qanchalik «jonli» bo'lsin:",
    "light": "💡 Surat qachon olingandek bo'lsin? Avto — daftar va kunga qarab o'zi tanlaydi:",
}
SUBMENU_KEYBOARD = {
    "ink": ink_keyboard,
    "size": size_keyboard,
    "gap": gap_keyboard,
    "wobble": wobble_keyboard,
    "light": light_keyboard,
}
