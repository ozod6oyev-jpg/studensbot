/**
 * Namuna varag'i suratidan **shrift yasash**.
 *
 * Bosqichlar:
 *   1. burchakdagi to'rtta qora kvadrat topiladi (varaq qayerda ekani);
 *   2. ular orqali perspektiva (gomografiya) hisoblanadi — surat qiya yoki
 *      burchak ostida olingan bo'lsa ham kataklar aniq joyidan kesiladi;
 *   3. har katak to'g'rilangan holda o'qiladi, siyoh fondan ajratiladi (och
 *      yo'naltiruvchi chiziqlar, katak chegarasi va namuna harf tashlanadi),
 *      mayda dog'lar olib tashlanadi;
 *   4. harf chegarasi (kontur) kuzatiladi, silliqlanadi va soddalashtiriladi;
 *   5. konturlar shrift birliklariga o'tkaziladi: asosiy chiziq = 0, bosh harf
 *      balandligi (9 mm) = 700 birlik — shu bilan harflar bir-biriga mos
 *      o'lchamda chiqadi;
 *   6. opentype.js bilan haqiqiy `.ttf` shrift yig'iladi.
 *
 * Birinchi bosqich harflarni alohida chizadi (so'z ichida harflar o'zaro
 * ulanmaydi) — bu bosma-qo'lyozma uslubi uchun yetarli.
 */
import * as opentype from "opentype.js";
import {
  APOSTROPHE_CODES,
  CELL_MM,
  GUIDE_MM,
  LABEL_MM,
  markerCenters,
  templateCells,
  type TemplateCell,
} from "./glyph-template";
import type { SampleImage } from "./sample";

type Point = { x: number; y: number };

/** Kesib olingan katak aniqligi (piksel/mm). */
const CELL_PX_PER_MM = 12;
/** Shrift birligida 1 mm (bosh harf balandligi 9 mm → 700 birlik). */
const UNITS_PER_MM = 700 / (GUIDE_MM.baseline - GUIDE_MM.cap);
/** Harf atrofidagi bo'sh joy (shrift birligida): harflar orasi ~0,8 mm. */
const SIDE_BEARING = 32;

/* ------------------------------------------------------------------ */
/* Kulrang rasm va burchak belgilari                                    */
/* ------------------------------------------------------------------ */

interface Gray {
  width: number;
  height: number;
  data: Float32Array;
}

export function toGray(image: SampleImage): Gray {
  const data = new Float32Array(image.width * image.height);
  for (let i = 0, p = 0; i < data.length; i += 1, p += 4) {
    data[i] = 0.299 * image.data[p] + 0.587 * image.data[p + 1] + 0.114 * image.data[p + 2];
  }
  return { width: image.width, height: image.height, data };
}

/** Rasmni butun songa kichraytiradi (belgilarni tez topish uchun). */
function downscale(gray: Gray, maxSide: number): { gray: Gray; factor: number } {
  const factor = Math.max(1, Math.ceil(Math.max(gray.width, gray.height) / maxSide));
  if (factor === 1) return { gray, factor };
  const width = Math.floor(gray.width / factor);
  const height = Math.floor(gray.height / factor);
  const data = new Float32Array(width * height);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      let sum = 0;
      for (let dy = 0; dy < factor; dy += 1) {
        const row = (y * factor + dy) * gray.width + x * factor;
        for (let dx = 0; dx < factor; dx += 1) sum += gray.data[row + dx];
      }
      data[y * width + x] = sum / (factor * factor);
    }
  }
  return { gray: { width, height, data }, factor };
}

/** Otsu usulida qora/oq chegarasi. */
function otsu(values: Float32Array): number {
  const histogram = new Array<number>(256).fill(0);
  for (const value of values) histogram[Math.max(0, Math.min(255, Math.round(value)))] += 1;
  const total = values.length;
  let sum = 0;
  for (let i = 0; i < 256; i += 1) sum += i * histogram[i];
  let sumB = 0;
  let weightB = 0;
  let best = 0;
  let threshold = 128;
  for (let i = 0; i < 256; i += 1) {
    weightB += histogram[i];
    if (weightB === 0) continue;
    const weightF = total - weightB;
    if (weightF === 0) break;
    sumB += i * histogram[i];
    const meanB = sumB / weightB;
    const meanF = (sum - sumB) / weightF;
    const between = weightB * weightF * (meanB - meanF) ** 2;
    if (between > best) {
      best = between;
      threshold = i;
    }
  }
  return threshold;
}

