"""Sahna: stol ustida ochiq daftar va unga qaragan kamera.

Betlar uch o'lchamli sirt (buklama yonida ko'tarilgan qog'oz) sifatida hisoblanadi, shuning uchun
kataklar, chiziqlar va yozuv qog'oz bilan birga egiladi. Koordinatalar varaq pikselida:
x — o'ngga (0 — buklama), y — pastga, z — kameraga qarab yuqoriga.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import skia

from daftar.engine.paper import Ruling
from daftar.photo.look import RGB, BookLook, Shot
from daftar.photo.texture import (
    SMOOTH,
    TABLE_SIZE,
    noise,
    paper_grain,
    random_field,
    table_surface,
    to_array,
    to_gray,
    to_image,
)

SUPERSAMPLE = 1.25
STAPLED_SHEETS = 60
"""Bundan qalin daftarlar qisqichlanmaydi, tikiladi yoki yelimlanadi."""
_COLS, _ROWS = 44, 30
_LINEAR = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear)

_RGBA = skia.ColorType.kRGBA_8888_ColorType
_BAND = 96

ShadowBrush = Callable[[skia.Path, float, float, int], None]
"""(shakl, siljish, yumshoqlik, quyuqlik) — stolga tushgan soya."""


@dataclass
class Spread:
    """Ochiq daftarning ikki beti. None — varaq yo'q, muqovaning ichi ko'rinadi."""

    left: skia.Image | None
    right: skia.Image | None
    focus: str
    """Kamera qaragan bet: left | right"""
    page_size: tuple[int, int]
    sheets_left: int = 0
    sheets_right: int = 0
    loose: bool = False
    """Daftar emas, alohida varaq (toza A4)."""
    back_left: skia.Image | None = None
    back_right: skia.Image | None = None
    """Shu varaqlarning orqasidagi yozuv (oq fonda) — yupqa qog'ozdan ozgina bilinib turadi."""
    ruling_left: Ruling | None = None
    ruling_right: Ruling | None = None
    """Bosma chiziqlar: ostidagi varaqlarning chetida ham ko'rinadi."""

    @property
    def middle(self) -> bool:
        """Daftarning qoq o'rtasi: ikki bet — bitta butun varaq, buklamasida temir qisqichlar."""
        return self.sheets_left == self.sheets_right > 0 and self.left is not None and self.right is not None


def _above_table(z: np.ndarray) -> np.ndarray:
    """Qog'oz stoldan pastga tushmaydi; silliq chegara — keskin qirqilsa, soyada sinish chizig'i chiqadi."""
    return (z + np.sqrt(z * z + 90)) / 2


