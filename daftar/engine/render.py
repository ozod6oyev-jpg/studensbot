"""Varaqlarni chizish: PNG/JPEG rasm yoki vektor PDF.

Bir xil matn, uslub va `seed` — har doim bir xil natija.
"""

from __future__ import annotations

from dataclasses import dataclass

import skia

from daftar.engine.fonts import resolve_font
from daftar.engine.ink import Pen
from daftar.engine.layout import Layout, Line, layout_text
from daftar.engine.paper import paint_paper
from daftar.engine.rng import Rng
from daftar.engine.style import NotebookStyle, Side


@dataclass
class Page:
    index: int
    """1 dan boshlanadi."""
    total: int
    side: Side
    width: int
    height: int
    image: skia.Image

    def png(self) -> bytes:
        return bytes(self.image.encodeToData(skia.EncodedImageFormat.kPNG, 100))

    def jpeg(self, quality: int = 92) -> bytes:
        return bytes(self.image.encodeToData(skia.EncodedImageFormat.kJPEG, quality))

    def rgba(self):  # -> numpy.ndarray (H, W, 4)
        return self.image.toarray(colorType=skia.ColorType.kRGBA_8888_ColorType)


@dataclass
class RenderResult:
    pages: list[Page]
    warnings: list[str]
    layout: Layout


def is_verso(style: NotebookStyle, index: int) -> bool:
    """Varaqlar almashib boradi: birinchisi `start_side` bilan boshlanadi."""
    return index % 2 == 0 if style.start_side == Side.VERSO else index % 2 == 1


def draw_page(
    canvas: skia.Canvas, layout: Layout, lines: list[Line], index: int, style: NotebookStyle
) -> Side:
    geo = layout.geometry
    verso = is_verso(style, index)
    paint_paper(canvas, geo, style, verso)
    text_left = geo.text_left_for(verso)
    rng = Rng((style.seed * 2654435761 + index * 40503) & 0xFFFFFFFF)
    pen = Pen(canvas, style, rng, text_left)
    for line_index, line in enumerate(lines):
        pen.begin_line()
        baseline = geo.baseline(line_index)
        for x, atom in line.atoms:
            atom.draw(pen, text_left + x, baseline)
    return Side.VERSO if verso else Side.RECTO


def layout_for(text: str, style: NotebookStyle) -> tuple[Layout, list[str]]:
    primary, secondary, warnings = resolve_font(style.font, style.personal)
    layout = layout_text(text, style, primary, secondary)
    return layout, warnings + layout.warnings


def render_notebook(text: str, style: NotebookStyle | None = None, scale: float = 1.0) -> RenderResult:
    """Matnni qo'lyozma varaqlarga aylantiradi. `scale` — rasm aniqligi (2 — ikki barobar)."""
    style = style or NotebookStyle()
    layout, warnings = layout_for(text, style)
    geo = layout.geometry
    width, height = round(geo.width * scale), round(geo.height * scale)
    pages: list[Page] = []
    for index, lines in enumerate(layout.pages):
        surface = skia.Surface(width, height)
        canvas = surface.getCanvas()
        canvas.scale(scale, scale)
        side = draw_page(canvas, layout, lines, index, style)
        pages.append(Page(index + 1, len(layout.pages), side, width, height, surface.makeImageSnapshot()))
    return RenderResult(pages, warnings, layout)


def render_side_image(text: str, style: NotebookStyle, scale: float = 1.0) -> skia.Image:
    """Faqat birinchi varaq (daftar suratidagi bet uchun)."""
    layout, _ = layout_for(text, style)
    geo = layout.geometry
    surface = skia.Surface(round(geo.width * scale), round(geo.height * scale))
    canvas = surface.getCanvas()
    canvas.scale(scale, scale)
    draw_page(canvas, layout, layout.pages[0], 0, style)
    return surface.makeImageSnapshot()


def images_pdf(images: list[bytes], title: str = "") -> bytes:
    """JPEG suratlardan PDF: har surat — bitta bet, kengligi A4 (595 pt)."""
    stream = skia.DynamicMemoryWStream()
    metadata = skia.PDF.Metadata()
    if title:
        metadata.fTitle = title
    metadata.fCreator = "Daftar"
    document = skia.PDF.MakeDocument(stream, metadata)
    for data in images:
        image = skia.Image.MakeFromEncoded(skia.Data.MakeWithCopy(data))
        width, height = 595.0, 595.0 * image.height() / image.width()
        canvas = document.beginPage(width, height)
        canvas.drawImageRect(image, skia.Rect.MakeWH(width, height))
        document.endPage()
    document.close()
    return bytes(stream.detachAsData())


def render_pdf(text: str, style: NotebookStyle | None = None) -> bytes:
    """Vektor PDF: har varaq alohida bet, yozuv sifatini yo'qotmasdan kattalashtiriladi."""
    return render_pdf_parts([(text, style or NotebookStyle())])


def render_pdf_parts(parts: list[tuple[str, NotebookStyle]], title: str = "") -> bytes:
    """Bir necha matnni (har biri o'z uslubida) bitta PDF ga — masalan, daftarning hamma betlari."""
    stream = skia.DynamicMemoryWStream()
    metadata = skia.PDF.Metadata()
    if title:
        metadata.fTitle = title
    metadata.fCreator = "Daftar"
    document = skia.PDF.MakeDocument(stream, metadata)
    # PDF birligi — pt (1/72 dyuym); varaq pikseli ~150 dpi.
    points = 72 / 150
    for text, style in parts:
        layout, _ = layout_for(text, style)
        geo = layout.geometry
        for index, lines in enumerate(layout.pages):
            canvas = document.beginPage(geo.width * points, geo.height * points)
            canvas.scale(points, points)
            draw_page(canvas, layout, lines, index, style)
            document.endPage()
    document.close()
    return bytes(stream.detachAsData())
