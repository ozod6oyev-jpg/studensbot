"""Sirtlar: qog'oz donadorligi va stol (hammasi hisoblab chiziladi, rasm fayllari yo'q)."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import skia

SMOOTH = skia.SamplingOptions(skia.CubicResampler.Mitchell())


def to_image(array: np.ndarray) -> skia.Image:
    """(H, W, 3) float 0–255 → rasm."""
    height, width = array.shape[:2]
    rgba = np.empty((height, width, 4), np.uint8)
    rgba[:, :, :3] = np.clip(array + 0.5, 0, 255)
    rgba[:, :, 3] = 255
    return skia.Image.fromarray(rgba, colorType=skia.ColorType.kRGBA_8888_ColorType)


def to_array(image: skia.Image) -> np.ndarray:
    return image.toarray(colorType=skia.ColorType.kRGBA_8888_ColorType)[:, :, :3].astype(np.float32)


def to_gray(image: skia.Image) -> np.ndarray:
    """Kulrang rasm → (H, W) float 0–255."""
    return image.toarray(colorType=skia.ColorType.kRGBA_8888_ColorType)[:, :, 0].astype(np.float32)


def noise(rng: np.random.Generator, width: int, height: int, cell_x: float, cell_y: float) -> np.ndarray:
    """Silliq shovqin (−1…1 atrofida): `cell` — dog'larning o'rtacha o'lchami (px)."""
    small_w, small_h = max(3, round(width / cell_x) + 2), max(3, round(height / cell_y) + 2)
    seed = rng.normal(128, 42, (small_h, small_w, 1)).repeat(3, axis=2)
    surface = skia.Surface(width, height)
    surface.getCanvas().drawImageRect(to_image(seed), skia.Rect.MakeWH(width, height), SMOOTH)
    return (to_gray(surface.makeImageSnapshot()) - 128) / 84


_SPARE = 192
"""Tayyor shovqin maydonining zaxirasi (px): har surat uning boshqa joyini oladi."""


@lru_cache(maxsize=6)
def _field(kind: str, width: int, height: int) -> np.ndarray:
    rng = np.random.default_rng(seed=len(kind))
    if kind == "bosim":  # ruchka bosimi: harfdan harfga va chiziq ichida
        return 0.87 + 0.11 * noise(rng, width, height, 46, 46) + 0.07 * noise(rng, width, height, 5, 5)
    # kamera shovqini: umumiy donalar va rangli dog'chalar birga
    luma = 0.6 * rng.normal(0, 1, (height, width)).astype(np.float32) + noise(rng, width, height, 2.4, 2.4)
    return np.stack([luma + 0.4 * noise(rng, width, height, 9, 9) for _ in range(3)], axis=-1)


def random_field(rng: np.random.Generator, kind: str, width: int, height: int, size: int = 0) -> np.ndarray:
    """Oldindan hisoblangan shovqindan tasodifiy bo'lak: tez, lekin har suratda boshqacha.

    `size` — maydon tomoni; o'lchami har xil suratlar bitta tayyor maydondan foydalanadi."""
    field = _field(kind, max(width, size) + _SPARE, max(height, size) + _SPARE)
    x, y = (int(v) for v in rng.integers(0, _SPARE, 2))
    part = field[y : y + height, x : x + width]
    return part[:: rng.choice((-1, 1)), :: rng.choice((-1, 1))]


@lru_cache(maxsize=6)
def paper_grain(seed: int, surface: str, amount: float, width: int, height: int) -> skia.Image:
    """Qog'oz sirti — betga ko'paytiriladigan (multiply) och kulrang qatlam."""
    rng = np.random.default_rng(seed)
    clouds = noise(rng, width, height, 210, 260)
    mottle = noise(rng, width, height, 26, 26)
    fine = rng.normal(0, 1, (height, width)).astype(np.float32)
    value = 0.35 * fine + 0.9 * clouds + 0.6 * mottle
    if surface == "tolali":
        value = value + 1.5 * noise(rng, width, height, 34, 3) + 0.9 * noise(rng, width, height, 3, 30)
    elif surface == "donador":
        value = value + 1.9 * noise(rng, width, height, 4, 4)
    elif surface == "qayta ishlangan":
        value = value + 1.0 * noise(rng, width, height, 7, 5)
        specks = noise(rng, width, height, 5, 4)
        value -= 7.0 * np.clip(specks - 1.15, 0, 0.5)
    elif surface == "to'lqinsimon":
        value = value + 1.8 * noise(rng, width, height, 150, 38)
    gray = 249 + value * 1.5 * amount
    return to_image(np.repeat(gray[:, :, None], 3, axis=2))


def _tint(base: tuple[int, int, int], value: np.ndarray, swing: tuple[float, float, float]) -> np.ndarray:
    return np.asarray(base, np.float32) + value[:, :, None] * np.asarray(swing, np.float32)


TABLE_SIZE = 1700
"""Stol naqshi rasmining tomoni (px)."""


@lru_cache(maxsize=4)
def table_surface(kind: str, seed: int) -> skia.Image:
    """Stol usti. Ataylab sokin: ko'z daftarda qolishi kerak, naqsh faqat yaqindan seziladi."""
    rng = np.random.default_rng(seed)
    size = TABLE_SIZE

    def spots(cell_x: float, cell_y: float) -> np.ndarray:
        return noise(rng, size, size, cell_x, cell_y)

    fine = rng.normal(0, 1, (size, size)).astype(np.float32)
    if kind == "mato":
        value = 0.45 * spots(2.6, 7) + 0.45 * spots(7, 2.6) + 0.5 * spots(420, 380) + 0.12 * fine
        image = _tint((172, 163, 147), value, (8, 8, 8))
    elif kind in ("och yog'och", "yong'oq yog'och"):
        # Laminat tolasi: juda uzun va past kontrastli yo'llar, ustida mayda qoramtir g'ovaklar.
        value = 0.7 * spots(1100, 46) + 0.5 * spots(800, 13) + 0.45 * spots(420, 4.5) + 0.15 * fine
        value -= 1.3 * np.clip(spots(64, 1.8) - 0.85, 0, 1)
        base, swing = ((197, 174, 143), (8, 9, 10)) if kind == "och yog'och" else ((139, 109, 84), (9, 9, 8))
        image = _tint(base, value, swing)
    else:
        base = {"oq stol": (217, 215, 210), "kulrang stol": (152, 152, 151)}.get(kind, (181, 164, 136))
        value = 0.8 * spots(620, 560) + 0.35 * spots(60, 60) + 0.25 * spots(5, 5) + 0.2 * fine
        image = _tint(base, value, (4, 4, 4))
    return to_image(image).withDefaultMipmaps()