class Surface:
    """Bir tomondagi bet sirti: (u, v) → (x, y, z). u — buklamadan tashqariga, v — tepadan pastga."""

    def __init__(
        self,
        side: int,
        size: tuple[int, int],
        look: BookLook,
        stack: float,
        rng: np.random.Generator,
        flat: bool,
    ):
        self.side = side
        self.width, self.height = size
        self.stack = stack
        self.flat = flat
        self.look = look
        self.wave = float(rng.uniform(-1, 1))
        # Qog'oz hech qachon tekis yotmaydi: bir necha keng, tasodifiy to'lqin va qayrilgan burchaklar.
        self._modes = [
            (rng.uniform(4, 10), rng.uniform(1.2, 7), rng.uniform(1.5, 9), rng.uniform(0, math.tau))
            for _ in range(5)
        ]
        self._corners = rng.uniform(0, 1, 2) ** 2 * (34, 46)
        # Ustki bet dastaning ustiga aniq tushmaydi: ozgina surilgan va burilgan.
        self._shift = rng.uniform(-2.5, 2.5, 2)
        self._skew = rng.uniform(-0.0035, 0.0035)
        s = np.linspace(0.0, self.width, 240)
        z = self._profile(s)
        slope = np.gradient(z, s)
        # Qog'oz cho'zilmaydi: qiya joyda gorizontal kenglik kamayadi.
        run = np.concatenate([[0.0], np.cumsum(np.sqrt(np.clip(1 - slope[:-1] ** 2, 0.2, 1)) * np.diff(s))])
        self._s, self._x = s, run

    def _profile(self, s: np.ndarray) -> np.ndarray:
        if self.flat:
            return np.zeros_like(s)
        # Buklama eng past joy: bet unga silliq qayrilib kiradi.
        climb = self.stack + self.look.dip
        rise = climb * (1 - np.exp(-s / (climb * 1.5 + 18)))
        t = s / (self.look.curl_at * self.width)
        return rise + self.look.curl * t * np.exp(1 - t)

    def _ripple(self, u: np.ndarray, v: np.ndarray) -> np.ndarray:
        total = sum(a * np.sin(kx * u + ky * v + phase) for a, kx, ky, phase in self._modes)
        held = np.clip(u / 0.5, 0, 1)  # buklama betni ushlab turadi, asta-sekin qo'yib yuboradi
        held = held * held * (3 - 2 * held)
        top, bottom = self._corners
        return self.look.wear * (total * held + u**4 * (top * (1 - v) ** 7 + bottom * v**7))

    def at(
        self, u: np.ndarray, v: np.ndarray, drop: float = 0.0, outset: float = 0.0, loose: float = 1.0
    ) -> np.ndarray:
        """(..., 3) nuqtalar. `drop` — sirtdan pastroqdagi qatlam, `outset` — chetdan chiqishi,
        `loose` — ustki betga xos to'lqin va siljishning ulushi (ostidagi varaqlarda kam)."""
        s = u * self.width
        x = np.interp(s, self._s, self._x)
        z = self._profile(s)
        y = v * self.height + outset * 0.35 * (2 * v - 1)
        if not self.flat:
            z = z * (1 + 0.16 * self.wave * np.cos(v * math.pi)) + loose * self._ripple(u, v)
            x = x + loose * u * (self._shift[0] + self._skew * self.height * (v - 0.5))
            y = y + loose * (self._shift[1] * u + self._skew * self.width * u)
            z = _above_table(z - drop)
        return np.stack([self.side * (x + outset * u), y, z], axis=-1)

    def shading(self, light: np.ndarray, contrast: float) -> np.ndarray:
        """Betning yorug'ligi (0–1): sirtning har nuqtasi yorug'likka qanday qaragani bo'yicha."""
        u, v = np.meshgrid(np.linspace(0, 1, 121), np.linspace(0, 1, 91))
        points = self.at(u, v)
        normal = np.cross(np.gradient(points, axis=1), np.gradient(points, axis=0))
        normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
        normal *= np.sign(normal[..., 2:])
        facing = normal @ (light / light[2])
        if self.stack >= 0:
            # Buklama ichida ikki bet bir-birini yoritadi: soya yumshoq, faqat eng tubi ozgina to'q.
            s = u * self.width
            contrast = contrast * (1 - 0.5 * np.exp(-s / 110))
            shade = 0.94 * (1 + contrast * (facing - 1)) - 0.05 * np.exp(-s / 5) - 0.035 * np.exp(-s / 38)
        else:
            shade = 0.94 * (1 + contrast * (facing - 1))
        return np.clip(shade, 0.35, 1.0)


class Camera:
    def __init__(self, shot: Shot, target: tuple[float, float], page_height: float) -> None:
        a, b, c = (math.radians(v) for v in (shot.tilt, shot.yaw, shot.roll))
        pitch = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
        yaw = np.array([[math.cos(b), 0, -math.sin(b)], [0, 1, 0], [math.sin(b), 0, math.cos(b)]])
        roll = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
        self.matrix = pitch @ yaw @ roll
        self.target = np.array([*target, 0.0])
        self.distance = shot.distance * page_height
        self.scale, self.offset = 1.0, np.zeros(2)

    def project(self, points: np.ndarray) -> np.ndarray:
        p = (points - self.target) @ self.matrix.T
        k = self.distance / (self.distance - p[..., 2])
        return np.stack([p[..., 0] * k, p[..., 1] * k], axis=-1) * self.scale + self.offset


def _path(points: np.ndarray) -> skia.Path:
    path = skia.Path()
    path.addPoly([skia.Point(float(x), float(y)) for x, y in points], True)
    return path


def _rounded(x0: float, y0: float, x1: float, y1: float, r: float) -> np.ndarray:
    points = []
    for cx, cy, start in (
        (x1 - r, y0 + r, -90),
        (x1 - r, y1 - r, 0),
        (x0 + r, y1 - r, 90),
        (x0 + r, y0 + r, 180),
    ):
        for i in range(7):
            t = math.radians(start + 15 * i)
            points.append((cx + r * math.cos(t), cy + r * math.sin(t), 0.0))
    return np.array(points)


