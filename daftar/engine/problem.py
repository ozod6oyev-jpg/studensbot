"""Masala yozuvi: `Berilgan: ... Topish kerak: ... Yechish: ...` — daftardagi ustunlar uchun o'qiladi.

Berilgan:                 Berilgan:  | XBS:       | Yechish:
r = 10 sm = 0,1 m         r = 10 sm  | 0,1 m      | F = ma
m = 2 kg            →     m = 2 kg   |            | F = 2 · 5 = 10 N
Topish kerak: F = ?       ———————————————————————
Yechish:                  F = ?
F = ma
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_GIVEN = re.compile(
    r"^\s*(?P<title>Berilgan(?:lar|i)?|Берилган|Дано)\s*(?::\s*(?P<rest>.*))?$", re.IGNORECASE
)
_FIND = re.compile(
    r"^\s*(?P<title>Topish\s+kerak|Topilsin|Topish|T\s*\.\s*k\.?|T\s*/\s*k\.?|Топиш\s+керак|Найти)"
    r"\s*(?P<mark>:?)\s*(?P<rest>.*)$",
    re.IGNORECASE,
)
_SOLVE = re.compile(
    r"^\s*(?P<title>Yechish|Yechilishi|Yechimi?|Ечиш|Ечилиши|Решение)\s*(?:(?P<mark>:)\s*(?P<rest>.*)|\.?)$",
    re.IGNORECASE,
)
_NEXT = re.compile(
    r"^\s*(?:#\s|\d+\s*[-–.]?\s*(?:masala|misol|savol|mashq)\b|(?:masala|misol)\b)", re.IGNORECASE
)
_ANSWER = re.compile(r"^\s*(?:Javob(?:i|lar|lari)?|Жавоб|Ответ)\s*[:.–-]", re.IGNORECASE)
_LETTER = r"[a-zA-Zа-яА-Я°%Ωμ]"
_CONVERTED = re.compile(
    rf"^(?P<given>[^=]+=\s*[-−]?\d[^=]*{_LETTER}[^=]*?)\s*=\s*(?P<si>[-−]?\d[^=]*{_LETTER}[^=]*)$"
)
_LIST = re.compile(r"\s*;\s*|,\s+")
MAX_GIVEN = 14


@dataclass
class Problem:
    title: str
    given: list[tuple[str, str]]
    """(berilgan kattalik, XBS dagi qiymati yoki bo'sh satr)."""
    find: list[str]
    solve: list[str]
    """«Yechish:» va u bilan bir qatorda yozilgan davomi."""
    count: int
    """Matndagi nechta qatorni egallagan (yechimning keyingi qatorlarisiz)."""
    rows: int = field(init=False)

    def __post_init__(self) -> None:
        self.rows = 1 + len(self.given) + len(self.find)

    @property
    def converted(self) -> bool:
        return any(si for _, si in self.given)


def read_problem(lines: list[str]) -> Problem | None:
    """Qatorlar «Berilgan» bilan boshlanib, «Yechish» ga yetsa — masala; aks holda None (oddiy matn)."""
    first = _GIVEN.match(lines[0])
    if first is None:
        return None
    colon = ":" if ":" in lines[0] else ""
    given = _listed(first["rest"] or "")
    find: list[str] = []
    looking = False
    for i, line in enumerate(lines[1 : MAX_GIVEN + 6], 1):
        solve = _SOLVE.match(line)
        if solve is not None:
            if not given or len(given) > MAX_GIVEN:
                return None
            title = solve["title"] + (solve["mark"] or "")
            rest = [solve["rest"]] if solve["rest"] else []
            return Problem(
                first["title"] + colon, [_converted(row) for row in given], find, [title, *rest], i + 1
            )
        if not line.strip():
            continue
        if _NEXT.match(line) or _GIVEN.match(line) or line.lstrip().startswith(("|", "[")):
            return None
        wanted = _FIND.match(line) if not looking else None
        if wanted is not None:
            looking = True
            find = [wanted["title"] + wanted["mark"], *_listed(wanted["rest"])]
        elif looking:
            find += _listed(line)
        else:
            given += _listed(line)
    return None


def ends_solution(line: str) -> bool:
    """Shu qatordan boshlab yechim ustuni tugaydi: bo'sh qator, sarlavha yoki keyingi masala."""
    return not line.strip() or _NEXT.match(line) is not None or _GIVEN.match(line) is not None


def solution_length(lines: list[str]) -> int:
    """Yechimning uzunligi: «Javob: …» qatori bilan tugaydi (undan oldin bo'sh qator qoldirilgan bo'lsa ham)."""
    for i, line in enumerate(lines):
        if _ANSWER.match(line):
            return i + 1
        if ends_solution(line):
            rest = next((k for k, text in enumerate(lines[i:], i) if text.strip()), i)
            return rest + 1 if rest > i and _ANSWER.match(lines[rest]) else i
    return len(lines)


def _listed(text: str) -> list[str]:
    """`m = 2 kg, v = 5 m/s` — har kattalik o'z qatorida."""
    parts = [part.strip() for part in _LIST.split(text.strip()) if part.strip()]
    if len(parts) > 1 and all(re.search(r"[=?≈]", part) for part in parts):
        return parts
    return [text.strip().rstrip(";")] if text.strip() else []


def _converted(row: str) -> tuple[str, str]:
    match = _CONVERTED.match(row)
    return (match["given"], match["si"].rstrip(" .;")) if match else (row, "")
