/**
 * O'zbek qo'l yozuvi shrifti uchun **namuna varag'i** (shablon).
 *
 * O'quvchi chop etilgan A4 varaqdagi kataklarga har bir harfni o'z qo'li bilan
 * yozadi, varaq suratga olinadi va `glyph-extract.ts` har katakdan harfni
 * qirqib, haqiqiy shrift (`.ttf`) yasaydi.
 *
 * Geometriya **millimetrda** beriladi va ikki tomon uchun ham bitta: varaqni
 * chizadigan kod ham, suratdan harflarni o'qiydigan kod ham shu qiymatlardan
 * foydalanadi. Burchaklardagi to'rtta qora kvadrat — suratda varaqni topish va
 * qiyshayganini to'g'rilash (perspektiva) uchun.
 *
 * Har katakda propisdagidek yo'naltiruvchi chiziqlar bor: bosh harf chizig'i,
 * kichik harf (x) chizig'i, asosiy chiziq (baseline) va pastki chiziq — harflar
 * shu chiziqlarga qarab yoziladi, shrift o'lchamlari ham shulardan olinadi.
 */
import { glyphContours, type HandwritingFont } from "./font";
import { InkCanvas } from "./raster";

/** A4 varaq (mm). */
export const PAGE_MM = { width: 210, height: 297 } as const;

/** Burchak belgilari: tomoni (mm) va varaq chetidan masofa (mm). */
export const MARKER_MM = { size: 10, inset: 8 } as const;

/** Kataklar to'ri (mm): chap-yuqori burchak, o'lcham, ustun va qatorlar soni. */
export const GRID_MM = { x: 22, y: 32, width: 166, height: 244, cols: 7, rows: 12 } as const;

/** Bitta katak o'lchami (mm). */
export const CELL_MM = {
  width: GRID_MM.width / GRID_MM.cols,
  height: GRID_MM.height / GRID_MM.rows,
} as const;

/**
 * Katak ichidagi yo'naltiruvchi chiziqlar (katak tepasidan, mm).
 * Bosh harf balandligi — 9 mm, kichik harf (x) balandligi — 4,5 mm.
 */
export const GUIDE_MM = { cap: 4.6, xHeight: 9.1, baseline: 13.6, descender: 18.1 } as const;

/** Katak burchagidagi namuna harf (yozuv) maydoni — o'qishda e'tiborga olinmaydi. */
export const LABEL_MM = { width: 5.2, height: 4.2 } as const;

/** O'zbek lotin alifbosi (kichik va bosh harflar) — c, w ham (o'zlashma so'zlar uchun). */
const LOWER = "abcdefghijklmnopqrstuvwxyz";
const UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
const DIGITS = "0123456789";
const PUNCT = ".,!?:;-()\"+=/%";

/**
 * Shablondagi belgilar tartibi. `ʻ` — oʻ va gʻ dagi tutuq belgisi (U+02BB):
 * matndagi `'`, `ʻ`, `ʼ`, `‘`, `’` hammasi shu bitta qo'lda yozilgan belgi
 * bilan chiziladi.
 */
export const TEMPLATE_CHARS: string[] = [...LOWER, ...UPPER, "ʻ", ...DIGITS, ...PUNCT];

/** Tutuq belgisi o'rnida ishlatiladigan kod nuqtalari (shrift yasashda). */
export const APOSTROPHE_CODES = [0x27, 0x2bb, 0x2bc, 0x2018, 0x2019];

export interface TemplateCell {
  char: string;
  /** Katakning chap-yuqori burchagi (mm). */
  x: number;
  y: number;
}

/** Belgilar kataklari: qatorma-qator, chapdan o'ngga. */
export function templateCells(): TemplateCell[] {
  return TEMPLATE_CHARS.map((char, index) => ({
    char,
    x: GRID_MM.x + (index % GRID_MM.cols) * CELL_MM.width,
    y: GRID_MM.y + Math.floor(index / GRID_MM.cols) * CELL_MM.height,
  }));
}

/** To'rtta burchak belgisining markazlari (mm): chap-yuqori, o'ng-yuqori, o'ng-past, chap-past. */
export function markerCenters(): { x: number; y: number }[] {
  const half = MARKER_MM.size / 2;
  const left = MARKER_MM.inset + half;
  const right = PAGE_MM.width - MARKER_MM.inset - half;
  const top = MARKER_MM.inset + half;
  const bottom = PAGE_MM.height - MARKER_MM.inset - half;
  return [
    { x: left, y: top },
    { x: right, y: top },
    { x: right, y: bottom },
    { x: left, y: bottom },
  ];
}

/* ------------------------------------------------------------------ */
/* Varaqni chizish                                                     */
/* ------------------------------------------------------------------ */

export interface TemplateImage {
  width: number;
  height: number;
  rgba: Uint8ClampedArray;
}

/**
 * Shablonni rasm qilib chizadi (`pxPerMm` — aniqlik; 11.81 ≈ 300 dpi).
 *
 * Ranglar ataylab och: kataklar, chiziqlar va namuna harflar suratda qo'lda
 * yozilgan siyohdan ancha yorug' bo'ladi va o'qishda osongina ajratiladi.
 * `labelFont` — katak burchagidagi namuna harf va sarlavha uchun shrift.
 */
