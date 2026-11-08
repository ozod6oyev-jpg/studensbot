/**
 * Ulangan (yozma) qo'lyozma: so'z ichidagi harflarni bir-biriga ulash.
 *
 * Qo'lyozma namunasidan yasalgan shriftlarda (`handcopy/build.ts`) har bir
 * harfning bir nechta varianti bor — alifbodagi alohida shakl va so'zlardan
 * olingan «dumli» shakllar. Ulanish ma'lumoti belgi nomida saqlanadi:
 *   hc_<harf kodi>_<tartib>_<bayroqlar>_<exit x>_<exit y>_<entry x>_<entry y>_p<oldingi>_n<keyingi>
 *
 * Bu modul:
 *   1. shriftdan variantlar jadvalini o'qiydi (`handIndex`);
 *   2. so'zdagi har harf uchun eng mos variantni tanlaydi (so'z boshi/oxiri,
 *      qo'shni harflar);
 *   3. harflarni qalam chiqqan va kirgan nuqtalari bo'yicha joylashtiradi va
 *      ular orasiga silliq ulovchi chiziq qo'yadi (`layoutJoinedWord`).
 */
import { glyphContours, type HandwritingFont } from "./font";
import type { Contour } from "./types";

type Point = { x: number; y: number };

export interface HandGlyph {
  /** Variantning PUA kod nuqtasidagi belgisi (chizish uchun). */
  key: string;
  char: string;
  source: "alphabet" | "word";
  initial: boolean;
  final: boolean;
  prev?: string;
  next?: string;
  /** Em birligida, y pastga musbat (glyphContours bilan bir xil). */
  exit: Point | null;
  entry: Point | null;
  /** Em birligida asosiy chiziqdagi kenglik. */
  advance: number;
  /** Siyohning chap va o'ng chegarasi (em). */
  minX: number;
  maxX: number;
}

export interface HandIndex {
  glyphs: Map<string, HandGlyph[]>;
  /** Qalam qalinligi (em). */
  stroke: number;
}

const indexCache = new WeakMap<HandwritingFont, HandIndex | null>();

function decode(value: string): number | null {
  if (value === "na") return null;
  return value.startsWith("m") ? -Number(value.slice(1)) : Number(value);
}

function bounds(contours: Contour[] | null): { minX: number; maxX: number } {
  let minX = Infinity;
  let maxX = -Infinity;
  for (const contour of contours ?? []) for (const p of contour) {
    if (p.x < minX) minX = p.x;
    if (p.x > maxX) maxX = p.x;
  }
  return Number.isFinite(minX) ? { minX, maxX } : { minX: 0, maxX: 0 };
}

/**
 * Alifbo variantida ulanish nuqtalari yo'q (harf alohida yozilgan) — ularni
 * shakldan taxmin qilamiz: chiqish — o'ng va pastroq nuqta, kirish — chap va
 * pastroq nuqta (qo'l yozuvida ulovchi shtrix odatda pastdan o'tadi).
 */
function guessJoins(contours: Contour[] | null): { entry: Point | null; exit: Point | null } {
  let entry: Point | null = null;
  let exit: Point | null = null;
  let entryScore = Infinity;
  let exitScore = -Infinity;
  for (const contour of contours ?? []) for (const p of contour) {
    const low = p.y; // y pastga musbat
    const e = p.x - low * 0.45;
    const x = p.x + low * 0.45;
    if (e < entryScore) {
      entryScore = e;
      entry = p;
    }
    if (x > exitScore) {
      exitScore = x;
      exit = p;
    }
  }
  return { entry, exit };
}

/** Qalam qalinligi: belgilarning yuzasi / perimetri (taxminiy). */
function strokeOf(font: HandwritingFont, keys: string[]): number {
  const samples: number[] = [];
  for (const key of keys.slice(0, 40)) {
    const contours = glyphContours(font, key);
    if (!contours) continue;
    let area = 0;
    let perimeter = 0;
    for (const contour of contours) {
      let a = 0;
      for (let i = 0; i < contour.length; i += 1) {
        const p = contour[i];
        const q = contour[(i + 1) % contour.length];
        a += p.x * q.y - q.x * p.y;
        perimeter += Math.hypot(q.x - p.x, q.y - p.y);
      }
      area += a / 2;
    }
    if (perimeter > 0) samples.push((2 * Math.abs(area)) / perimeter);
  }
  samples.sort((a, b) => a - b);
  return Math.min(0.09, Math.max(0.018, samples[Math.floor(samples.length / 2)] ?? 0.04));
}

