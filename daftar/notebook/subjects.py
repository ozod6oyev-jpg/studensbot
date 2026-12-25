"""Daftar nomidan fanni bilish: aniq fanlar doim katak daftarga yoziladi."""

from __future__ import annotations

import re

from daftar.engine.style import Paper

_EXACT = re.compile(
    r"\b(?:mat[ei]m|algebr|geometr|fizik|kimyo|ximiya|arifmet|trigonometr|stereometr|planimetr|informat|"
    r"astronom|statistik|chizmachilik|"
    r"матем|алгебр|геометр|физик|кимё|хими|арифмет|тригонометр|стереометр|планиметр|информат|"
    r"астроном|статистик|чизмачилик|черчени)",
    re.IGNORECASE,
)


def is_exact_science(title: str | None) -> bool:
    """Matematika, algebra, geometriya, fizika, kimyo va shu kabi fan daftarimi."""
    return bool(title) and bool(_EXACT.search(title))


def paper_for(title: str | None, chosen: Paper) -> Paper:
    """Aniq fan daftari — katak. Toza A4 daftar emas, varaq: u ataylab tanlansa, o'zgarmaydi."""
    return Paper.GRID if chosen == Paper.LINED and is_exact_science(title) else chosen
