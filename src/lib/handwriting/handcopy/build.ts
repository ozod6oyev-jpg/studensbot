/**
 * Qo'lyozma namunasidan **ulangan yozuv shrifti** yasash.
 *
 * Kirish: yo'l-yo'l varaqdagi surat va undagi matn — avval alifbo (harflar
 * alohida yozilgan), keyin so'zlar (harflar ulab yozilgan).
 *
 * Har bir harfning bir nechta varianti saqlanadi:
 *   - alifbodagi alohida shakl (asosiy, Unicode kod nuqtasida);
 *   - so'zlardan kesib olingan «dumli» shakllar — so'z boshida, o'rtasida,
 *     oxirida; qalam qayerdan kirib (entry), qayerdan chiqqani (exit) bilan.
 * Variantlar shaxsiy foydalanish maydonidagi (PUA, U+E000…) kod nuqtalariga
 * joylanadi, ulanish ma'lumoti esa belgi nomida yoziladi:
 *   hc_<harf kodi>_<tartib>_<bayroqlar>_<exit x>_<exit y>_<entry x>_<entry y>_p<oldingi>_n<keyingi>
 * Shu sababli natija oddiy `.ttf`: kutubxona, bot va Studio uni o'zgarishsiz
 * yuklaydi, dvigatel esa nomlardan ulanish qoidalarini o'qib, harflarni ulaydi.
 */
import * as opentype from "opentype.js";
import { glyphContours, type HandwritingFont } from "../font";
import { chaikin, simplify, traceContours } from "../glyph-extract";
import type { SampleImage } from "../sample";
import { prepare, rotateImage, ruleOrientation } from "./prepare";
import { blobs, findRules, groupLines, inkMask, ruleSpacing, ruleY, splitTokens, type Token } from "./segment";
import { estimateSlant, splitWord, wordPixels } from "./word-split";

type Point = { x: number; y: number };

/** Shrift birligida x-balandlik (em = 1000). */
export const HAND_X_HEIGHT = 420;
/** Varaq nomidagi variantlar uchun PUA boshlanishi. */
export const HAND_PUA_START = 0xe000;

/** Pastga tushadigan (dumli) harflar — asosiy chiziqni o'lchashda hisobga olinmaydi. */
const DESCENDERS = new Set([..."gjpqyfğ"]);
/** Kichik (x-balandlikdagi) harflar — x-balandlikni o'lchash uchun. */
const X_LETTERS = new Set([..."acemnorsuvxz"]);

/** Tutuq belgisi yoziladigan kod nuqtalari (ʼ ' ’ ʻ). */
const APOSTROPHES = [0x27, 0x2bc, 0x2019, 0x2bb];

export interface HandSpec {
  /** Alifbo qatorlari: harflar bo'shliq bilan («sh», «ch», «ng» — ikki harfli). */
  alphabet: string[];
  /** So'z qatorlari: so'zlar bo'shliq bilan. */
  words: string[];
}

export interface HandVariant {
  char: string;
  source: "alphabet" | "word";
  /** Qaysi so'zdan olingan (tekshirish va hisobot uchun). */
  from?: string;
  initial: boolean;
  final: boolean;
  prev?: string;
  next?: string;
  /** Konturlar (shrift birligi, y yuqoriga, asosiy chiziq = 0). */
  contours: Point[][];
  /** Kenglik (asosiy chiziqda chap kesimdan o'ng kesimgacha). */
  advance: number;
  entry: Point | null;
  exit: Point | null;
}

export interface HandReport {
  variants: HandVariant[];
  /** Har harf uchun nechta variant topildi. */
  counts: Record<string, number>;
  slantDeg: number;
  xHeightPx: number;
  warnings: string[];
}

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted.length ? sorted[Math.floor(sorted.length / 2)] : 0;
}