/** Shrift qo'lyozma namunasidan yasalganmi — bo'lsa variantlar jadvali. */
export function handIndex(font: HandwritingFont): HandIndex | null {
  if (indexCache.has(font)) return indexCache.get(font) ?? null;
  const glyphs = new Map<string, HandGlyph[]>();
  const keys: string[] = [];
  const set = font.font.glyphs;
  for (let i = 0; i < set.length; i += 1) {
    const glyph = set.get(i);
    const name = glyph.name ?? "";
    if (!name.startsWith("hc_")) continue;
    const parts = name.split("_");
    if (parts.length < 10) continue;
    const char = String.fromCodePoint(Number.parseInt(parts[1], 16));
    const unicodes = (glyph as unknown as { unicodes?: number[] }).unicodes ?? (glyph.unicode ? [glyph.unicode] : []);
    const pua = unicodes.find((code) => code >= 0xe000 && code <= 0xf8ff);
    if (pua === undefined) continue;
    const key = String.fromCodePoint(pua);
    const flags = parts[3];
    const upem = font.upem;
    const point = (x: string, y: string): Point | null => {
      const px = decode(x);
      const py = decode(y);
      // Nomda y yuqoriga musbat — dvigatelda pastga musbat.
      return px === null || py === null ? null : { x: px / upem, y: -py / upem };
    };
    const contours = glyphContours(font, key);
    const box = bounds(contours);
    let entry = point(parts[6], parts[7]);
    let exit = point(parts[4], parts[5]);
    const source = flags.startsWith("w") ? "word" : "alphabet";
    if (source === "alphabet") {
      const guessed = guessJoins(contours);
      entry = guessed.entry;
      exit = guessed.exit;
    }
    const prev = parts[8].slice(1);
    const next = parts[9].slice(1);
    const info: HandGlyph = {
      key,
      char,
      source,
      initial: flags.includes("i"),
      final: flags.includes("f"),
      prev: prev ? String.fromCodePoint(Number.parseInt(prev, 16)) : undefined,
      next: next ? String.fromCodePoint(Number.parseInt(next, 16)) : undefined,
      exit,
      entry,
      advance: (glyph.advanceWidth ?? 500) / upem,
      minX: box.minX,
      maxX: box.maxX,
    };
    const list = glyphs.get(char) ?? [];
    list.push(info);
    glyphs.set(char, list);
    keys.push(key);
  }
  const result = glyphs.size > 0 ? { glyphs, stroke: strokeOf(font, keys) } : null;
  indexCache.set(font, result);
  return result;
}

/** Oddiy deterministik xesh (bir xil so'z har safar bir xil yoziladi). */
function hash(text: string, salt: number): number {
  let h = 2166136261 ^ salt;
  for (let i = 0; i < text.length; i += 1) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0) / 4294967295;
}

/** So'zdagi harf uchun eng mos variant. */
function pickVariant(index: HandIndex, word: string, chars: string[], k: number): HandGlyph | null {
  const list = index.glyphs.get(chars[k]);
  if (!list || list.length === 0) return null;
  const first = k === 0;
  const last = k === chars.length - 1;
  let best: HandGlyph | null = null;
  let bestScore = -Infinity;
  list.forEach((variant, n) => {
    let score = variant.source === "word" ? 3 : 0;
    if (variant.source === "word") {
      if (variant.initial === first) score += 2;
      if (variant.final === last) score += 2;
      if (!first && !variant.entry) score -= 1.5;
      if (!last && !variant.exit) score -= 1.5;
      if (variant.prev && variant.prev === chars[k - 1]) score += 1;
      if (variant.next && variant.next === chars[k + 1]) score += 1;
    }
    // Bir xil harf so'z ichida takrorlansa — turli variantlar (tabiiyroq).
    score += hash(word, k * 31 + n) * 0.9;
    if (score > bestScore) {
      bestScore = score;
      best = variant;
    }
  });
  return best;
}