def _outline(surface: Surface, drop: float = 0.0, outset: float = 0.0, loose: float = 1.0) -> np.ndarray:
    t = np.linspace(0, 1, 40)
    one, zero = np.ones_like(t), np.zeros_like(t)
    u = np.concatenate([t, one, t[::-1]])
    v = np.concatenate([zero, t, one])
    return surface.at(u, v, drop, outset, loose)


def _rgb(color: RGB, k: float = 1.0) -> int:
    return skia.Color(*(max(0, min(255, round(c * k))) for c in color))


def _stretched(field: np.ndarray, width: int, height: int) -> np.ndarray:
    """Kichik maydonni (0–1) rasm o'lchamigacha silliq kattalashtiradi."""
    surface = skia.Surface(width, height)
    small = to_image(np.repeat(field[:, :, None] * 255, 3, axis=2))
    surface.getCanvas().drawImageRect(small, skia.Rect.MakeWH(width, height), SMOOTH)
    return to_gray(surface.makeImageSnapshot())[:, :, None] / 255


def _finished_page(
    page: skia.Image,
    back: skia.Image | None,
    surface: Surface,
    look: BookLook,
    light: np.ndarray,
    contrast: float,
    rng: np.random.Generator,
) -> skia.Image:
    """Bet rasmi haqiqiy qog'ozga aylanadi: sirt, siyohning notekis bosimi, orqa bet izi, soya."""
    width, height = page.width(), page.height()
    area = skia.Rect.MakeWH(width, height)
    paper = np.asarray(look.board if surface.flat and surface.stack >= 0 else look.tones.paper, np.float32)
    # Ruchka hamma joyda bir xil bosmaydi: siyoh goh to'q, goh och chiqadi.
    pressure = random_field(rng, "bosim", width, height)

    canvas_surface = skia.Surface(width, height)
    canvas = canvas_surface.getCanvas()
    grain = paper_grain(look.seed, look.surface, look.grain, 1000, round(1000 * height / width))
    canvas.save()
    if surface.side < 0:  # qo'shni betlarda sirt naqshi takrorlanib ko'rinmasin
        canvas.scale(-1, -1)
        canvas.translate(-width, -height)
    canvas.drawImageRect(grain, area, _LINEAR)
    canvas.restore()
    if back is not None:
        # Orqa betdagi yozuv: teskari, xira va juda och.
        canvas.scale(-1, 1)
        canvas.translate(-width, 0)
        faint = skia.Paint(BlendMode=skia.BlendMode.kMultiply, Alphaf=min(0.12, 0.07 * look.thinness))
        canvas.drawImageRect(_blurred(back, 0.6), area, SMOOTH, faint)
    base = canvas_surface.makeImageSnapshot().toarray(colorType=_RGBA)

    shade = surface.shading(light, contrast)
    if surface.side < 0:
        shade = shade[:, ::-1]
    shade = _stretched(shade, width, height)
    marks = page.toarray(colorType=_RGBA)
    out = np.full((height, width, 4), 255, np.uint8)
    for y in range(0, height, _BAND):  # bo'laklab: katta massivlar xotirani band qilmaydi va ancha tez
        rows = slice(y, y + _BAND)
        ink = (paper - marks[rows, :, :3]) * np.clip(pressure[rows], 0.6, 1.0)[:, :, None]
        lit = (paper * (base[rows, :, :1] / np.float32(250)) - ink) * shade[rows]
        out[rows, :, :3] = np.clip(lit + 0.5, 0, 255)
    return skia.Image.fromarray(out, colorType=_RGBA).withDefaultMipmaps()


def _blurred(image: skia.Image, sigma: float) -> skia.Image:
    surface = skia.Surface(image.width(), image.height())
    blur = skia.ImageFilters.Blur(sigma, sigma, skia.TileMode.kClamp)
    surface.getCanvas().drawImage(image, 0, 0, skia.SamplingOptions(), skia.Paint(ImageFilter=blur))
    return surface.makeImageSnapshot()


def _draw_mesh(
    canvas: skia.Canvas, image: skia.Image, points: np.ndarray, texels: np.ndarray, cols: int, rows: int
) -> None:
    row = cols + 1
    indices: list[int] = []
    for r in range(rows):
        for c in range(cols):
            i = r * row + c
            indices += [i, i + 1, i + row, i + 1, i + row + 1, i + row]
    mesh = skia.Vertices(
        skia.Vertices.kTriangles_VertexMode,
        [skia.Point(float(x), float(y)) for x, y in points],
        [skia.Point(float(x), float(y)) for x, y in texels],
        None,
        indices,
    )
    mirror = skia.TileMode.kMirror
    shader = image.makeShader(mirror, mirror, _LINEAR)
    canvas.drawVertices(mesh, skia.Paint(AntiAlias=True, Shader=shader))