/** Shakl «imzosi»: piksellar ramkasi 16×16 to'rga kichraytirilib, silliqlangan. */
const SIG = 16;
function signature(xs: ArrayLike<number>, ys: ArrayLike<number>): Float32Array | null {
  if (xs.length < 8) return null;
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  for (let i = 0; i < xs.length; i += 1) {
    if (xs[i] < minX) minX = xs[i];
    if (xs[i] > maxX) maxX = xs[i];
    if (ys[i] < minY) minY = ys[i];
    if (ys[i] > maxY) maxY = ys[i];
  }
  const w = Math.max(1, maxX - minX + 1);
  const h = Math.max(1, maxY - minY + 1);
  const grid = new Float32Array(SIG * SIG);
  for (let i = 0; i < xs.length; i += 1) {
    const gx = Math.min(SIG - 1, Math.floor(((xs[i] - minX) / w) * SIG));
    const gy = Math.min(SIG - 1, Math.floor(((ys[i] - minY) / h) * SIG));
    grid[gy * SIG + gx] += 1;
  }
  // 3×3 silliqlash (kichik siljishlarga chidamli bo'lsin).
  const out = new Float32Array(SIG * SIG);
  for (let y = 0; y < SIG; y += 1) for (let x = 0; x < SIG; x += 1) {
    let sum = 0;
    for (let dy = -1; dy <= 1; dy += 1) for (let dx = -1; dx <= 1; dx += 1) {
      const nx = x + dx;
      const ny = y + dy;
      if (nx >= 0 && ny >= 0 && nx < SIG && ny < SIG) sum += grid[ny * SIG + nx];
    }
    out[y * SIG + x] = sum;
  }
  let norm = 0;
  for (const v of out) norm += v * v;
  norm = Math.sqrt(norm) || 1;
  for (let i = 0; i < out.length; i += 1) out[i] /= norm;
  return out;
}

function similarity(a: Float32Array | null, b: Float32Array | null): number {
  if (!a || !b) return 0;
  let dot = 0;
  for (let i = 0; i < a.length; i += 1) dot += a[i] * b[i];
  return dot;
}

/** Piksellar to'plamidan konturlar (shrift birligida). */
function contoursFrom(
  xs: ArrayLike<number>,
  ys: ArrayLike<number>,
  toUnits: (x: number, y: number) => Point,
): Point[][] {
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  for (let i = 0; i < xs.length; i += 1) {
    if (xs[i] < minX) minX = xs[i];
    if (xs[i] > maxX) maxX = xs[i];
    if (ys[i] < minY) minY = ys[i];
    if (ys[i] > maxY) maxY = ys[i];
  }
  if (!Number.isFinite(minX)) return [];
  const width = maxX - minX + 1;
  const height = maxY - minY + 1;
  const mask = new Uint8Array(width * height);
  for (let i = 0; i < xs.length; i += 1) mask[(ys[i] - minY) * width + (xs[i] - minX)] = 1;
  return traceContours(mask, width, height)
    .map((contour) => simplify(chaikin(contour, 2), 0.55))
    .filter((contour) => contour.length >= 3)
    .map((contour) => contour.map((p) => toUnits(p.x + minX, p.y + minY)).reverse());
}

/**
 * Suratdan qo'lyozma variantlarini oladi. Surat burilgan bo'lsa o'zi to'g'rilaydi.
 */