/** O'zbekcha oʻ/gʻ: «o» + tutuq → yoyli «ŏ» (qo'lyozmada shunday yoziladi). */
const APOSTROPHE = /[ʻʼ'’‘`]/;
export function uzbekLigatures(word: string, index: HandIndex): string[] {
  const chars = [...word];
  const out: string[] = [];
  for (let i = 0; i < chars.length; i += 1) {
    const ch = chars[i];
    const next = chars[i + 1];
    if (next && APOSTROPHE.test(next)) {
      if ((ch === "o" || ch === "O") && index.glyphs.has("ŏ") && ch === "o") {
        out.push("ŏ");
        i += 1;
        continue;
      }
      if (ch === "g" && index.glyphs.has("ğ")) {
        out.push("ğ");
        i += 1;
        continue;
      }
    }
    out.push(ch);
  }
  return out;
}

export interface JoinedItem {
  /** Chiziladigan belgi (variantning PUA belgisi yoki oddiy belgi). */
  ch: string;
  /** So'z boshidan piksel. */
  x: number;
}

export interface JoinedWord {
  items: JoinedItem[];
  /** Ulovchi chiziqlar — so'z boshiga (x) va asosiy chiziqqa (y) nisbatan piksel. */
  connectors: Contour[];
  width: number;
}

/** Ulovchi shtrix: P dan Q gacha silliq egri chiziq (qalam qalinligida). */
function connector(p: Point, q: Point, width: number): Contour {
  const d = Math.max(q.x - p.x, width * 1.5);
  const c1 = { x: p.x + d * 0.45, y: p.y };
  const c2 = { x: q.x - d * 0.45, y: q.y };
  const steps = 14;
  const points: Point[] = [];
  for (let i = 0; i <= steps; i += 1) {
    const t = i / steps;
    const u = 1 - t;
    points.push({
      x: u * u * u * p.x + 3 * u * u * t * c1.x + 3 * u * t * t * c2.x + t * t * t * q.x,
      y: u * u * u * p.y + 3 * u * u * t * c1.y + 3 * u * t * t * c2.y + t * t * t * q.y,
    });
  }
  // Chiziq atrofida qalinlikdagi kontur (uchlari biroz ingichkalashadi).
  const left: Point[] = [];
  const right: Point[] = [];
  for (let i = 0; i < points.length; i += 1) {
    const a = points[Math.max(0, i - 1)];
    const b = points[Math.min(points.length - 1, i + 1)];
    const len = Math.hypot(b.x - a.x, b.y - a.y) || 1;
    const nx = -(b.y - a.y) / len;
    const ny = (b.x - a.x) / len;
    const taper = 0.75 + 0.25 * Math.sin((Math.PI * i) / steps);
    const half = (width / 2) * taper;
    left.push({ x: points[i].x + nx * half, y: points[i].y + ny * half });
    right.push({ x: points[i].x - nx * half, y: points[i].y - ny * half });
  }
  return [...left, ...right.reverse()];
}

/**
 * So'zni ulangan holda joylashtiradi. `sizeX` — em → piksel (gorizontal,
 * shaxsiy uslub cho'zilishi bilan), `sizeY` — em → piksel (vertikal).
 * Varianti yo'q belgilar (bosh harf, raqam) `fallbackAdvance` bilan oddiy
 * joylashtiriladi va ulanish zanjirini uzadi.
 */
export function layoutJoinedWord(
  word: string,
  index: HandIndex,
  sizeX: number,
  sizeY: number,
  fallbackAdvance: (ch: string) => number,
): JoinedWord {
  const chars = uzbekLigatures(word, index);
  const items: JoinedItem[] = [];
  const connectors: Contour[] = [];
  const stroke = index.stroke * sizeY;
  let cursor = 0;
  let right = 0;
  let prev: { glyph: HandGlyph; x: number } | null = null;

  // Zanjir: ketma-ket variantli harflar.
  const runStart = (k: number) => k === 0 || !index.glyphs.has(chars[k - 1]);
  const runEnd = (k: number) => k === chars.length - 1 || !index.glyphs.has(chars[k + 1]);

  for (let k = 0; k < chars.length; k += 1) {
    const ch = chars[k];
    if (!index.glyphs.has(ch)) {
      // Varianti yo'q belgi — oddiy joylashuv, zanjir uziladi.
      const x = Math.max(cursor, right + sizeX * 0.04);
      items.push({ ch, x });
      cursor = x + fallbackAdvance(ch);
      right = cursor;
      prev = null;
      continue;
    }
    // Zanjir ichidagi o'rni bo'yicha variant tanlanadi.
    let from = k;
    while (!runStart(from)) from -= 1;
    let to = k;
    while (!runEnd(to)) to += 1;
    const run = chars.slice(from, to + 1);
    const glyph = pickVariant(index, word, run, k - from) as HandGlyph;

    let x: number;
    if (prev && prev.glyph.exit && glyph.entry) {
      // Qalam chiqqan nuqtadan keyingi harf kirgan nuqtagacha — ozgina oraliq
      // bilan; oraliq ulovchi chiziq bilan to'ldiriladi.
      const gap = sizeX * 0.035;
      const exitX = prev.x + prev.glyph.exit.x * sizeX;
      x = exitX + gap - glyph.entry.x * sizeX;
      // Harflar bir-birining ustiga chiqib ketmasin.
      x = Math.max(x, prev.x + prev.glyph.maxX * sizeX - sizeX * 0.12 - glyph.minX * sizeX);
      const p = { x: exitX, y: prev.glyph.exit.y * sizeY };
      const q = { x: x + glyph.entry.x * sizeX, y: glyph.entry.y * sizeY };
      connectors.push(connector(p, q, stroke));
    } else if (prev) {
      x = prev.x + Math.max(prev.glyph.advance, prev.glyph.maxX) * sizeX + sizeX * 0.04 - glyph.minX * sizeX;
    } else {
      x = Math.max(cursor, right) - glyph.minX * sizeX + (items.length > 0 ? sizeX * 0.04 : 0);
    }
    items.push({ ch: glyph.key, x });
    prev = { glyph, x };
    right = Math.max(right, x + Math.max(glyph.maxX, glyph.advance) * sizeX);
    cursor = right;
  }
  return { items, connectors, width: right };
}