def _draw_page(canvas: skia.Canvas, camera: Camera, surface: Surface, image: skia.Image) -> None:
    u, v = np.meshgrid(np.linspace(0, 1, _COLS + 1), np.linspace(0, 1, _ROWS + 1))
    points = camera.project(surface.at(u, v)).reshape(-1, 2)
    across = u if surface.side > 0 else 1 - u
    texels = np.stack([across * image.width(), v * image.height()], axis=-1).reshape(-1, 2)
    _draw_mesh(canvas, image, points, texels, _COLS, _ROWS)


def _draw_stack(
    canvas: skia.Canvas,
    camera: Camera,
    surface: Surface,
    look: BookLook,
    sheets: int,
    rng: np.random.Generator,
    ruling: Ruling | None,
    reach: float,
) -> None:
    """Bet ostidagi varaqlar: chetlari yoyilgan qatlamlar — daftar qalinligi shundan seziladi.

    Chiziqlar varaqning chetigacha bosiladi, shuning uchun har qatlam chetida ularning xira davomi bor.
    """
    if sheets <= 0:
        return
    layers = min(18, max(2, round(2 + sheets * 0.34)))
    # Pastki varaqlar muqova chetigacha pog'ona-pog'ona chiqib turadi.
    outer = abs(float(surface.at(np.ones(1), np.full(1, 0.5), surface.stack, 0.0, 0.25)[0, 0]))
    room = max(2.0, reach - outer)
    fan = room if sheets >= 4 else min(room, look.fan * (2.5 + sheets))
    edge = skia.Paint(
        AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=max(0.7, camera.scale * 0.55)
    )
    for i in range(layers):
        part = 1 - i / layers
        lag = part ** (0.7 + 0.5 * look.fan)
        path = _path(
            camera.project(
                _outline(surface, surface.stack * part, fan * lag + rng.uniform(-0.6, 0.6), loose=0.25)
            )
        )
        canvas.drawPath(
            path, skia.Paint(AntiAlias=True, Color=_rgb(look.tones.paper, rng.uniform(0.84, 0.94)))
        )
        edge.setColor(_rgb(look.tones.paper, rng.uniform(0.68, 0.80)))
        canvas.drawPath(path, edge)
        if ruling is not None:
            shape = (surface.stack * part, fan * lag, float(rng.uniform(-0.5, 0.5)))
            _draw_ruling_edge(canvas, camera, surface, look, ruling, shape)


def _draw_ruling_edge(
    canvas: skia.Canvas,
    camera: Camera,
    surface: Surface,
    look: BookLook,
    ruling: Ruling,
    layer: tuple[float, float, float],
) -> None:
    """Bitta qatlam chetidagi bosma chiziqlar: gorizontallari yon chetda, tiklari pastki chetda."""
    drop, outset, slip = layer
    tones = look.tones
    grid = bool(ruling.columns)

    def strip(positions: tuple[float, ...], down: bool) -> skia.Path:
        path = skia.Path()
        if not positions:
            return path
        at = np.array(positions)
        if down:
            u = (at if surface.side > 0 else surface.width - at) / surface.width
            ends = [surface.at(u, np.full_like(u, v), drop, outset, 0.25) for v in (0.975, 1.0)]
        else:
            v = (at + slip) / surface.height
            ends = [surface.at(np.full_like(v, u), v, drop, outset, 0.25) for u in (0.97, 1.0)]
        for a, b in zip(*(camera.project(end) for end in ends), strict=True):
            path.moveTo(float(a[0]), float(a[1]))
            path.lineTo(float(b[0]), float(b[1]))
        return path

    def ink(color: RGB, alpha: float, width: float) -> skia.Paint:
        alpha = min(1.0, alpha * tones.strength)
        paint = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=width * camera.scale)
        paint.setColor(skia.Color(*(round(c * 0.86) for c in color), round(255 * alpha)))
        return paint

    printed = ink(tones.grid, 0.34, 1.0) if grid else ink(tones.rule, 0.5, 1.8)
    canvas.drawPath(strip(ruling.rows, False), printed)
    canvas.drawPath(strip(ruling.columns, True), printed)
    if ruling.margin is not None:
        canvas.drawPath(strip((ruling.margin,), True), ink(tones.margin, 0.4, 1.5))