export function extractHand(source: SampleImage, spec: HandSpec): HandReport {
  const warnings: string[] = [];
  let image = source;
  let prepared = prepare(image);
  if (ruleOrientation(prepared) === 1) {
    // Chiziqlar tik — surat chorak burilgan. Qaysi tomonga ekanini chegara
    // chizig'i (chapda bo'ladi) yoki siyoh og'irligi bo'yicha tanlash
    // murakkab; amalda telefon surati soat miliga teskari burilgan bo'ladi.
    image = rotateImage(image, 3);
    prepared = prepare(image);
  }
  const rules = findRules(prepared);
  if (rules.length < 3) throw new Error("Varaq chiziqlari topilmadi — yo'l-yo'l varaqni to'liq suratga oling.");
  const mask = inkMask(prepared, 0.45, rules);
  const lines = groupLines(blobs(mask), rules, prepared.width, prepared.height);
  const spacing = ruleSpacing(rules, prepared.width);
  const specLines = [...spec.alphabet, ...spec.words];
  if (lines.length < specLines.length) {
    throw new Error(`Suratda ${lines.length} ta yozuv qatori topildi, ${specLines.length} ta kutilgan edi.`);
  }
  const width = prepared.width;

  // 1. Alifbo tokenlari.
  interface Item {
    label: string;
    token: Token;
    baseline: (x: number) => number;
  }
  const alphabetItems: Item[] = [];
  spec.alphabet.forEach((text, index) => {
    const labels = text.split(/\s+/).filter(Boolean);
    const line = lines[index];
    const tokens = splitTokens(line, labels.length, spacing);
    if (tokens.length !== labels.length) warnings.push(`${index + 1}-alifbo qatorida ${tokens.length}/${labels.length} belgi topildi`);
    // Asosiy chiziq: dumsiz harflar pastki chetining chiziqqa nisbatan medianasi.
    const offsets = tokens
      .map((token, k) => ({ token, label: labels[k] ?? "" }))
      .filter(({ label }) => [...label].every((ch) => !DESCENDERS.has(ch)) && /\p{L}/u.test(label))
      .map(({ token }) => token.maxY - ruleY(line.rule, (token.minX + token.maxX) / 2));
    const offset = median(offsets);
    tokens.forEach((token, k) => {
      if (labels[k]) alphabetItems.push({ label: labels[k], token, baseline: (x) => ruleY(line.rule, x) + offset });
    });
  });

  // x-balandlik (piksel) va em o'lchami.
  const xHeights = alphabetItems
    .filter((item) => X_LETTERS.has(item.label))
    .map((item) => {
      const main = item.token.blobs.reduce((a, b) => (b.area > a.area ? b : a));
      return main.maxY - main.minY;
    });
  const xHeightPx = median(xHeights) || spacing * 0.35;
  const emPx = (xHeightPx / HAND_X_HEIGHT) * 1000;
  const units = (value: number) => Math.round((value / emPx) * 1000);
  const pen = Math.max(2, spacing * 0.07);

  const variants: HandVariant[] = [];
  /** Alifbodagi har harfning shakl imzosi va o'lchamlari (so'z bo'laklarini tekshirish uchun). */
  const reference = new Map<string, { sig: Float32Array | null; top: number; depth: number; width: number; ink: number }>();

  // Alifbo variantlari: asosiy bo'lak va uning ustidagi/ostidagi belgilar (nuqta, yoy).
  for (const item of alphabetItems) {
    const chars = [...item.label];
    if (chars.length !== 1) continue; // «sh», «ch», «ng» — alohida harflardan yig'iladi
    const main = item.token.blobs.reduce((a, b) => (b.area > a.area ? b : a));
    const keep = item.token.blobs.filter(
      (blob) => blob === main || (blob.cx >= main.minX - pen * 2 && blob.cx <= main.maxX + pen * 2 && (blob.maxY < main.minY + (main.maxY - main.minY) * 0.5 || blob.minY > main.maxY - pen)),
    );
    const xs: number[] = [];
    const ys: number[] = [];
    for (const blob of keep) for (const at of blob.pixels) {
      const x = at % width;
      xs.push(x);
      ys.push((at - x) / width);
    }
    const left = Math.min(...xs);
    const right = Math.max(...xs);
    const base = item.baseline((left + right) / 2);
    reference.set(chars[0], {
      sig: signature(xs, ys),
      top: base - Math.min(...ys),
      depth: Math.max(0, Math.max(...ys) - base),
      width: right - left + 1,
      ink: xs.length,
    });
    const toUnits = (x: number, y: number) => ({ x: units(x - left) + 30, y: units(base - y) });
    const contours = contoursFrom(xs, ys, toUnits);
    if (contours.length === 0) continue;
    variants.push({
      char: chars[0],
      source: "alphabet",
      initial: true,
      final: true,
      contours,
      advance: units(right - left) + 60,
      entry: null,
      exit: null,
    });
  }

  // 2. So'zlar: qiyalik va harflarga bo'lish.
  const alphabetWidth = new Map<string, number>();
  for (const item of alphabetItems) if ([...item.label].length === 1) alphabetWidth.set(item.label, item.token.maxX - item.token.minX);
  interface WordItem {
    label: string;
    token: Token;
    baseline: number;
  }
  const wordItems: WordItem[] = [];
  spec.words.forEach((text, index) => {
    const labels = text.split(/\s+/).filter(Boolean);
    const line = lines[spec.alphabet.length + index];
    const tokens = splitTokens(line, labels.length, spacing);
    if (tokens.length !== labels.length) warnings.push(`${index + 1}-so'z qatorida ${tokens.length}/${labels.length} so'z topildi`);
    tokens.forEach((token, k) => {
      if (labels[k]) wordItems.push({ label: labels[k], token, baseline: ruleY(line.rule, (token.minX + token.maxX) / 2) });
    });
  });
  const rejected: string[] = [];
  const slant = estimateSlant(wordItems.map((item) => wordPixels(item.token.blobs, width, item.baseline)));
  const t = Math.tan(slant);

  for (const item of wordItems) {
    const letters = [...item.label.replace(/[^\p{L}.]/gu, "")];
    if (letters.length === 0) continue;
    const pixels = wordPixels(item.token.blobs, width, item.baseline);
    const pieces = splitWord(
      pixels,
      letters,
      letters.map((ch) => alphabetWidth.get(ch) ?? xHeightPx * 0.9),
      slant,
      pen,
    );
    // So'z asosiy chizig'i: dumsiz harflar pastki chetlari medianasi.
    const bottoms: number[] = [];
    for (const piece of pieces) {
      if (DESCENDERS.has(piece.char) || piece.indices.length === 0) continue;
      let bottom = -Infinity;
      for (const i of piece.indices) bottom = Math.max(bottom, pixels.ys[i]);
      bottoms.push(bottom);
    }
    const base = bottoms.length ? median(bottoms) : item.baseline;

    // Kesim xato tushganda bir harf qo'shnisini «yutadi»: qo'shni bo'lak juda
    // kichik (siyohsiz) chiqadi. Bunday bo'lakning qo'shnilari ham ishonchsiz.
    const tiny = pieces.map((piece) => {
      const ref = reference.get(piece.char);
      return ref ? piece.indices.length / ref.ink < 0.45 : piece.indices.length === 0;
    });
    pieces.forEach((piece, k) => {
      if (piece.indices.length === 0) return;
      if ((tiny[k - 1] || tiny[k + 1]) && reference.has(piece.char)) {
        rejected.push(`${item.label}:${piece.char}(qo'shni)`);
        return;
      }
      const xs = piece.indices.map((i) => pixels.xs[i]);
      const ys = piece.indices.map((i) => pixels.ys[i]);
      // Bo'lakni alifbodagi o'sha harf bilan solishtiramiz: kesim noto'g'ri
      // tushgan (chala yoki qo'shni harf aralashgan) bo'lak tashlanadi —
      // aks holda u boshqa so'zlarda ham noto'g'ri harf bo'lib chiqardi.
      const ref = reference.get(piece.char);
      if (ref) {
        // Ulovchi dumlarni chetlab, harfning o'zi solishtiriladi.
        const inner = piece.indices.filter((i) => {
          const sx = pixels.xs[i] + (base - pixels.ys[i]) * t;
          return sx > piece.left + pen * 1.2 && sx < piece.right - pen * 1.2;
        });
        // Tor harflarda (i, l) dumlardan keyin deyarli hech narsa qolmaydi —
        // ularda butun bo'lak solishtiriladi.
        const usable = inner.length >= piece.indices.length * 0.45 ? inner : piece.indices;
        const sig = signature(
          usable.map((i) => pixels.xs[i]),
          usable.map((i) => pixels.ys[i]),
        );
        const score = similarity(sig, ref.sig);
        const top = base - Math.min(...ys);
        const depth = Math.max(0, Math.max(...ys) - base);
        const heightOk = top > ref.top * 0.5 && top < ref.top * 1.9 + pen;
        // Harfning o'zi (dumlarsiz) kengligi va siyoh miqdori alifbodagiga yaqin
        // bo'lishi kerak: chala bo'lak («s» o'rniga chiziqcha) va ikki harf
        // aralashgan bo'lak («l» o'rniga «li») shu yerda ushlanadi.
        let innerMin = Infinity;
        let innerMax = -Infinity;
        for (const i of usable) {
          if (pixels.xs[i] < innerMin) innerMin = pixels.xs[i];
          if (pixels.xs[i] > innerMax) innerMax = pixels.xs[i];
        }
        const widthRatio = (innerMax - innerMin + 1 + (usable === inner ? pen * 2.4 : 0)) / ref.width;
        const inkRatio = piece.indices.length / ref.ink;
        const sizeOk = widthRatio > 0.6 && widthRatio < 1.75 && inkRatio > 0.55 && inkRatio < 2.1;
        // Dum faqat keskin farq qilsa (alifboda bor, bo'lakda yo'q yoki aksincha).
        const depthOk = !(ref.depth > xHeightPx * 0.6 && depth < xHeightPx * 0.25) && !(ref.depth < xHeightPx * 0.2 && depth > xHeightPx * 0.7);
        if (score < 0.64 || !heightOk || !depthOk || !sizeOk) {
          rejected.push(`${item.label}:${piece.char}(${score.toFixed(2)} w${widthRatio.toFixed(2)} i${inkRatio.toFixed(2)})`);
          return;
        }
      }
      // Asosiy chiziqdagi chap kesim — harfning boshlanish nuqtasi.
      const origin = piece.left;
      const toUnits = (x: number, y: number) => ({ x: units(x - origin), y: units(base - y) });
      const contours = contoursFrom(xs, ys, toUnits);
      if (contours.length === 0) return;
      // Kesim chizig'i ustidagi piksellar — ulovchi shtrix shu yerdan o'tadi.
      const crossing = (cut: number): Point | null => {
        let sum = 0;
        let count = 0;
        for (let n = 0; n < xs.length; n += 1) {
          const sx = xs[n] + (base - ys[n]) * t;
          if (Math.abs(sx - cut) <= pen * 0.7) {
            sum += ys[n];
            count += 1;
          }
        }
        if (count < pen * 0.6) return null;
        const y = sum / count;
        return { x: units(cut - origin - (base - y) * t), y: units(base - y) };
      };
      variants.push({
        char: piece.char,
        source: "word",
        from: item.label,
        initial: k === 0,
        final: k === pieces.length - 1,
        prev: pieces[k - 1]?.char,
        next: pieces[k + 1]?.char,
        contours,
        advance: units(piece.right - piece.left),
        entry: k === 0 ? null : crossing(piece.left),
        exit: k === pieces.length - 1 ? null : crossing(piece.right),
      });
    });
  }

  if (rejected.length > 0) warnings.push(`mos kelmagan bo'laklar tashlandi: ${rejected.join(" ")}`);
  const counts: Record<string, number> = {};
  for (const variant of variants) counts[variant.char] = (counts[variant.char] ?? 0) + 1;
  return { variants, counts, slantDeg: (slant * 180) / Math.PI, xHeightPx, warnings };
}