interface Component {
  area: number;
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
  sumX: number;
  sumY: number;
  pixels?: number[];
}

/** Bog'langan qismlarni (4-qo'shni) topadi. */
function components(mask: Uint8Array, width: number, height: number, keepPixels = false): Component[] {
  const seen = new Uint8Array(mask.length);
  const stack: number[] = [];
  const result: Component[] = [];
  for (let start = 0; start < mask.length; start += 1) {
    if (!mask[start] || seen[start]) continue;
    const component: Component = { area: 0, minX: Infinity, minY: Infinity, maxX: -1, maxY: -1, sumX: 0, sumY: 0 };
    if (keepPixels) component.pixels = [];
    seen[start] = 1;
    stack.push(start);
    while (stack.length > 0) {
      const at = stack.pop() as number;
      const x = at % width;
      const y = (at - x) / width;
      component.area += 1;
      component.sumX += x;
      component.sumY += y;
      if (x < component.minX) component.minX = x;
      if (x > component.maxX) component.maxX = x;
      if (y < component.minY) component.minY = y;
      if (y > component.maxY) component.maxY = y;
      component.pixels?.push(at);
      const next = [x > 0 ? at - 1 : -1, x < width - 1 ? at + 1 : -1, y > 0 ? at - width : -1, y < height - 1 ? at + width : -1];
      for (const n of next) {
        if (n >= 0 && mask[n] && !seen[n]) {
          seen[n] = 1;
          stack.push(n);
        }
      }
    }
    result.push(component);
  }
  return result;
}

/**
 * To'rtta burchak belgisini topadi: qora, to'ldirilgan, kvadratga yaqin
 * qismlar orasidan har chorakda rasm burchagiga eng yaqini olinadi.
 * Tartib: chap-yuqori, o'ng-yuqori, o'ng-past, chap-past (piksel, to'liq rasm).
 */
export function findMarkers(gray: Gray): Point[] | null {
  const { gray: small, factor } = downscale(gray, 1000);
  const threshold = Math.min(otsu(small.data), 110);
  const mask = new Uint8Array(small.data.length);
  for (let i = 0; i < mask.length; i += 1) mask[i] = small.data[i] < threshold ? 1 : 0;

  const minSide = Math.min(small.width, small.height);
  const candidates = components(mask, small.width, small.height).filter((component) => {
    const w = component.maxX - component.minX + 1;
    const h = component.maxY - component.minY + 1;
    const side = Math.max(w, h);
    return (
      side >= minSide * 0.015 &&
      side <= minSide * 0.12 &&
      w / h > 0.6 &&
      w / h < 1.65 &&
      component.area / (w * h) > 0.72
    );
  });

  const corners: Point[] = [
    { x: 0, y: 0 },
    { x: small.width, y: 0 },
    { x: small.width, y: small.height },
    { x: 0, y: small.height },
  ];
  const picked: Point[] = [];
  for (let index = 0; index < 4; index += 1) {
    const corner = corners[index];
    let best: Component | null = null;
    let bestScore = Infinity;
    for (const component of candidates) {
      const cx = component.sumX / component.area;
      const cy = component.sumY / component.area;
      const inQuadrant = (cx < small.width / 2) === (corner.x === 0) && (cy < small.height / 2) === (corner.y === 0);
      if (!inQuadrant) continue;
      const score = Math.hypot(cx - corner.x, cy - corner.y) / Math.sqrt(component.area);
      if (score < bestScore) {
        bestScore = score;
        best = component;
      }
    }
    if (!best) return null;
    picked.push({
      x: (best.sumX / best.area + 0.5) * factor,
      y: (best.sumY / best.area + 0.5) * factor,
    });
  }
  return picked;
}

/* ------------------------------------------------------------------ */
/* Perspektiva (gomografiya)                                           */
/* ------------------------------------------------------------------ */