def _frame(shot: Shot, spread: Spread, camera: Camera, long_side: int) -> tuple[int, int]:
    """Kadr: tanlangan bet to'liq, qo'shni bet qisman ko'rinadi."""
    width, height = spread.page_size
    rng = np.random.default_rng(shot.seed + 1)
    side = 1 if spread.focus == "right" else -1
    bleed = 0.0 if spread.loose else 12.0
    u, v = np.meshgrid(np.linspace(0, 1, 9), np.linspace(0, 1, 9))
    if spread.loose:
        xs = (u - 0.5) * width
    else:
        inner = shot.neighbour * width
        xs = side * (-inner + u * (width + inner + bleed))
    corners = np.stack([xs, v * (height + 2 * bleed) - bleed, np.full_like(u, 20.0)], axis=-1)
    flat = camera.project(corners).reshape(-1, 2)
    (x0, y0), (x1, y1) = flat.min(axis=0), flat.max(axis=0)
    if not spread.loose:
        # Qo'shni bet tomonda kadr daftar ichidan kesiladi.
        inner_edge = camera.project(corners[:, 0]).mean(axis=0)[0]
        x0, x1 = (inner_edge, x1) if side > 0 else (x0, inner_edge)
    left, right = rng.uniform(12, 56, 2)
    top, bottom = rng.uniform(12, 52, 2)
    if not spread.loose:
        left, right = (0.0, right) if side > 0 else (left, 0.0)
    x0, x1, y0, y1 = x0 - left, x1 + right, y0 - top, y1 + bottom
    k = long_side / max(x1 - x0, y1 - y0)
    camera.scale = k
    camera.offset = np.array([-x0 * k, -y0 * k])
    return round((x1 - x0) * k), round((y1 - y0) * k)


def _draw_table(canvas: skia.Canvas, camera: Camera, shot: Shot, reach: float) -> None:
    """Stol ham sahnaning bir qismi: naqshi kameraga qarab daftar bilan birga qisqaradi."""
    texture = table_surface(shot.table, shot.table_seed)
    rng = np.random.default_rng(shot.seed + 2)
    n = 14
    a, b = np.meshgrid(np.linspace(-1, 1, n + 1), np.linspace(-1, 1, n + 1))
    turn = math.radians(shot.table_angle)
    ground = np.stack([a * reach + camera.target[0], b * reach + camera.target[1], np.zeros_like(a)], axis=-1)
    points = camera.project(ground).reshape(-1, 2)
    # Naqsh kvadrati burilganda ham kadrni to'liq yopsin; tolalar esa ozgina egri o'tsin.
    k = TABLE_SIZE / 2 / 1.5
    move = rng.uniform(-0.04, 0.04, 2) * TABLE_SIZE
    along = (a * math.cos(turn) + b * math.sin(turn)) * k
    across = (b * math.cos(turn) - a * math.sin(turn)) * k
    across = across + 7 * np.sin(along / 260 + move[0])
    texels = np.stack([along + TABLE_SIZE / 2 + move[0], across + TABLE_SIZE / 2 + move[1]], axis=-1)
    _draw_mesh(canvas, texture, points, texels.reshape(-1, 2), n, n)


