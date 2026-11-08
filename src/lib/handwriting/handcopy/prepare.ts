/**
 * Qo'lyozma suratini tahlilga tayyorlash: fonni tekislash, siyohni ajratish,
 * yo'l-yo'l daftar chiziqlarini topish va suratni to'g'ri holatga burish.
 *
 * Haqiqiy surat «toza» bo'lmaydi: soya tushadi, yorug'lik notekis, varaqning
 * o'z chiziqlari (ko'k), chegara chizig'i (qizil) bor, surat 90° burilgan
 * bo'lishi mumkin. Shu sababli har bir piksel o'z atrofidagi **fonga
 * nisbatan** baholanadi (rang kanallari alohida): qog'oz → (1, 1, 1), siyoh
 * esa qaysi rangda bo'lmasin fondan ajralib turadi.
 */
import type { SampleImage } from "../sample";

export interface Plane {
  width: number;
  height: number;
  data: Float32Array;
}

export interface Prepared {
  width: number;
  height: number;
  /** Siyoh ehtimoli 0..1 (1 — aniq siyoh). */
  ink: Float32Array;
  /** Varaq chiziqlari (ko'k) ehtimoli 0..1. */
  rule: Float32Array;
  /** Fonga nisbatan tekislangan rang (0..1, qog'oz ≈ 1). */
  r: Float32Array;
  g: Float32Array;
  b: Float32Array;
}

/** Kanalni ajratib oladi. */
function channel(image: SampleImage, offset: number): Plane {
  const data = new Float32Array(image.width * image.height);
  for (let i = 0, p = offset; i < data.length; i += 1, p += 4) data[i] = image.data[p];
  return { width: image.width, height: image.height, data };
}

/** Butun songa kichraytirish (o'rtacha). */
function shrink(plane: Plane, factor: number): Plane {
  const width = Math.max(1, Math.floor(plane.width / factor));
  const height = Math.max(1, Math.floor(plane.height / factor));
  const data = new Float32Array(width * height);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      let sum = 0;
      for (let dy = 0; dy < factor; dy += 1) {
        const row = (y * factor + dy) * plane.width + x * factor;
        for (let dx = 0; dx < factor; dx += 1) sum += plane.data[row + dx];
      }
      data[y * width + x] = sum / (factor * factor);
    }
  }
  return { width, height, data };
}

/** Kvadrat oynada maksimum (siyoh va chiziqlarni «o'chirib», qog'oz yorug'ligini oladi). */
function maxFilter(plane: Plane, radius: number): Plane {
  const { width, height } = plane;
  const tmp = new Float32Array(width * height);
  const out = new Float32Array(width * height);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      let best = 0;
      for (let k = Math.max(0, x - radius); k <= Math.min(width - 1, x + radius); k += 1) {
        const v = plane.data[y * width + k];
        if (v > best) best = v;
      }
      tmp[y * width + x] = best;
    }
  }
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      let best = 0;
      for (let k = Math.max(0, y - radius); k <= Math.min(height - 1, y + radius); k += 1) {
        const v = tmp[k * width + x];
        if (v > best) best = v;
      }
      out[y * width + x] = best;
    }
  }
  return { width, height, data: out };
}

/** Quti filtri (silliqlash). */
function boxBlur(plane: Plane, radius: number): Plane {
  const { width, height } = plane;
  const tmp = new Float32Array(width * height);
  const out = new Float32Array(width * height);
  for (let y = 0; y < height; y += 1) {
    let sum = 0;
    let count = 0;
    for (let x = -radius; x < width; x += 1) {
      const add = x + radius;
      if (add < width) {
        sum += plane.data[y * width + add];
        count += 1;
      }
      const drop = x - radius - 1;
      if (drop >= 0) {
        sum -= plane.data[y * width + drop];
        count -= 1;
      }
      if (x >= 0) tmp[y * width + x] = sum / count;
    }
  }
  for (let x = 0; x < width; x += 1) {
    let sum = 0;
    let count = 0;
    for (let y = -radius; y < height; y += 1) {
      const add = y + radius;
      if (add < height) {
        sum += tmp[add * width + x];
        count += 1;
      }
      const drop = y - radius - 1;
      if (drop >= 0) {
        sum -= tmp[drop * width + x];
        count -= 1;
      }
      if (y >= 0) out[y * width + x] = sum / count;
    }
  }
  return { width, height, data: out };
}

/** Kichik o'lchamdagi tekislikni bilinear usulda katta o'lchamda o'qiydi. */
function upsampleAt(plane: Plane, factor: number, x: number, y: number): number {
  const fx = Math.min(plane.width - 1.001, Math.max(0, x / factor - 0.5));
  const fy = Math.min(plane.height - 1.001, Math.max(0, y / factor - 0.5));
  const x0 = Math.floor(fx);
  const y0 = Math.floor(fy);
  const ax = fx - x0;
  const ay = fy - y0;
  const at = y0 * plane.width + x0;
  const top = plane.data[at] * (1 - ax) + plane.data[at + 1] * ax;
  const bottom = plane.data[at + plane.width] * (1 - ax) + plane.data[at + plane.width + 1] * ax;
  return top * (1 - ay) + bottom * ay;
}