/** 4 juft nuqtadan `from → to` gomografiyasini hisoblaydi (8 noma'lum). */
export function homography(from: Point[], to: Point[]): number[] {
  const a: number[][] = [];
  const b: number[] = [];
  for (let i = 0; i < 4; i += 1) {
    const { x, y } = from[i];
    const { x: u, y: v } = to[i];
    a.push([x, y, 1, 0, 0, 0, -u * x, -u * y]);
    b.push(u);
    a.push([0, 0, 0, x, y, 1, -v * x, -v * y]);
    b.push(v);
  }
  // Gauss usuli (asosiy elementni tanlab).
  const n = 8;
  for (let col = 0; col < n; col += 1) {
    let pivot = col;
    for (let row = col + 1; row < n; row += 1) if (Math.abs(a[row][col]) > Math.abs(a[pivot][col])) pivot = row;
    [a[col], a[pivot]] = [a[pivot], a[col]];
    [b[col], b[pivot]] = [b[pivot], b[col]];
    const div = a[col][col];
    if (Math.abs(div) < 1e-12) throw new Error("Burchak belgilari bir chiziqda — varaq aniqlanmadi.");
    for (let row = 0; row < n; row += 1) {
      if (row === col) continue;
      const factor = a[row][col] / div;
      if (factor === 0) continue;
      for (let k = col; k < n; k += 1) a[row][k] -= factor * a[col][k];
      b[row] -= factor * b[col];
    }
  }
  const h = b.map((value, index) => value / a[index][index]);
  return [...h, 1];
}

export function project(h: number[], x: number, y: number): Point {
  const w = h[6] * x + h[7] * y + h[8];
  return { x: (h[0] * x + h[1] * y + h[2]) / w, y: (h[3] * x + h[4] * y + h[5]) / w };
}

function sample(gray: Gray, x: number, y: number): number {
  if (x < 0 || y < 0 || x >= gray.width - 1 || y >= gray.height - 1) return 255;
  const x0 = Math.floor(x);
  const y0 = Math.floor(y);
  const fx = x - x0;
  const fy = y - y0;
  const at = y0 * gray.width + x0;
  const top = gray.data[at] * (1 - fx) + gray.data[at + 1] * fx;
  const bottom = gray.data[at + gray.width] * (1 - fx) + gray.data[at + gray.width + 1] * fx;
  return top * (1 - fy) + bottom * fy;
}

/* ------------------------------------------------------------------ */
/* Katakdan siyoh niqobi                                               */
/* ------------------------------------------------------------------ */

interface CellInk {
  width: number;
  height: number;
  mask: Uint8Array;
  /** Siyoh piksellari soni (bo'sh katakni aniqlash uchun). */
  ink: number;
}

function cellInk(gray: Gray, h: number[], cell: TemplateCell): CellInk {
  const width = Math.round(CELL_MM.width * CELL_PX_PER_MM);
  const height = Math.round(CELL_MM.height * CELL_PX_PER_MM);
  const values = new Float32Array(width * height);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const point = project(h, cell.x + (x + 0.5) / CELL_PX_PER_MM, cell.y + (y + 0.5) / CELL_PX_PER_MM);
      values[y * width + x] = sample(gray, point.x, point.y);
    }
  }

  // Fon yorug'ligi — katakning yorug' qismi (85-foizil): soya yoki notekis
  // yoritilgan suratda ham siyoh fonga nisbatan aniqlanadi.
  const sorted = Float32Array.from(values).sort();
  const background = Math.max(60, sorted[Math.floor(sorted.length * 0.85)]);
  const threshold = background * 0.55;

  const border = Math.round(0.7 * CELL_PX_PER_MM);
  const labelW = Math.round(LABEL_MM.width * CELL_PX_PER_MM);
  const labelH = Math.round(LABEL_MM.height * CELL_PX_PER_MM);
  const mask = new Uint8Array(width * height);
  for (let y = border; y < height - border; y += 1) {
    for (let x = border; x < width - border; x += 1) {
      if (x < labelW && y < labelH) continue;
      if (values[y * width + x] < threshold) mask[y * width + x] = 1;
    }
  }

  // Mayda dog'lar (chang, JPEG shovqini) olib tashlanadi.
  const minArea = Math.round(CELL_PX_PER_MM * CELL_PX_PER_MM * 0.12);
  let ink = 0;
  for (const component of components(mask, width, height, true)) {
    if (component.area < minArea) {
      for (const at of component.pixels ?? []) mask[at] = 0;
    } else {
      ink += component.area;
    }
  }
  return { width, height, mask, ink };
}

/* ------------------------------------------------------------------ */
/* Konturlar                                                           */
/* ------------------------------------------------------------------ */

/**
 * Niqob chegarasini yopiq konturlarga aylantiradi (piksel qirralari bo'ylab).
 * Har bir qirra «siyoh o'ng tomonda» yo'nalishida olinadi — shu sababli tashqi
 * kontur va teshiklar (o, a, b dagi) avtomatik qarama-qarshi yo'nalishda bo'ladi.
 */
