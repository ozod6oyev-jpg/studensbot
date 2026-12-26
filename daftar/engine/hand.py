"""Yozuvchining qo'li: shrift o'sha, lekin har kishida va har daftarda ozgina o'zgacha.

Kishining qo'li (qiyalik, harf bo'yi, bosim, har bir harfning shakli) uning identifikatoridan, daftarniki
(boshqa kun, boshqa ruchka — ancha kichik farq) daftarnikidan hisoblanadi. Bazada hech narsa saqlanmaydi:
bir kishining bir daftari doim aynan bir xil yoziladi.

Harflar shakli shrift faylining o'zida o'zgartiriladi (TrueType konturlari biroz egiladi), shuning uchun
o'lchash, ulanishlar va PDF odatdagi shriftdagidek ishlaydi. Ulangan yozuvda harfning chetlari joyida
qoladi — qo'shni harfga ulanishi uzilmaydi.
"""

from __future__ import annotations

import hashlib
import random
import struct
from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise

import numpy as np

from daftar.engine.style import PersonalStyle

BOOK_SHARE = 0.4
"""Daftardan daftarga farq kishidan kishiga farqning shuncha ulushi."""
BEND = 0.022
"""Harf chizig'i eng ko'pi bilan shuncha (em) siljiydi."""
LEAN = 0.09
"""Ayrim harfning o'zicha qiyaligi (tangens)."""


@lru_cache(256)
def hand_for(person: object, book: object) -> PersonalStyle:
    """Shu kishining shu daftardagi yozuvi."""
    own, day = _seed("qo'l", person), _seed("daftar", person, book)
    a, b = random.Random(own), random.Random(day)

    def mixed(spread: float) -> float:
        return a.uniform(-spread, spread) + BOOK_SHARE * b.uniform(-spread, spread)

    return PersonalStyle(
        slant=mixed(4.2),
        stretch=1 + mixed(0.042),
        weight=1 + mixed(0.11),
        drift=max(0.0, 0.35 + mixed(0.35)),
        tint=(round(mixed(7)), round(mixed(8)), round(mixed(12))),
        forms=(own, day),
    )


def _seed(*parts: object) -> int:
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:6], "big")


# ---------------------------------------------------------------------------- shrift konturlari


@dataclass(frozen=True)
class Outlines:
    """Shriftdagi hamma oddiy belgilarning nuqtalari bitta massivda (bir marta o'qiladi)."""

    tables: dict[bytes, bytes]
    order: tuple[bytes, ...]
    upem: int
    glyphs: tuple[bytes, ...]
    """Asl belgilar — bo'sh va tarkibiy belgilar o'zgarishsiz ko'chiriladi."""
    simple: np.ndarray
    """Konturli belgilar raqami."""
    first: np.ndarray
    """Har konturli belgining birinchi nuqtasi (oxirida — nuqtalar soni)."""
    x: np.ndarray
    y: np.ndarray
    flags: np.ndarray
    ends: tuple[bytes, ...]
    """Kontur chegaralari (fayldagi ko'rinishida)."""
    advance: np.ndarray
    bearing: np.ndarray


def read_outlines(data: bytes) -> Outlines | None:
    """TrueType fayl konturlari; boshqa turdagi shriftda (CFF) — None."""
    count = struct.unpack_from(">H", data, 4)[0]
    tables: dict[bytes, bytes] = {}
    for i in range(count):
        tag, _, offset, length = struct.unpack_from(">4sIII", data, 12 + 16 * i)
        tables[tag] = data[offset : offset + length]
    if b"glyf" not in tables or b"loca" not in tables:
        return None
    number = struct.unpack_from(">H", tables[b"maxp"], 4)[0]
    long = struct.unpack_from(">h", tables[b"head"], 50)[0]
    loca = np.frombuffer(tables[b"loca"], ">u4" if long else ">u2", number + 1).astype(int) * (
        1 if long else 2
    )
    glyf = tables[b"glyf"]
    glyphs = tuple(glyf[a:b] for a, b in pairwise(loca.tolist()))
    simple, first, xs, ys, flags, ends = [], [0], [], [], [], []
    for gid, glyph in enumerate(glyphs):
        if len(glyph) < 12 or struct.unpack_from(">h", glyph)[0] <= 0:
            continue
        end, flag, x, y = _points(glyph)
        simple.append(gid)
        first.append(first[-1] + len(flag))
        ends.append(end)
        flags.append(flag)
        xs.append(x)
        ys.append(y)
    if not simple:
        return None
    metrics = struct.unpack_from(">H", tables[b"hhea"], 34)[0]
    pairs = np.frombuffer(tables[b"hmtx"], ">i2", metrics * 2).reshape(-1, 2)
    rest = np.frombuffer(tables[b"hmtx"], ">i2", number - metrics, metrics * 4)
    return Outlines(
        tables=tables,
        order=tuple(tables),
        upem=struct.unpack_from(">H", tables[b"head"], 18)[0],
        glyphs=glyphs,
        simple=np.array(simple),
        first=np.array(first),
        x=np.concatenate(xs).astype(float),
        y=np.concatenate(ys).astype(float),
        flags=np.concatenate(flags),
        ends=tuple(ends),
        advance=np.concatenate([pairs[:, 0].astype(np.uint16), np.full(len(rest), pairs[-1, 0], np.uint16)]),
        bearing=np.concatenate([pairs[:, 1], rest]).astype(int),
    )


