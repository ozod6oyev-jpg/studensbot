/**
 * Ulangan (yozma) so'zni harflarga bo'lish.
 *
 * So'z matni ma'lum (foydalanuvchi qaysi so'zni yozganini aytgan), shuning
 * uchun vazifa — `n` harf uchun `n − 1` ta kesish nuqtasini topish.
 * Ulangan yozuvda harflar orasida qalam bitta ingichka **ulovchi** shtrix
 * bilan o'tadi: o'sha joyda ustundagi siyoh eng kam. Kesimlar dinamik
 * dasturlash bilan tanlanadi:
 *   narx = Σ (kesimdagi siyoh) + λ · Σ (bo'lak kengligi − kutilgan kenglik)²,
 * kutilgan kenglik — alifbodagi o'sha harfning nisbiy kengligi.
 *
 * Yozuv qiya bo'lgani uchun kesim tik emas, qiyalik bo'yicha olinadi:
 * piksel (x, y) kesimga nisbatan x' = x + (baseline − y)·tan(qiyalik) bo'yicha
 * o'lchanadi.
 */
import type { Blob } from "./segment";

export interface WordPixels {
  /** Siyoh piksellari (to'liq rasm koordinatalari). */
  xs: Int32Array;
  ys: Int32Array;
  baseline: number;
}

export interface LetterPiece {
  char: string;
  /** Shu harfga tegishli piksellar indekslari (`WordPixels` dagi). */
  indices: number[];
  /** Chap va o'ng kesim (qiya koordinatada). */
  left: number;
  right: number;
}

/** So'z bo'laklaridan piksellar ro'yxati. */
export function wordPixels(blobs: Blob[], width: number, baseline: number): WordPixels {
  const total = blobs.reduce((sum, blob) => sum + blob.pixels.length, 0);
  const xs = new Int32Array(total);
  const ys = new Int32Array(total);
  let k = 0;
  for (const blob of blobs) {
    for (const at of blob.pixels) {
      const x = at % width;
      xs[k] = x;
      ys[k] = (at - x) / width;
      k += 1;
    }
  }
  return { xs, ys, baseline };
}

/**
 * Yozuv qiyaligini baholaydi (radian, o'ngga qiya — musbat): turli burchaklar
 * ichida qiya proyeksiyasi eng «keskin» (tik shtrixlar ustma-ust tushadigan)
 * burchak tanlanadi.
 */
export function estimateSlant(words: WordPixels[]): number {
  let best = 0;
  let bestScore = -Infinity;
  for (let deg = -10; deg <= 40; deg += 2) {
    const t = Math.tan((deg * Math.PI) / 180);
    let score = 0;
    for (const word of words) {
      const counts = new Map<number, number>();
      for (let i = 0; i < word.xs.length; i += 1) {
        const column = Math.round(word.xs[i] + (word.baseline - word.ys[i]) * t);
        counts.set(column, (counts.get(column) ?? 0) + 1);
      }
      for (const value of counts.values()) score += value * value;
    }
    if (score > bestScore) {
      bestScore = score;
      best = deg;
    }
  }
  return (best * Math.PI) / 180;
}

/** So'zni harflarga bo'ladi. `widths` — har harfning kutilgan nisbiy kengligi. */
export function splitWord(
  word: WordPixels,
  letters: string[],
  widths: number[],
  slant: number,
  pen: number,
): LetterPiece[] {
  const t = Math.tan(slant);
  const n = word.xs.length;
  const sx = new Float32Array(n);
  let min = Infinity;
  let max = -Infinity;
  for (let i = 0; i < n; i += 1) {
    sx[i] = word.xs[i] + (word.baseline - word.ys[i]) * t;
    if (sx[i] < min) min = sx[i];
    if (sx[i] > max) max = sx[i];
  }
  const start = Math.floor(min);
  const columns = Math.ceil(max) - start + 1;
  const profile = new Float32Array(columns);
  for (let i = 0; i < n; i += 1) profile[Math.round(sx[i]) - start] += 1;
  // Silliqlangan siyoh profili (ruchka qalinligiga normallangan).
  const smooth = new Float32Array(columns);
  const r = Math.max(1, Math.round(pen * 0.35));
  for (let c = 0; c < columns; c += 1) {
    let sum = 0;
    let count = 0;
    for (let k = Math.max(0, c - r); k <= Math.min(columns - 1, c + r); k += 1) {
      sum += profile[k];
      count += 1;
    }
    smooth[c] = sum / count / Math.max(1, pen);
  }

  const m = letters.length;
  if (m === 1) {
    return [{ char: letters[0], indices: Array.from({ length: n }, (_, i) => i), left: start, right: start + columns }];
  }
  const total = widths.reduce((a, b) => a + b, 0) || 1;
  const expected = widths.map((w) => (w / total) * columns);
  const lambda = 6;

  // dp[k][c] — k-kesim c-ustunda bo'lgandagi eng kam narx.
  const INF = 1e18;
  const dp: Float64Array[] = Array.from({ length: m }, () => new Float64Array(columns + 1).fill(INF));
  const from: Int32Array[] = Array.from({ length: m }, () => new Int32Array(columns + 1).fill(-1));
  dp[0][0] = 0;
  const minWidth = (k: number) => Math.max(2, expected[k] * 0.35);
  for (let k = 1; k < m; k += 1) {
    for (let c = 1; c < columns; c += 1) {
      const cutCost = smooth[c];
      let best = INF;
      let arg = -1;
      for (let p = 0; p < c; p += 1) {
        if (dp[k - 1][p] >= INF) continue;
        const width = c - p;
        if (width < minWidth(k - 1)) continue;
        const deviation = (width - expected[k - 1]) / expected[k - 1];
        const cost = dp[k - 1][p] + cutCost + lambda * deviation * deviation;
        if (cost < best) {
          best = cost;
          arg = p;
        }
      }
      dp[k][c] = best;
      from[k][c] = arg;
    }
  }
  // Oxirgi harf: oxirgi kesimdan so'z oxirigacha.
  let bestEnd = -1;
  let bestCost = INF;
  for (let c = 1; c < columns; c += 1) {
    if (dp[m - 1][c] >= INF) continue;
    const width = columns - c;
    if (width < minWidth(m - 1)) continue;
    const deviation = (width - expected[m - 1]) / expected[m - 1];
    const cost = dp[m - 1][c] + lambda * deviation * deviation;
    if (cost < bestCost) {
      bestCost = cost;
      bestEnd = c;
    }
  }
  const cuts: number[] = [];
  let c = bestEnd;
  for (let k = m - 1; k >= 1; k -= 1) {
    cuts.unshift(c);
    c = from[k][c];
  }
  const bounds = [0, ...cuts, columns];
  const pieces: LetterPiece[] = letters.map((char, k) => ({
    char,
    indices: [],
    left: start + bounds[k],
    right: start + bounds[k + 1],
  }));
  for (let i = 0; i < n; i += 1) {
    const column = Math.round(sx[i]) - start;
    let k = 0;
    while (k < m - 1 && column >= bounds[k + 1]) k += 1;
    pieces[k].indices.push(i);
  }
  return pieces;
}