def photograph(spread: Spread, look: BookLook, shot: Shot, long_side: int = 1800) -> skia.Image:
    """Daftarning tayyor surati."""
    page_w, page_h = spread.page_size
    rng = np.random.default_rng(shot.seed)
    side = 1 if spread.focus == "right" else -1
    target = (0.0, page_h / 2) if spread.loose else (side * page_w * 0.42, page_h / 2)
    camera = Camera(shot, target, page_h)
    out_w, out_h = _frame(shot, spread, camera, long_side)
    camera.scale *= SUPERSAMPLE
    camera.offset = camera.offset * SUPERSAMPLE
    big_w, big_h = round(out_w * SUPERSAMPLE), round(out_h * SUPERSAMPLE)

    surface = skia.Surface(big_w, big_h)
    canvas = surface.getCanvas()
    _draw_table(canvas, camera, shot, reach=1.15 * max(page_w * 1.3, page_h))
    # Deraza yorug'ligi keng va yumshoq, xona chirog'i esa yo'naltirilganroq.
    evening = shot.light == "evening"
    light = np.array([(shot.lamp[0] - 0.5) * 1.15, (shot.lamp[1] - 0.5) * 0.9, 1.0])
    contrast = 0.62 if evening else 0.5
    away = -light[:2] / max(1e-6, float(np.linalg.norm(light[:2])))

    def shadow(path: skia.Path, reach: float, blur: float, alpha: int) -> None:
        moved = skia.Path(path)
        moved.offset(float(away[0] * reach * camera.scale), float(away[1] * reach * camera.scale))
        paint = skia.Paint(AntiAlias=True, Color=skia.Color(30, 24, 20, alpha))
        paint.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur * camera.scale))
        # Yumshoq soya kichik qatlamda chiziladi — ko'zga bir xil, lekin ancha tez.
        k = max(1, int(blur * camera.scale / 2))
        layer = skia.Surface(math.ceil(big_w / k), math.ceil(big_h / k))
        layer.getCanvas().scale(1 / k, 1 / k)
        layer.getCanvas().drawPath(moved, paint)
        area = skia.Rect.MakeWH(layer.width() * k, layer.height() * k)
        canvas.drawImageRect(layer.makeImageSnapshot(), area, _LINEAR)

    if spread.loose:
        image = spread.right or spread.left
        assert image is not None
        _loose_sheet(canvas, camera, image, spread, look, light, contrast, shadow, rng)
    else:
        _draw_book(canvas, camera, spread, look, light, contrast, shadow, rng)

    small = skia.Surface(out_w, out_h)
    small.getCanvas().drawImageRect(surface.makeImageSnapshot(), skia.Rect.MakeWH(out_w, out_h), _LINEAR)
    return to_image(_develop(small.makeImageSnapshot(), shot, rng))


def _draw_book(
    canvas: skia.Canvas,
    camera: Camera,
    spread: Spread,
    look: BookLook,
    light: np.ndarray,
    contrast: float,
    shadow: ShadowBrush,
    rng: np.random.Generator,
) -> None:
    page_w, page_h = spread.page_size
    total = spread.sheets_left + spread.sheets_right
    rim = rng.uniform(4.5, 8.5)
    board = _rounded(-page_w - rim, -rim * 0.8, page_w + rim, page_h + rim * 0.8, 11)
    lying = _path(camera.project(board))
    shadow(lying, 16 + total * 0.2, 30, 60)
    shadow(lying, 5 + total * 0.1, 9, 85)
    shadow(lying, 1.5, 2.5, 100)
    # Muqovaning rangi tepadan deyarli ko'rinmaydi: faqat bizga yaqin chetida ingichka hoshiya.
    edge = board + np.array([rng.uniform(-1.4, 1.4), rng.uniform(1.6, 3.4), 0.0])
    canvas.drawPath(_path(camera.project(edge)), skia.Paint(AntiAlias=True, Color=_rgb(look.cover, 0.82)))
    canvas.drawPath(lying, skia.Paint(AntiAlias=True, Color=_rgb(look.board, 0.92)))
    leaves: list[tuple[Surface, skia.Image | None, skia.Image | None]] = []
    for sign, page, back, sheets, ruling in (
        (-1, spread.left, spread.back_left, spread.sheets_left, spread.ruling_left),
        (1, spread.right, spread.back_right, spread.sheets_right, spread.ruling_right),
    ):
        flat = page is None
        sheet = Surface(sign, spread.page_size, look, 0.0 if flat else 2.5 + 0.44 * sheets, rng, flat)
        if not flat:
            _draw_stack(canvas, camera, sheet, look, sheets, rng, ruling, page_w + rim * 0.3)
            shadow(_path(camera.project(_outline(sheet))), 2.5, 3.5, 60)
        leaves.append((sheet, page, back))
    # Betlar soyalardan keyin: biri ikkinchisiga buklama bo'ylab qora soya tashlamaydi.
    for sheet, page, back in leaves:
        if page is None:
            blank = skia.Surface(page_w, page_h)
            blank.getCanvas().clear(_rgb(look.board))
            page = blank.makeImageSnapshot()
        _draw_page(canvas, camera, sheet, _finished_page(page, back, sheet, look, light, contrast, rng))
        if not sheet.flat:
            _draw_edge(canvas, camera, sheet)
    _draw_fold(canvas, camera, leaves[1][0] if spread.right is not None else leaves[0][0], spread.middle, rng)
    if spread.middle and total <= STAPLED_SHEETS:
        _draw_staples(canvas, camera, leaves[1][0], light, rng)