def _points(glyph: bytes) -> tuple[bytes, np.ndarray, np.ndarray, np.ndarray]:
    contours = struct.unpack_from(">h", glyph)[0]
    ends = glyph[10 : 10 + 2 * contours]
    count = struct.unpack(">H", ends[-2:])[0] + 1
    at = 10 + 2 * contours
    at += 2 + struct.unpack_from(">H", glyph, at)[0]
    flags = bytearray()
    while len(flags) < count:
        flag = glyph[at]
        at += 1
        flags.append(flag)
        if flag & 8:
            flags += bytes([flag]) * glyph[at]
            at += 1
    axes = []
    for short, same in ((2, 16), (4, 32)):
        value, values = 0, []
        for flag in flags:
            if flag & short:
                value += glyph[at] if flag & same else -glyph[at]
                at += 1
            elif not flag & same:
                value += struct.unpack_from(">h", glyph, at)[0]
                at += 2
            values.append(value)
        axes.append(np.array(values))
    return ends, np.frombuffer(bytes(flags), np.uint8) & 1, axes[0], axes[1]


def reshaped(
    source: Outlines, hand: PersonalStyle, letters: frozenset[int], x_height: float, nib: float
) -> bytes:
    """Shu qo'lda yozilgan shrift fayli.

    `letters` — shakli o'zgaradigan belgilar (harf va raqamlar), `nib` — shriftdagi shtrix qalinligi (em).
    """
    x, y = source.x / source.upem, source.y / source.upem
    sizes = np.diff(source.first)
    owner = np.repeat(np.arange(len(sizes)), sizes)
    width = np.maximum(source.advance[source.simple] / source.upem, 0.12)
    moving = np.array([gid in letters for gid in source.simple.tolist()], float)
    # Harfning ikki chetida (qo'shni harfga ulanadigan joyda) siljish nolga tushadi.
    along = np.clip(x / width[owner], 0, 1)
    window = np.sin(np.pi * along) ** 2 * moving[owner]
    rise = np.ones(3)
    dx, dy = np.zeros_like(x), np.zeros_like(y)
    for seed, share in zip(hand.forms or (), (1.0, BOOK_SHARE), strict=True):
        rng = random.Random(seed)
        rise += share * np.array(
            [rng.uniform(-0.09, 0.09), rng.uniform(-0.13, 0.13), rng.uniform(-0.16, 0.16)]
        )
        # Tasodifiy sonlar har belgiga o'z tartib raqami bo'yicha: bitta harf hamma joyda bir xil chiqadi.
        table = np.array([rng.random() for _ in range(8 * len(source.glyphs))]).reshape(-1, 8)[source.simple]
        lean, tall, bend_x, bend_y = ((2 * table[:, i] - 1)[owner] * share for i in range(4))
        phase_x, phase_y = (2 * np.pi * table[:, i][owner] for i in (4, 5))
        pace_x, pace_y = ((0.7 + 0.6 * table[:, i])[owner] for i in (6, 7))
        dx += LEAN * lean * (y - x_height / 2) + BEND * bend_x * np.sin(
            2 * np.pi * pace_x * y / 0.7 + phase_x
        )
        dy += 0.05 * tall * y + BEND * bend_y * np.sin(2 * np.pi * pace_y * along + phase_y)
    # Kichik harf bo'yi, baland harflarning uchi va pastga tushadigan ilmoqlar — hamma harfda birdek.
    body, tops, tails = rise
    soft = 0.03
    above = soft * np.logaddexp(0, (y - x_height) / soft)
    below = soft * np.logaddexp(0, -y / soft)
    y = y * body + (tops - body) * above - (tails - body) * below
    x, y = x + window * dx, y + window * dy
    out_x, out_y = _outward(source, x, y)
    heft = (hand.weight - 1) * nib / 2
    x, y = x + out_x * heft, y + out_y * heft
    return _written(source, np.rint(x * source.upem).astype(int), np.rint(y * source.upem).astype(int))