/**
 * Har bir kanal uchun qog'oz fonini baholaydi: kichraytirilgan rasmda katta
 * oynali maksimum (siyoh va chiziqlar «yo'qoladi») va silliqlash.
 */
function background(plane: Plane): { plane: Plane; factor: number } {
  const factor = Math.max(1, Math.round(Math.max(plane.width, plane.height) / 400));
  const small = shrink(plane, factor);
  const radius = Math.max(3, Math.round(Math.max(small.width, small.height) / 60));
  return { plane: boxBlur(maxFilter(small, radius), radius), factor };
}

/**
 * Suratni tayyorlaydi: har piksel fonga bo'linadi (soya va notekis yorug'lik
 * yo'qoladi), keyin siyoh va ko'k chiziq ehtimollari hisoblanadi.
 *
 * - siyoh: ruchka rangidan qat'i nazar «fondan ancha to'q» kanal; ko'k chiziq
 *   shu bilan farqlanadi: unda ko'k kanal deyarli fon darajasida qoladi,
 *   qizil siyohda esa yashil va ko'k kanal birga to'qlashadi;
 * - chiziq: ko'k kanal yorug', qizil kanal sezilarli to'q.
 */
export function prepare(image: SampleImage): Prepared {
  const planes = [channel(image, 0), channel(image, 1), channel(image, 2)];
  const normalized = planes.map((plane) => {
    const bg = background(plane);
    const out = new Float32Array(plane.data.length);
    for (let y = 0; y < plane.height; y += 1) {
      for (let x = 0; x < plane.width; x += 1) {
        const at = y * plane.width + x;
        const base = Math.max(20, upsampleAt(bg.plane, bg.factor, x, y));
        out[at] = Math.min(1.2, plane.data[at] / base);
      }
    }
    return out;
  });
  const [r, g, b] = normalized;
  const ink = new Float32Array(r.length);
  const rule = new Float32Array(r.length);
  for (let i = 0; i < ink.length; i += 1) {
    const darkest = Math.min(r[i], g[i], b[i]);
    // Ko'k chiziq: qizil kanal to'qlashgan, ko'k kanal esa fon darajasida.
    const blueness = b[i] - r[i];
    const lineLike = blueness > 0.12 && b[i] > 0.82;
    rule[i] = lineLike ? Math.min(1, blueness * 3) : 0;
    // Siyoh: eng to'q kanal fondan kamida ~40% to'q (chiziqlar emas).
    const strength = Math.max(0, Math.min(1, (0.72 - darkest) / 0.3));
    ink[i] = lineLike ? 0 : strength;
  }
  return { width: image.width, height: image.height, ink, rule, r, g, b };
}

/** Suratni 90° qadamlar bilan buradi (`turns` — soat mili bo'yicha chorak burilishlar). */
export function rotateImage(image: SampleImage, turns: number): SampleImage {
  const t = ((turns % 4) + 4) % 4;
  if (t === 0) return image;
  const { width: W, height: H } = image;
  const width = t === 2 ? W : H;
  const height = t === 2 ? H : W;
  const data = new Uint8ClampedArray(width * height * 4);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      let sx: number;
      let sy: number;
      if (t === 1) {
        // soat mili bo'yicha: yangi (x, y) ← eski (y, H-1-x)
        sx = y;
        sy = H - 1 - x;
      } else if (t === 2) {
        sx = W - 1 - x;
        sy = H - 1 - y;
      } else {
        sx = W - 1 - y;
        sy = x;
      }
      const s = (sy * W + sx) * 4;
      const d = (y * width + x) * 4;
      data[d] = image.data[s];
      data[d + 1] = image.data[s + 1];
      data[d + 2] = image.data[s + 2];
      data[d + 3] = 255;
    }
  }
  return { width, height, data };
}

/**
 * Varaq chiziqlari yo'nalishini aniqlaydi: chiziqlar gorizontal bo'lishi uchun
 * nechta chorak burish kerak (0 yoki 1). Chiziq piksellarining qator va ustun
 * proyeksiyalari solishtiriladi — chiziqlar bo'ylab proyeksiya «tishli» bo'ladi.
 */
export function ruleOrientation(prepared: Prepared): 0 | 1 {
  const { width, height, rule } = prepared;
  const rows = new Float32Array(height);
  const cols = new Float32Array(width);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const v = rule[y * width + x];
      rows[y] += v;
      cols[x] += v;
    }
  }
  const peakiness = (values: Float32Array) => {
    let mean = 0;
    for (const v of values) mean += v;
    mean /= values.length || 1;
    let variance = 0;
    for (const v of values) variance += (v - mean) ** 2;
    return Math.sqrt(variance / (values.length || 1)) / (mean || 1);
  };
  return peakiness(rows) >= peakiness(cols) ? 0 : 1;
}