export function traceContours(mask: Uint8Array, width: number, height: number): Point[][] {
  const inside = (x: number, y: number) => x >= 0 && y >= 0 && x < width && y < height && mask[y * width + x] === 1;
  const key = (x: number, y: number) => y * (width + 1) + x;
  const edges = new Map<number, { to: Point; used: boolean }[]>();
  const add = (fx: number, fy: number, tx: number, ty: number) => {
    const k = key(fx, fy);
    const list = edges.get(k) ?? [];
    list.push({ to: { x: tx, y: ty }, used: false });
    edges.set(k, list);
  };
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      if (!inside(x, y)) continue;
      if (!inside(x, y - 1)) add(x, y, x + 1, y);
      if (!inside(x + 1, y)) add(x + 1, y, x + 1, y + 1);
      if (!inside(x, y + 1)) add(x + 1, y + 1, x, y + 1);
      if (!inside(x - 1, y)) add(x, y + 1, x, y);
    }
  }

  const contours: Point[][] = [];
  for (const [startKey, list] of edges) {
    for (const first of list) {
      if (first.used) continue;
      const startX = startKey % (width + 1);
      const startY = (startKey - startX) / (width + 1);
      const contour: Point[] = [{ x: startX, y: startY }];
      first.used = true;
      let prev = { x: startX, y: startY };
      let current = first.to;
      for (let guard = 0; guard < 1_000_000; guard += 1) {
        if (current.x === startX && current.y === startY) break;
        contour.push(current);
        const options = (edges.get(key(current.x, current.y)) ?? []).filter((edge) => !edge.used);
        if (options.length === 0) break;
        // Diagonal tegib turgan piksellarda o'ngga burilish tanlanadi — har
        // bir siyoh bo'lagi alohida kontur bo'lib qoladi.
        let chosen = options[0];
        if (options.length > 1) {
          const dx = current.x - prev.x;
          const dy = current.y - prev.y;
          const right = { x: -dy, y: dx };
          chosen = options.find((edge) => edge.to.x - current.x === right.x && edge.to.y - current.y === right.y) ?? options[0];
        }
        chosen.used = true;
        prev = current;
        current = chosen.to;
      }
      if (contour.length >= 4) contours.push(contour);
    }
  }
  return contours;
}

/** Chaikin silliqlash (zinapoyali piksel qirralarini egri chiziqqa aylantiradi). */
export function chaikin(points: Point[], rounds: number): Point[] {
  let current = points;
  for (let round = 0; round < rounds; round += 1) {
    const next: Point[] = [];
    for (let i = 0; i < current.length; i += 1) {
      const a = current[i];
      const b = current[(i + 1) % current.length];
      next.push({ x: a.x * 0.75 + b.x * 0.25, y: a.y * 0.75 + b.y * 0.25 });
      next.push({ x: a.x * 0.25 + b.x * 0.75, y: a.y * 0.25 + b.y * 0.75 });
    }
    current = next;
  }
  return current;
}

/** Ramer–Douglas–Peucker soddalashtirish (yopiq kontur uchun). */
export function simplify(points: Point[], epsilon: number): Point[] {
  if (points.length < 8) return points;
  const rdp = (list: Point[]): Point[] => {
    if (list.length < 3) return list;
    const first = list[0];
    const last = list[list.length - 1];
    const dx = last.x - first.x;
    const dy = last.y - first.y;
    const length = Math.hypot(dx, dy) || 1;
    let worst = 0;
    let index = 0;
    for (let i = 1; i < list.length - 1; i += 1) {
      const distance = Math.abs(dy * list[i].x - dx * list[i].y + last.x * first.y - last.y * first.x) / length;
      if (distance > worst) {
        worst = distance;
        index = i;
      }
    }
    if (worst <= epsilon) return [first, last];
    const left = rdp(list.slice(0, index + 1));
    const right = rdp(list.slice(index));
    return [...left.slice(0, -1), ...right];
  };
  const half = Math.floor(points.length / 2);
  const a = rdp(points.slice(0, half + 1));
  const b = rdp([...points.slice(half), points[0]]);
  return [...a.slice(0, -1), ...b.slice(0, -1)];
}

/* ------------------------------------------------------------------ */
/* Shrift yig'ish                                                       */
/* ------------------------------------------------------------------ */

export interface ExtractedGlyph {
  char: string;
  /** Konturlar shrift birligida (y yuqoriga, asosiy chiziq = 0). */
  contours: Point[][];
  advance: number;
}