def _outward(source: Outlines, x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Har nuqtada shtrixdan tashqariga qaragan birlik vektor — qalam qalinligi shu tomonga o'zgaradi."""
    last = np.concatenate(
        [np.frombuffer(e, ">u2") + a for e, a in zip(source.ends, source.first, strict=False)]
    )
    head = np.concatenate([[0], last[:-1] + 1])
    before, after = np.arange(len(x)) - 1, np.arange(len(x)) + 1
    before[head], after[last] = last, head
    tx, ty = x[after] - x[before], y[after] - y[before]
    length = np.hypot(tx, ty) + 1e-9
    # Bo'yaladigan tomon konturlarning umumiy yo'nalishidan bilinadi (TrueType'da odatda soat mili bo'yicha).
    side = 1.0 if (x * y[after] - x[after] * y).sum() < 0 else -1.0
    return -ty / length * side, tx / length * side


def _written(source: Outlines, x: np.ndarray, y: np.ndarray) -> bytes:
    glyphs, bearing = list(source.glyphs), source.bearing.copy()
    starts = source.first[:-1]
    left, right = np.minimum.reduceat(x, starts), np.maximum.reduceat(x, starts)
    low, high = np.minimum.reduceat(y, starts), np.maximum.reduceat(y, starts)
    bearing[source.simple] += left - np.minimum.reduceat(source.x, starts).astype(int)
    step_x, step_y = np.diff(x, prepend=0), np.diff(y, prepend=0)
    step_x[starts], step_y[starts] = x[starts], y[starts]
    raw_x, raw_y = step_x.astype(">i2").tobytes(), step_y.astype(">i2").tobytes()
    flags = source.flags.tobytes()
    for i, gid in enumerate(source.simple.tolist()):
        a, b = int(source.first[i]), int(source.first[i + 1])
        ends = source.ends[i]
        glyph = b"".join(
            (
                struct.pack(">5h", len(ends) // 2, left[i], low[i], right[i], high[i]),
                ends,
                b"\0\0",
                flags[a:b],
                raw_x[2 * a : 2 * b],
                raw_y[2 * a : 2 * b],
            )
        )
        glyphs[gid] = glyph + b"\0" * (-len(glyph) % 4)
    tables = dict(source.tables)
    tables[b"glyf"] = b"".join(glyphs)
    tables[b"loca"] = np.cumsum([0, *map(len, glyphs)]).astype(">u4").tobytes()
    head = bytearray(tables[b"head"])
    struct.pack_into(">h", head, 50, 1)
    tables[b"head"] = bytes(head)
    metrics = struct.unpack_from(">H", tables[b"hhea"], 34)[0]
    pairs = np.stack([source.advance[:metrics].astype(np.int16), bearing[:metrics]], axis=1)
    tables[b"hmtx"] = pairs.astype(">i2").tobytes() + bearing[metrics:].astype(">i2").tobytes()
    return _packed({tag: tables[tag] for tag in source.order})


def _packed(tables: dict[bytes, bytes]) -> bytes:
    count = len(tables)
    power = 1 << (count.bit_length() - 1)
    header = struct.pack(
        ">IHHHH", 0x00010000, count, power * 16, power.bit_length() - 1, (count - power) * 16
    )
    records, body, offset = [], [], 12 + 16 * count
    for tag, table in tables.items():
        padded = table + b"\0" * (-len(table) % 4)
        total = int(np.frombuffer(padded, ">u4").sum(dtype=np.uint64)) & 0xFFFFFFFF
        records.append(struct.pack(">4sIII", tag, total, offset, len(table)))
        body.append(padded)
        offset += len(padded)
    return header + b"".join(records) + b"".join(body)