/** Belgi nomidagi son: manfiy — «m» bilan, yo'q — «na». */
function encode(value: number | undefined): string {
  if (value === undefined) return "na";
  return value < 0 ? `m${Math.round(-value)}` : String(Math.round(value));
}

/** Variantlardan `.ttf` yig'adi. */
export function buildHandFont(report: HandReport, familyName: string): Uint8Array {
  const glyphs: opentype.Glyph[] = [
    new opentype.Glyph({ name: ".notdef", advanceWidth: 500, path: new opentype.Path() }),
    new opentype.Glyph({ name: "space", unicode: 32, advanceWidth: Math.round(HAND_X_HEIGHT * 0.9), path: new opentype.Path() }),
  ];
  let pua = HAND_PUA_START;
  const baseAssigned = new Set<string>();
  // Alifbo variantlari birinchi — asosiy kod nuqtasi ularniki.
  const ordered = [...report.variants].sort((a, b) => Number(b.source === "alphabet") - Number(a.source === "alphabet"));
  ordered.forEach((variant, index) => {
    const path = new opentype.Path();
    for (const contour of variant.contours) {
      contour.forEach((p, i) => (i === 0 ? path.moveTo(p.x, p.y) : path.lineTo(p.x, p.y)));
      path.close();
    }
    const code = variant.char.codePointAt(0) ?? 0;
    const unicodes = [pua];
    pua += 1;
    if (!baseAssigned.has(variant.char)) {
      baseAssigned.add(variant.char);
      unicodes.unshift(...(variant.char === "ʼ" ? APOSTROPHES : [code]));
    }
    const flags = `${variant.source === "word" ? "w" : "a"}${variant.initial ? "i" : ""}${variant.final ? "f" : ""}`;
    const name = [
      "hc",
      code.toString(16),
      String(index),
      flags,
      encode(variant.exit?.x),
      encode(variant.exit?.y),
      encode(variant.entry?.x),
      encode(variant.entry?.y),
      `p${variant.prev ? (variant.prev.codePointAt(0) ?? 0).toString(16) : ""}`,
      `n${variant.next ? (variant.next.codePointAt(0) ?? 0).toString(16) : ""}`,
    ].join("_");
    glyphs.push(new opentype.Glyph({ name, unicode: unicodes[0], unicodes, advanceWidth: Math.max(60, variant.advance), path }));
  });
  const font = new opentype.Font({
    familyName,
    styleName: "Regular",
    unitsPerEm: 1000,
    ascender: 950,
    descender: -400,
    glyphs,
  });
  return new Uint8Array(font.toArrayBuffer());
}