export interface ExtractReport {
  glyphs: ExtractedGlyph[];
  /** Bo'sh qolgan (yozilmagan yoki o'qilmagan) kataklar. */
  missing: string[];
}

/** Bitta katakni shrift belgisiga aylantiradi (bo'sh bo'lsa `null`). */
function glyphFromCell(cell: TemplateCell, ink: CellInk): ExtractedGlyph | null {
  // Bo'sh katak: siyoh 1 mm² dan kam.
  if (ink.ink < CELL_PX_PER_MM * CELL_PX_PER_MM) return null;

  const raw = traceContours(ink.mask, ink.width, ink.height);
  if (raw.length === 0) return null;

  let minX = Infinity;
  let maxX = -Infinity;
  for (const contour of raw) {
    for (const point of contour) {
      if (point.x < minX) minX = point.x;
      if (point.x > maxX) maxX = point.x;
    }
  }

  const toUnits = (point: Point): Point => ({
    x: Math.round(((point.x - minX) / CELL_PX_PER_MM) * UNITS_PER_MM + SIDE_BEARING),
    // Katak px → mm; asosiy chiziqdan yuqoriga musbat.
    y: Math.round((GUIDE_MM.baseline - point.y / CELL_PX_PER_MM) * UNITS_PER_MM),
  });

  const contours = raw
    .map((contour) => simplify(chaikin(contour, 2), 0.45))
    .filter((contour) => contour.length >= 3)
    // y o'qi teskari bo'lgani uchun yo'nalish ham teskari olinadi (TrueType:
    // tashqi kontur soat mili bo'yicha, teshiklar — qarshi).
    .map((contour) => contour.map(toUnits).reverse());

  const width = ((maxX - minX) / CELL_PX_PER_MM) * UNITS_PER_MM;
  return { char: cell.char, contours, advance: Math.round(width + SIDE_BEARING * 2) };
}

/** Surat(lar)dan harflarni qirqib oladi (birinchi topilgan harf olinadi). */
export function extractGlyphs(images: SampleImage[]): ExtractReport {
  const found = new Map<string, ExtractedGlyph>();
  const cells = templateCells();
  for (const image of images) {
    const gray = toGray(image);
    const markers = findMarkers(gray);
    if (!markers) throw new Error("Varaqning burchakdagi to'rtta qora kvadrati topilmadi — varaqni to'liq suratga oling.");
    const h = homography(markerCenters(), markers);
    for (const cell of cells) {
      if (found.has(cell.char)) continue;
      const glyph = glyphFromCell(cell, cellInk(gray, h, cell));
      if (glyph) found.set(cell.char, glyph);
    }
  }
  return {
    glyphs: cells.map((cell) => found.get(cell.char)).filter((glyph): glyph is ExtractedGlyph => Boolean(glyph)),
    missing: cells.filter((cell) => !found.has(cell.char)).map((cell) => cell.char),
  };
}

/** Harflardan `.ttf` shrift yig'adi. */
export function buildFont(glyphs: ExtractedGlyph[], familyName: string): Uint8Array {
  const notdef = new opentype.Glyph({ name: ".notdef", advanceWidth: 500, path: new opentype.Path() });
  const space = new opentype.Glyph({
    name: "space",
    unicode: 32,
    // So'zlar orasi — qo'lda yozilgandagidek keng: kichik harf (x) balandligidan
    // biroz katta (~5 mm).
    advanceWidth: Math.round((GUIDE_MM.baseline - GUIDE_MM.xHeight) * UNITS_PER_MM * 1.15),
    path: new opentype.Path(),
  });
  const list = [notdef, space];
  for (const glyph of glyphs) {
    const path = new opentype.Path();
    for (const contour of glyph.contours) {
      contour.forEach((point, index) => (index === 0 ? path.moveTo(point.x, point.y) : path.lineTo(point.x, point.y)));
      path.close();
    }
    const code = glyph.char.codePointAt(0) ?? 0;
    const codes = glyph.char === "ʻ" ? APOSTROPHE_CODES : [code];
    list.push(
      new opentype.Glyph({
        name: `uni${code.toString(16).toUpperCase().padStart(4, "0")}`,
        unicode: codes[0],
        unicodes: codes,
        advanceWidth: glyph.advance,
        path,
      }),
    );
  }
  const font = new opentype.Font({
    familyName,
    styleName: "Regular",
    unitsPerEm: 1000,
    ascender: 900,
    descender: -320,
    glyphs: list,
  });
  return new Uint8Array(font.toArrayBuffer());
}
