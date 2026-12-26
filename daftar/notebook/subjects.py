"""Fanlar: har fanning daftari qanday qog'ozda bo'lishi oldindan belgilangan."""

from __future__ import annotations

import re
from dataclasses import dataclass

from daftar.engine.style import Paper


@dataclass(frozen=True)
class Subject:
    id: str
    title: str
    icon: str
    paper: Paper


SUBJECTS: dict[str, Subject] = {
    subject.id: subject
    for subject in (
        Subject("matematika", "Matematika", "📐", Paper.GRID),
        Subject("fizika", "Fizika", "🧲", Paper.GRID),
        Subject("dinshunoslik", "Dinshunoslik", "📜", Paper.LINED),
        Subject("ingliz", "Ingliz tili", "🇬🇧", Paper.GRID),
        Subject("grafika", "Kompyuter grafikasi", "🖥", Paper.PLAIN),
    )
}
"""«Yangi daftar» tugmasida chiqadigan fanlar (shu tartibda)."""

_EXACT = re.compile(
    r"\b(?:mat[ei]m|algebr|geometr|fizik|kimyo|ximiya|arifmet|trigonometr|stereometr|planimetr|informat|"
    r"astronom|statistik|chizmachilik|"
    r"матем|алгебр|геометр|физик|кимё|хими|арифмет|тригонометр|стереометр|планиметр|информат|"
    r"астроном|статистик|чизмачилик|черчени)",
    re.IGNORECASE,
)
_ENGLISH = re.compile(
    r"\b(?:ingliz|english|инглиз|англий|(?:xorijiy|chet)\s+til|foreign\s+lang|(?:хорижий|чет)\s+тил|иностран\w+\s+язык)",
    re.IGNORECASE,
)
"""Universitetda ingliz tili fani «Xorijiy til» deb ham ataladi."""


def is_exact_science(title: str | None) -> bool:
    """Matematika, algebra, geometriya, fizika, kimyo va shu kabi fan daftarimi."""
    return bool(title) and bool(_EXACT.search(title))


def is_english(title: str | None) -> bool:
    return bool(title) and bool(_ENGLISH.search(title))


def writes_math(title: str | None) -> bool:
    """`1/2`, `x1`, `a^2` kabi yozuvlar shu daftarda formula bo'ladimi (til va ijtimoiy fanlarda — yo'q)."""
    name = (title or "").strip().casefold()
    if name.startswith(SUBJECTS["grafika"].title.casefold()) or is_exact_science(title):
        return True
    return (
        re.fullmatch(r"(?:\d+\s*-?\s*)?daftar(?:im)?(?:\s*\d+)?|", name) is not None
    )  # fani aytilmagan daftar


def paper_for(title: str | None, chosen: Paper) -> Paper:
    """Shu nomdagi daftarning qog'ozi: ro'yxatdagi fanlarniki aniq, boshqa aniq fanlar esa — katak."""
    name = (title or "").strip().casefold()
    for subject in SUBJECTS.values():
        if name.startswith(subject.title.casefold()):
            return subject.paper
    if is_english(title):
        return SUBJECTS["ingliz"].paper
    return Paper.GRID if chosen == Paper.LINED and is_exact_science(title) else chosen