def _draw_fold(
    canvas: skia.Canvas, camera: Camera, sheet: Surface, middle: bool, rng: np.random.Generator
) -> None:
    """Buklama chizig'i: o'rta varaqda — qog'ozdagi ezilgan iz, boshqa joyda — ikki bet tutashgan tirqish."""
    v = np.linspace(0, 1, 90)
    spine = sheet.at(np.zeros_like(v), v)
    spine[:, 0] = np.convolve(rng.normal(0, 0.5, len(v) + 8), np.ones(9) / 9, "valid")
    points = camera.project(spine)
    scale = camera.scale

    def trace(width: float, color: int, blur: float = 0.0, aside: float = 0.0) -> None:
        paint = skia.Paint(
            AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=width * scale, Color=color
        )
        if blur:
            paint.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur * scale))
        path = skia.Path()
        path.addPoly([skia.Point(float(x + aside * scale), float(y)) for x, y in points], False)
        canvas.drawPath(path, paint)

    if not middle:
        trace(5.0, skia.Color(60, 50, 40, 46), blur=2.4)
        trace(1.3, skia.Color(58, 50, 42, 120))
        return
    trace(3.4, skia.Color(70, 60, 48, 34), blur=1.6)
    trace(1.0, skia.Color(255, 253, 248, 90), aside=1.1)
    # Ezilgan iz bir tekis emas: goh bilinadi, goh deyarli yo'qoladi.
    crease = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=1.0 * scale)
    strength = np.interp(
        np.arange(len(v)), np.arange(0, len(v) + 9, 9), rng.uniform(45, 105, len(v) // 9 + 1)
    )
    for (ax, ay), (bx, by), alpha in zip(points[:-1], points[1:], strength[:-1], strict=True):
        crease.setColor(skia.Color(84, 74, 62, int(alpha)))
        canvas.drawLine(float(ax), float(ay), float(bx), float(by), crease)


def _draw_staples(
    canvas: skia.Canvas, camera: Camera, sheet: Surface, light: np.ndarray, rng: np.random.Generator
) -> None:
    """O'rta varaqdagi ikkita temir qisqich: oyoqchalari ichkariga bukilgan, uchlari bir-biriga qaragan."""
    scale = camera.scale
    mm = sheet.height / 205
    glow = light[:2] / max(1e-6, float(np.linalg.norm(light[:2])))

    def stroke(
        a: np.ndarray, b: np.ndarray, width: float, color: int, aside: float = 0.0, blur: float = 0.0
    ) -> None:
        paint = skia.Paint(
            AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=width * mm * scale, Color=color
        )
        paint.setStrokeCap(skia.Paint.kRound_Cap)
        if blur:
            paint.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur * mm * scale))
        dx, dy = (float(g * aside * mm * scale) for g in glow)
        canvas.drawLine(float(a[0]) + dx, float(a[1]) + dy, float(b[0]) + dx, float(b[1]) + dy, paint)

    ground = float(sheet.at(np.zeros(1), np.zeros(1))[0, 2])
    lean = rng.uniform(-0.25, 0.25)
    for place in (0.235, 0.765):
        center = (place + rng.uniform(-0.008, 0.008)) * sheet.height
        for sign in (-1, 1):
            hole = np.array([lean * mm, center + sign * 6.0 * mm, ground])
            tip = np.array(
                [rng.uniform(-0.55, 0.55) * mm, center + sign * rng.uniform(0.3, 1.5) * mm, ground + 2.5]
            )
            a, b = camera.project(np.stack([hole, tip]))
            stroke(a, a, 1.5, skia.Color(50, 42, 34, 95), blur=0.35)  # sim qog'ozni ezib kirgan joy
            stroke(a, b, 0.7, skia.Color(40, 34, 28, 120), aside=-0.42, blur=0.28)
            stroke(a, b, 0.62, skia.Color(112, 112, 116))
            stroke(a, b, 0.42, skia.Color(168, 169, 173), aside=0.05)
            stroke(a, b, 0.14, skia.Color(238, 239, 242), aside=0.12)


def _draw_edge(canvas: skia.Canvas, camera: Camera, sheet: Surface) -> None:
    """Qog'oz qirrasi — zo'rg'a bilinadigan chiziq (buklama tomonida yo'q)."""
    line = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, Color=skia.Color(110, 102, 88, 60))
    line.setStrokeWidth(0.8 * camera.scale)
    path = skia.Path()
    points = camera.project(_outline(sheet))
    path.addPoly([skia.Point(float(x), float(y)) for x, y in points], sheet.stack < 0)
    canvas.drawPath(path, line)


