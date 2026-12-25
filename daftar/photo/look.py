"""Unikallik: har daftarning o'z qog'ozi va muqovasi, har suratning o'z burchagi va yorug'ligi.

Hammasi daftar identifikatoridan hisoblanadi: bir daftar doim bir xil ko'rinadi,
ikki daftar esa bir-biriga o'xshamaydi. Bazada hech narsa saqlanmaydi.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, replace

from daftar.engine.style import PaperTones

RGB = tuple[int, int, int]

LIGHTS = {"auto": "Avto", "day": "Kunduzi", "evening": "Kechqurun"}

COVERS: tuple[RGB, ...] = (
    (122, 78, 140), (45, 84, 140), (38, 110, 88), (168, 52, 58), (54, 58, 70),
    (200, 120, 40), (70, 140, 160), (150, 70, 100), (96, 120, 60), (28, 46, 86),
)  # fmt: skip

SURFACES = ("silliq", "tolali", "donador", "qayta ishlangan", "to'lqinsimon")
TABLES = ("sarg'ish stol", "och yog'och", "yong'oq yog'och", "mato", "oq stol", "kulrang stol")


def seed_of(*parts: object) -> int:
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:8], "big")


@dataclass(frozen=True)
class BookLook:
    """Daftarning o'zgarmas ko'rinishi."""

    seed: int
    tones: PaperTones
    surface: str
    """Qog'oz sirti turi (SURFACES)."""
    grain: float
    """Sirt notekisligi kuchi (0–1)."""
    cover: RGB
    board: RGB
    """Muqovaning ichki tomoni."""
    curl: float
    """Betlarning buklama yonidagi ko'tarilishi (varaq pikseli)."""
    dip: float
    """Buklama betlardan qancha chuqurda (varaq pikseli)."""
    curl_at: float
    """Eng baland joy buklamadan qancha uzoqda (bet kengligi ulushi)."""
    wear: float
    """Daftar qanchalik ishlatilgan (1 — o'rtacha): betlar to'lqini va burchaklar qayrilishi."""
    thinness: float
    """Qog'oz yupqaligi: orqa betdagi yozuv shunchalik bilinadi."""
    fan: float
    """Varaqlar qatlamining chetdan yoyilishi."""


@dataclass(frozen=True)
class Shot:
    """Bitta surat: kamera, yorug'lik, stol."""

    seed: int
    light: str
    """day | evening"""
    table: str
    table_seed: int
    table_angle: float
    """Stol naqshi daftarga nisbatan qanday burilgan, gradus."""
    tilt: float
    """Kameraning qiyaligi, gradus."""
    yaw: float
    roll: float
    distance: float
    neighbour: float
    """Qo'shni betning ko'rinadigan qismi (ulush)."""
    lamp: tuple[float, float]
    """Yorug'lik manbai tomoni (kadr ulushida)."""
    exposure: float
    warmth: float
    noise: float
    hand_shadow: bool
    """Suratga olayotgan odamning yumshoq soyasi tushganmi."""
    white_sheet: bool = False
    """Kadrda oq A4 varaq: telefon oq balansini va yorug'likni shu varaqqa moslaydi."""


def book_look(book_id: str) -> BookLook:
    rng = random.Random(seed_of("daftar", book_id))
    warm = rng.uniform(0.15, 1.0)
    level = rng.uniform(243, 252)
    paper = (round(level), round(level - 2 - 5 * warm), round(level - 6 - 16 * warm))
    grid = rng.choice(((146, 172, 176), (150, 174, 206), (164, 168, 200), (158, 178, 160), (170, 170, 176)))
    rule = rng.choice(((138, 160, 190), (146, 158, 200), (140, 172, 176), (160, 160, 172)))
    margin = rng.choice(((214, 85, 106), (222, 104, 96), (204, 74, 110), (210, 96, 140)))
    shade = rng.randint(-8, 6)
    return BookLook(
        seed=rng.getrandbits(32),
        tones=PaperTones(paper, rule, grid, margin, rng.uniform(0.95, 1.5)),
        surface=rng.choice(SURFACES),
        grain=rng.uniform(0.45, 1.0),
        cover=rng.choice(COVERS),
        board=(235 + shade, 231 + shade, 225 + shade - round(6 * warm)),
        curl=rng.uniform(20, 44),
        curl_at=rng.uniform(0.17, 0.32),
        wear=rng.uniform(0.55, 1.25),
        thinness=rng.uniform(0.5, 1.2),
        fan=rng.uniform(0.6, 1.4),
        dip=rng.uniform(11, 19),
    )


def sheet_look(look: BookLook) -> BookLook:
    """A4 varaq — oppoq printer qog'ozi (daftar qog'ozi kabi sarg'ish emas)."""
    level = 251 + look.seed % 4
    return replace(look, tones=replace(look.tones, paper=(level, level, level)))


def shot_for(book_id: str, side: int, content: str, day: int, light: str = "auto") -> Shot:
    """Surat sharoiti. Bir kunda yozilgan betlar bir stolda va bir yorug'likda, burchagi esa har xil."""
    sitting = random.Random(seed_of("kun", book_id, day))
    auto_light = sitting.choice(("day", "day", "evening"))
    table = sitting.choice(TABLES)
    lamp_x = sitting.choice((-0.15, 1.15))
    lamp_y = sitting.uniform(-0.3, 0.35)
    warmth, exposure = sitting.uniform(-0.5, 0.5), sitting.uniform(-0.04, 0.04)
    table_seed = sitting.getrandbits(32)
    table_angle = sitting.choice((0, 0, 90)) + sitting.uniform(-8, 8)
    chosen = light if light in ("day", "evening") else auto_light

    rng = random.Random(seed_of("surat", book_id, side, content))
    return Shot(
        seed=rng.getrandbits(32),
        light=chosen,
        table=table,
        table_seed=table_seed,
        table_angle=table_angle + rng.uniform(-2, 2),
        tilt=rng.uniform(8, 20),
        yaw=rng.uniform(-6, 6),
        roll=rng.choice((-1, 1)) * rng.uniform(0.6, 3.6),
        distance=rng.uniform(2.3, 3.3),
        neighbour=rng.uniform(0.16, 0.42),
        lamp=(lamp_x + rng.uniform(-0.08, 0.08), lamp_y + rng.uniform(-0.1, 0.1)),
        exposure=exposure + rng.uniform(-0.03, 0.03),
        warmth=warmth + rng.uniform(-0.12, 0.12),
        noise=rng.uniform(0.7, 1.3),
        hand_shadow=rng.random() < 0.3,
    )
