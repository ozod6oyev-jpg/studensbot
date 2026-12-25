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


def noise(rng: np.random.Generator, width: int, height: int, cell_x: float, cell_y: float) -> np.ndarray:
    """Silliq shovqin (−1…1 atrofida): `cell` — dog'larning o'rtacha o'lchami (px)."""
    small_w, small_h = max(3, round(width / cell_x) + 2), max(3, round(height / cell_y) + 2)
    seed = rng.normal(128, 42, (small_h, small_w, 1)).repeat(3, axis=2)
    surface = skia.Surface(width, height)
    surface.getCanvas().drawImageRect(to_image(seed), skia.Rect.MakeWH(width, height), SMOOTH)
    return (to_array(surface.makeImageSnapshot())[:, :, 0] - 128) / 84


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
    gray = 247 + value * 2.6 * amount
    return to_image(np.repeat(gray[:, :, None], 3, axis=2))


def _tint(base: tuple[int, int, int], value: np.ndarray, swing: tuple[float, float, float]) -> np.ndarray:
    return np.asarray(base, np.float32) + value[:, :, None] * np.asarray(swing, np.float32)


def table_surface(kind: str, seed: int, width: int, height: int) -> skia.Image:
    """Stol usti. Kamera daftarga qaratilgani uchun ozgina xira ko'rinadi."""
    rng = np.random.default_rng(seed)
    if kind == "mato":
        value = 0.5 * noise(rng, width, height, 3, 9) + 0.5 * noise(rng, width, height, 9, 3)
        value += 0.7 * noise(rng, width, height, 320, 260)
        image = _tint((170, 160, 142), value, (13, 13, 13))
    elif kind in ("oq stol", "kulrang stol"):
        value = 0.8 * noise(rng, width, height, 420, 380) + 0.15 * noise(rng, width, height, 5, 5)
        image = _tint((214, 212, 207) if kind == "oq stol" else (128, 130, 134), value, (7, 7, 7))
    else:
        base, swing = {
            "och yog'och": ((180, 152, 112), (17, 17, 16)),
            "to'q yog'och": ((92, 64, 44), (15, 12, 10)),
        }.get(kind, ((142, 92, 62), (18, 15, 12)))
        # Yog'och tolasi: eniga cho'zilgan shovqin, ichida sekin to'lqinlanadigan halqalar.
        bend = noise(rng, width, height, 700, 150)
        rows = np.arange(height, dtype=np.float32)[:, None]
        rings = np.sin(rows / rng.uniform(15, 26) + bend * 5.0)
        value = (
            0.45 * rings + 0.8 * noise(rng, width, height, 420, 7) + 0.5 * noise(rng, width, height, 160, 3)
        )
        value += 0.5 * noise(rng, width, height, 600, 90)
        image = _tint(base, value, swing)
        plank = height / rng.uniform(1.6, 2.6)
        seams = (np.arange(height) + rng.uniform(0, plank)) % plank
        image *= (1 - 0.45 * np.exp(-((seams - 4) ** 2) / 6.0))[:, None, None].astype(np.float32)
    return to_image(image)
