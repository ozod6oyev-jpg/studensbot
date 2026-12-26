"""Topshiriq va testning saytdagi holati: sahifadan o'qish va o'zbekcha ko'rsatish."""

from __future__ import annotations

import re
from datetime import datetime

from daftar.moodle.dates import TASHKENT, parse_moodle_date, short_date
from daftar.store.models import MoodleItem

DONE = frozenset({"submitted", "graded", "finished"})
_NUMBER = r"(\d+(?:[.,]\d+)?)"
_GRADE = re.compile(rf"{_NUMBER}\s*(?:/|out of|из|dan)\s*{_NUMBER}", re.IGNORECASE)
_IN_PROGRESS = re.compile(r"In progress|Jarayonda|Davom etmoqda|В процессе|Попытка продолжается", re.IGNORECASE)


def _grade_after(page_html: str, marker: str) -> str:
    """`marker` dan keyingi birinchi «8.00/10.00» — boshqa joydagi sonlar (o'tish bali) olinmaydi."""
    m = re.search(marker, page_html, re.IGNORECASE)
    if not m:
        return ""
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page_html[m.end() : m.end() + 3000]))
    grade = _GRADE.search(text)
    return " / ".join(f"{float(n.replace(',', '.')):g}" for n in grade.groups()) if grade else ""


def read_site_status(page_html: str, kind: str) -> tuple[str, str]:
    """(holat, baho). Holat: none | draft | submitted | graded | in_progress | finished; material — bo'sh."""
    if kind == "assign":
        # `submissiongraded` va `submissionstatus...` — Moodle'ning tilga bog'liq bo'lmagan CSS belgilari
        if re.search(r"\bsubmissiongraded\b", page_html):
            return "graded", _grade_after(page_html, r'class="[^"]*\bfeedback(?:table)?\b')
        if "submissionstatussubmitted" in page_html:
            return "submitted", ""
        return ("draft", "") if "submissionstatusdraft" in page_html else ("none", "")
    if kind == "quiz":
        attempts = re.search(r"quizattemptsummary|quizreviewsummary", page_html)
        if attempts and _IN_PROGRESS.search(page_html, attempts.start()):
            return "in_progress", ""
        if attempts or re.search(r"/mod/quiz/review\.php\?[^\"']*attempt=", page_html):
            return "finished", _grade_after(page_html, r'id="feedback"')
        return "none", ""
    return "", ""


def is_done(item: MoodleItem) -> bool:
    return item.site_status in DONE


def status_label(item: MoodleItem, now: datetime | None = None) -> str:
    """Masalan: «✅ baholangan: 85 / 100»; holat hali yuklanmagan yoki material bo'lsa — bo'sh satr."""
    grade = f": {item.site_grade}" if item.site_grade else ""
    if item.site_status == "none":
        opens = parse_moodle_date(item.opens_at)
        if opens is not None and opens > (now or datetime.now(TASHKENT)):
            return f"🔒 {short_date(opens)} da ochiladi"
        return "❌ ishlanmagan" if item.kind == "quiz" else "❌ topshirilmagan"
    return {
        "draft": "✏️ qoralama, hali yuborilmagan",
        "submitted": "✅ topshirilgan, baho kutilmoqda",
        "graded": f"✅ baholangan{grade}",
        "in_progress": "▶️ boshlangan, yakunlanmagan",
        "finished": f"✅ ishlangan{grade}",
    }.get(item.site_status, "")