/**
 * Namunada yozilmagan belgilarni (bosh harflar, raqamlar, tinish belgilari)
 * boshqa yozma shriftdan («donor», masalan Marck Script — maktab yozma harflari
 * uslubi) qo'shadi. Belgilar namunadagi x-balandlikka moslab o'lchanadi:
 * shunda bosh harf kichik harflar yonida o'z o'lchamida turadi va (alifbo
 * varianti sifatida) keyingi harfga ulanadi.
 */
export function addDonorGlyphs(report: HandReport, donor: HandwritingFont, chars: string[]): string[] {
  const have = new Set(report.variants.map((variant) => variant.char));
  const xTop = (() => {
    const contours = glyphContours(donor, "x");
    let top = 0;
    for (const contour of contours ?? []) for (const p of contour) top = Math.min(top, p.y);
    return -top || 0.4;
  })();
  const scale = (HAND_X_HEIGHT / 1000) / xTop;
  const added: string[] = [];
  for (const ch of chars) {
    if (have.has(ch)) continue;
    const contours = glyphContours(donor, ch);
    if (!contours) continue;
    let minX = Infinity;
    let maxX = -Infinity;
    for (const contour of contours) for (const p of contour) {
      if (p.x < minX) minX = p.x;
      if (p.x > maxX) maxX = p.x;
    }
    // Em (y pastga) → shrift birligi (y yuqoriga), chap chetda 30 birlik.
    const toUnits = (p: Point): Point => ({
      x: Math.round((p.x - minX) * 1000 * scale) + 30,
      y: Math.round(-p.y * 1000 * scale),
    });
    report.variants.push({
      char: ch,
      source: "alphabet",
      from: "donor",
      initial: true,
      final: true,
      contours: contours.map((contour) => contour.map(toUnits)),
      advance: Math.round((maxX - minX) * 1000 * scale) + 60,
      entry: null,
      exit: null,
    });
    report.counts[ch] = 1;
    added.push(ch);
  }
  return added;
}