export function renderTemplate(labelFont: HandwritingFont, pxPerMm = 11.81, title?: string): TemplateImage {
  const width = Math.round(PAGE_MM.width * pxPerMm);
  const height = Math.round(PAGE_MM.height * pxPerMm);
  const rgba = new Uint8ClampedArray(width * height * 4).fill(255);
  const px = (mm: number) => Math.round(mm * pxPerMm);

  const rect = (x: number, y: number, w: number, h: number, color: number[]) => {
    const x0 = Math.max(0, px(x));
    const y0 = Math.max(0, px(y));
    const x1 = Math.min(width, px(x + w));
    const y1 = Math.min(height, px(y + h));
    for (let yy = y0; yy < y1; yy += 1) {
      for (let xx = x0; xx < x1; xx += 1) {
        const at = (yy * width + xx) * 4;
        rgba[at] = color[0];
        rgba[at + 1] = color[1];
        rgba[at + 2] = color[2];
      }
    }
  };
  /** Gorizontal chiziq; `dash` > 0 bo'lsa uzuq-uzuq (mm). */
  const hline = (x: number, y: number, w: number, thick: number, color: number[], dash = 0) => {
    if (dash <= 0) {
      rect(x, y - thick / 2, w, thick, color);
      return;
    }
    for (let start = x; start < x + w; start += dash * 2) {
      rect(start, y - thick / 2, Math.min(dash, x + w - start), thick, color);
    }
  };
  const vline = (x: number, y: number, h: number, thick: number, color: number[]) =>
    rect(x - thick / 2, y, thick, h, color);

  /** Shrift bilan matn yozadi (chap-yuqori nuqta, balandlik — mm). */
  const text = (value: string, x: number, baseline: number, sizeMm: number, color: number[]) => {
    const canvas = new InkCanvas(width, height, 2);
    const size = sizeMm * pxPerMm;
    let cursor = x * pxPerMm;
    let drawn = false;
    for (const ch of value) {
      // Bo'shliqning shakli yo'q — faqat kursor suriladi (avval «?» chizilardi).
      const glyph = /\s/.test(ch)
        ? null
        : (glyphContours(labelFont, ch) ?? glyphContours(labelFont, ch === "ʻ" ? "'" : "?"));
      if (glyph) {
        canvas.fill(
          glyph.map((contour) =>
            contour.map((point) => ({ x: cursor + point.x * size, y: baseline * pxPerMm + point.y * size })),
          ),
        );
        drawn = true;
      }
      const glyphObj = labelFont.font.charToGlyph(ch);
      cursor += ((glyphObj.advanceWidth ?? labelFont.upem * 0.5) / labelFont.upem) * size;
    }
    if (!drawn) return;
    const coverage = canvas.resolve(new Float32Array(width * height));
    for (let i = 0, p = 0; i < coverage.length; i += 1, p += 4) {
      const strength = coverage[i];
      if (strength <= 0.001) continue;
      rgba[p] = rgba[p] * (1 - strength) + color[0] * strength;
      rgba[p + 1] = rgba[p + 1] * (1 - strength) + color[1] * strength;
      rgba[p + 2] = rgba[p + 2] * (1 - strength) + color[2] * strength;
    }
  };

  const BLACK = [0, 0, 0];
  const BORDER = [196, 202, 212];
  const GUIDE = [205, 214, 228];
  const BASE = [170, 182, 204];
  const LABEL = [172, 180, 194];

  for (const center of markerCenters()) {
    rect(center.x - MARKER_MM.size / 2, center.y - MARKER_MM.size / 2, MARKER_MM.size, MARKER_MM.size, BLACK);
  }

  text(title ?? "O'zbek qo'l yozuvi - shrift namunasi", 22, 15, 5.5, [70, 80, 100]);
  text("Har katakka burchakdagi harfni o'z yozuvingizda yozing. Pastki qalin chiziq - asosiy chiziq.", 22, 22.5, 3.2, [110, 118, 132]);
  text("ʻ katagiga oʻ va gʻ dagi tutuq belgisini yozing. Ko'k yoki qora ruchka, varaqni to'liq suratga oling.", 22, 27.5, 3.2, [110, 118, 132]);

  for (const cell of templateCells()) {
    // Katak chegarasi.
    hline(cell.x, cell.y, CELL_MM.width, 0.25, BORDER);
    hline(cell.x, cell.y + CELL_MM.height, CELL_MM.width, 0.25, BORDER);
    vline(cell.x, cell.y, CELL_MM.height, 0.25, BORDER);
    vline(cell.x + CELL_MM.width, cell.y, CELL_MM.height, 0.25, BORDER);
    // Yo'naltiruvchi chiziqlar (namuna harf maydonidan o'ngda boshlanadi).
    const from = cell.x + 0.8;
    const span = CELL_MM.width - 1.6;
    hline(from, cell.y + GUIDE_MM.cap, span, 0.2, GUIDE, 0.8);
    hline(from, cell.y + GUIDE_MM.xHeight, span, 0.2, GUIDE);
    hline(from, cell.y + GUIDE_MM.baseline, span, 0.35, BASE);
    hline(from, cell.y + GUIDE_MM.descender, span, 0.2, GUIDE, 0.8);
    // Namuna harf — chap-yuqori burchakda, kichik va och.
    text(cell.char, cell.x + 0.8, cell.y + 3.4, 3.4, LABEL);
  }

  return { width, height, rgba };
}
