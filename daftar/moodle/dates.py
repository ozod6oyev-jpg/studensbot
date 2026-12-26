"""Moodle sanalari: «Sunday, 27 December 2026, 11:59 PM», «27 декабря 2026, 23:59», «27 Dekabr 2026, 23:59»."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

TASHKENT = timezone(timedelta(hours=5))
DATE_PATTERN = (
    r"(?:\d{1,2}\s+[^\W\d]{3,}\.?\s+\d{4}|\d{4}-\d{2}-\d{2})(?:,?\s+\d{1,2}:\d{2}(?:\s*[AP]M)?)?"
)
_DATE = re.compile(
    r"(?:(?P<d>\d{1,2})\s+(?P<mon>[^\W\d]{3,})\.?\s+(?P<y>\d{4})|(?P<iso>\d{4}-\d{2}-\d{2}))"
    r"(?:,?\s+(?P<h>\d{1,2}):(?P<min>\d{2})(?:\s*(?P<half>[AP])M)?)?",
    re.IGNORECASE,
)
_MONTHS = (
    ("jan", "yan", "янв"), ("feb", "fev", "фев"), ("mar", "мар"), ("apr", "апр"), ("may", "май", "мая"),
    ("jun", "iyun", "июн"), ("jul", "iyul", "июл"), ("aug", "avg", "авг"), ("sep", "sen", "сен"),
    ("oct", "okt", "окт"), ("nov", "noy", "ноя"), ("dec", "dek", "дек"),
)  # fmt: skip
_SHORT = ("yan", "fev", "mar", "apr", "may", "iyn", "iyl", "avg", "sen", "okt", "noy", "dek")


def parse_moodle_date(text: str | None) -> datetime | None:
    """Matndagi birinchi sana (Toshkent vaqti); tanib bo'lmasa — `None`. Soat yo'q bo'lsa — kun oxiri."""
    m = _DATE.search(text or "")
    if not m:
        return None
    hour, minute = (int(m["h"]), int(m["min"])) if m["h"] else (23, 59)
    if m["half"]:
        hour = hour % 12 + (12 if m["half"].upper() == "P" else 0)
    try:
        if m["iso"]:
            day = datetime.strptime(m["iso"], "%Y-%m-%d")
        else:
            name = m["mon"].casefold()
            month = next((i for i, names in enumerate(_MONTHS, start=1) if name.startswith(names)), None)
            if month is None:
                return None
            day = datetime(int(m["y"]), month, int(m["d"]))
        return day.replace(hour=hour, minute=minute, tzinfo=TASHKENT)
    except ValueError:
        return None


def short_date(moment: datetime) -> str:
    return f"{moment.day}-{_SHORT[moment.month - 1]} {moment:%H:%M}"