def _loose_sheet(
    canvas: skia.Canvas,
    camera: Camera,
    image: skia.Image,
    spread: Spread,
    look: BookLook,
    light: np.ndarray,
    contrast: float,
    shadow: ShadowBrush,
    rng: np.random.Generator,
) -> None:
    """Alohida varaq: ozgina to'lqinlangan, muqovasiz."""
    page_w, page_h = spread.page_size

    class Sheet(Surface):
        def at(self, u, v, drop=0.0, outset=0.0, loose=1.0):  # type: ignore[no-untyped-def]
            bow = 9 + 9 * np.sin(u * 2.6 + 0.4 + self.wave) * (0.6 + 0.4 * np.cos(v * 3 + self.wave))
            z = bow + self._ripple(u, v)
            return np.stack([(u - 0.5) * page_w, v * page_h, _above_table(z)], axis=-1)

    sheet = Sheet(1, spread.page_size, look, -1.0, rng, True)
    outline = _path(camera.project(_outline(sheet)))
    shadow(outline, 9, 16, 60)
    shadow(outline, 4, 5, 70)
    shadow(outline, 1, 1.8, 60)
    page = _finished_page(image, spread.back_right, sheet, look, light, contrast, rng)
    _draw_page(canvas, camera, sheet, page)
    _draw_edge(canvas, camera, sheet)


def _develop(photo: skia.Image, shot: Shot, rng: np.random.Generator) -> np.ndarray:
    """Telefon kamerasining izi: linza yumshoqligi, yorug'lik tushishi, oq balansi va shovqin."""
    height, width = photo.height(), photo.width()
    unit = max(width, height) / 1800
    y, x = np.meshgrid(
        np.linspace(0, 1, height, dtype=np.float32), np.linspace(0, 1, width, dtype=np.float32), indexing="ij"
    )
    # Linza kadr o'rtasida o'tkir, burchaklarda ozgina yumshoq.
    middle = ((x - 0.5) ** 2 + (y - 0.5) ** 2)[:, :, None]
    soft = np.clip(1.5 * middle - 0.05, 0, 0.7)
    image = to_array(photo) * (1 - soft) + to_array(_blurred(photo, 1.2 * unit)) * soft

    lamp_x, lamp_y = shot.lamp
    distance = np.sqrt((x - lamp_x) ** 2 + (y - lamp_y) ** 2)
    evening = shot.light == "evening"
    # Telefon oq balansini o'zi to'g'rilaydi: kechqurun ham rang sarg'ayib ketmaydi, faqat iliqroq.
    if evening:
        gain = 0.99 - 0.17 * np.clip(distance - 0.2, 0, 1.4)
        balance = np.array([1.025, 0.965, 0.885 - 0.03 * shot.warmth], np.float32)
        grain = 2.3 * shot.noise
    else:
        gain = 1.05 - 0.10 * np.clip(distance - 0.2, 0, 1.4)
        balance = np.array([1 + 0.012 * shot.warmth, 1.0, 0.992 - 0.03 * shot.warmth], np.float32)
        grain = 1.2 * shot.noise
    if shot.white_sheet:
        gain = 0.45 * gain + (0.66 if evening else 0.64)
        balance = 1 + (balance - 1) * 0.12
    gain += 0.012 * noise(rng, width, height, width / 2.5, height / 2.5)
    gain *= 1 - (0.12 if evening else 0.07) * middle[:, :, 0] * 2
    if shot.hand_shadow:
        # Soya chiroqqa qarama-qarshi burchakdan, chegarasi juda yumshoq.
        edge = (x if lamp_x < 0.5 else 1 - x) * 0.75 + y * 0.65
        gain *= 1 - (0.12 if evening else 0.07) / (1 + np.exp(-(edge - 1.08) / 0.13))
    gain *= 1 + shot.exposure
    out = image * gain[:, :, None] * balance
    # Rang bir tekis emas: chiroqqa yaqin tomoni iliqroq, narigi tomoni sovuqroq.
    out *= 1 + (distance - 0.8)[:, :, None] * np.array([-0.012, 0.0, 0.018], np.float32)

    # Telefon ishlovi: qora-oq farqi ozgina kuchaytiriladi, eng yorug' joylar esa siqiladi.
    out = out / 255
    out = 255 * np.where(out > 0.8, 0.8 + 0.2 * np.tanh((out - 0.8) / 0.2), out - 0.10 * out * (0.8 - out))

    # Telefon shovqinni tekislaydi — mayda donalar emas, yumshoq dog'chalar qoladi.
    dust = random_field(rng, "kamera", width, height, size=max(width, height))
    return out + dust * grain * (1.3 - out / 400)
