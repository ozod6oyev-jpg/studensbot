/**
 * Tayyorlangan suratni bo'laklarga ajratish: siyoh niqobi, varaq chiziqlari,
 * matn qatorlari va qator ichidagi belgilar/so'zlar.
 */
import type { Prepared } from "./prepare";

export interface Mask {
  width: number;
  height: number;
  data: Uint8Array;
}

export interface Blob {
  id: number;
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
  area: number;
  cx: number;
  cy: number;
  pixels: Int32Array;
}

/** Varaq chizig'i: y = a·x + b. */
export interface Rule {
  a: number;
  b: number;
}

export function ruleY(rule: Rule, x: number): number {
  return rule.a * x + rule.b;
}

/**
 * Siyoh niqobi: ehtimol chegaradan yuqori piksellar, keyin varaq chiziqlari
 * (ingichka, uzun gorizontal) va chegara chizig'i (ingichka, uzun vertikal)
 * qoldiqlari o'chiriladi — ruchka izi ulardan qalinroq va qisqaroq.
 */
export function inkMask(prepared: Prepared, threshold = 0.45, rules: Rule[] = []): Mask {
  const { width, height, ink, r, g, b } = prepared;
  const data = new Uint8Array(width * height);
  for (let i = 0; i < data.length; i += 1) data[i] = ink[i] >= threshold ? 1 : 0;

  // Ruchka rangi: ishonchli siyoh piksellarining o'rtacha rangi. Rangli
  // ruchkada (qizil, ko'k, yashil) shu rangga mos kelmagan «siyoh» — kulrang
  // yoki ko'k varaq chizig'i, soya chegarasi — tashlanadi. Qora ruchkada rang
  // farqlamaydi, u yerda faqat shakl qoidalari ishlaydi.
  let coloredPen = false;
  let sr = 0;
  let sg = 0;
  let sb = 0;
  let count = 0;
  for (let i = 0; i < ink.length; i += 3) {
    if (ink[i] < 0.9) continue;
    sr += r[i];
    sg += g[i];
    sb += b[i];
    count += 1;
  }
  if (count > 50) {
    const mean = [sr / count, sg / count, sb / count];
    const avg = (mean[0] + mean[1] + mean[2]) / 3;
    const chroma = mean.map((value) => value - avg);
    const strength = Math.hypot(chroma[0], chroma[1], chroma[2]);
    if (strength > 0.12) {
      coloredPen = true;
      for (let i = 0; i < data.length; i += 1) {
        if (!data[i]) continue;
        const pa = (r[i] + g[i] + b[i]) / 3;
        // Pikselning rang yo'nalishi ruchka rangi yo'nalishiga proyeksiyasi.
        const projection =
          ((r[i] - pa) * chroma[0] + (g[i] - pa) * chroma[1] + (b[i] - pa) * chroma[2]) / strength;
        if (projection < strength * 0.35) data[i] = 0;
      }
    }
  }

  const scale = Math.max(width, height) / 2000;
  const thin = Math.max(2, Math.round(3 * scale));
  const longRun = Math.round(40 * scale);

  // Har piksel uchun vertikal va gorizontal qalinlik (shu ustun/qatordagi uzluksiz siyoh).
  const vRun = new Uint16Array(width * height);
  for (let x = 0; x < width; x += 1) {
    let y = 0;
    while (y < height) {
      if (!data[y * width + x]) {
        y += 1;
        continue;
      }
      let end = y;
      while (end < height && data[end * width + x]) end += 1;
      for (let k = y; k < end; k += 1) vRun[k * width + x] = end - y;
      y = end;
    }
  }
  const hRun = new Uint16Array(width * height);
  for (let y = 0; y < height; y += 1) {
    let x = 0;
    while (x < width) {
      if (!data[y * width + x]) {
        x += 1;
        continue;
      }
      let end = x;
      while (end < width && data[y * width + end]) end += 1;
      for (let k = x; k < end; k += 1) hRun[y * width + k] = end - x;
      x = end;
    }
  }

  // Ingichka pikselllarning uzun ketma-ketligi — chiziq qoldig'i.
  const erase = new Uint8Array(width * height);
  for (let y = 0; y < height; y += 1) {
    let x = 0;
    while (x < width) {
      const at = y * width + x;
      if (!data[at] || vRun[at] > thin) {
        x += 1;
        continue;
      }
      let end = x;
      while (end < width && data[y * width + end] && vRun[y * width + end] <= thin) end += 1;
      if (end - x >= longRun) for (let k = x; k < end; k += 1) erase[y * width + k] = 1;
      x = end;
    }
  }
  for (let x = 0; x < width; x += 1) {
    let y = 0;
    while (y < height) {
      const at = y * width + x;
      if (!data[at] || hRun[at] > thin) {
        y += 1;
        continue;
      }
      let end = y;
      while (end < height && data[end * width + x] && hRun[end * width + x] <= thin) end += 1;
      if (end - y >= longRun) for (let k = y; k < end; k += 1) erase[k * width + x] = 1;
      y = end;
    }
  }
  // Ruchka qalinligi: siyoh piksellarining vertikal qalinligi medianasi (harf
  // shtrixlari). Chiziq qoldig'i undan sezilarli ingichka bo'ladi.
  const runs: number[] = [];
  for (let i = 0; i < data.length; i += 7) if (data[i]) runs.push(vRun[i]);
  runs.sort((a, b) => a - b);
  const pen = runs[Math.floor(runs.length / 2)] ?? thin * 2;
  const lineLimit = Math.max(thin + 1, Math.min(Math.round(pen * 0.45), thin + 2));

  // Topilgan varaq chiziqlari ustidagi ingichka siyoh — chiziqning o'zi
  // (soyada ko'k rang yo'qolib, kulrang chiziq siyoh deb olinadi). Ruchka izi
  // chiziqni kesib o'tsa ham qoladi: u chiziqdan qalinroq.
  const near = Math.max(3, Math.round(4 * scale));
  // Rangli ruchkada chiziq rang bo'yicha allaqachon ajratilgan — bu qadam
  // harflarning chiziqni kesib o'tgan joyini uzib qo'ymasligi uchun o'tkaziladi.
  for (const rule of coloredPen ? [] : rules) {
    for (let x = 0; x < width; x += 1) {
      const center = Math.round(ruleY(rule, x));
      for (let y = center - near; y <= center + near; y += 1) {
        if (y < 0 || y >= height) continue;
        const at = y * width + x;
        if (data[at] && vRun[at] <= lineLimit) erase[at] = 1;
      }
    }
  }
  for (let i = 0; i < data.length; i += 1) if (erase[i]) data[i] = 0;
  return { width, height, data };
}

/** 8-qo'shni bog'langan bo'laklar. */
export function blobs(mask: Mask): Blob[] {
  const { width, height, data } = mask;
  const label = new Int32Array(width * height).fill(-1);
  const result: Blob[] = [];
  const stack: number[] = [];
  const pixels: number[] = [];
  for (let start = 0; start < data.length; start += 1) {
    if (!data[start] || label[start] >= 0) continue;
    const id = result.length;
    label[start] = id;
    stack.push(start);
    pixels.length = 0;
    let minX = Infinity;
    let minY = Infinity;
    let maxX = -1;
    let maxY = -1;
    let sx = 0;
    let sy = 0;
    while (stack.length > 0) {
      const at = stack.pop() as number;
      pixels.push(at);
      const x = at % width;
      const y = (at - x) / width;
      sx += x;
      sy += y;
      if (x < minX) minX = x;
      if (x > maxX) maxX = x;
      if (y < minY) minY = y;
      if (y > maxY) maxY = y;
      for (let dy = -1; dy <= 1; dy += 1) {
        for (let dx = -1; dx <= 1; dx += 1) {
          const nx = x + dx;
          const ny = y + dy;
          if (nx < 0 || ny < 0 || nx >= width || ny >= height) continue;
          const n = ny * width + nx;
          if (data[n] && label[n] < 0) {
            label[n] = id;
            stack.push(n);
          }
        }
      }
    }
    result.push({
      id,
      minX,
      minY,
      maxX,
      maxY,
      area: pixels.length,
      cx: sx / pixels.length,
      cy: sy / pixels.length,
      pixels: Int32Array.from(pixels),
    });
  }
  return result;
}

/**
 * Varaq chiziqlarini topadi: rasm bir nechta vertikal tasmaga bo'linadi, har
 * tasmada chiziq piksellarining qator proyeksiyasidagi cho'qqilar olinadi,
 * so'ng cho'qqilar tasmalar bo'ylab ulanib, har chiziqqa y = a·x + b
 * to'g'ri chizig'i moslanadi (perspektiva tufayli chiziqlar biroz qiya).
 */
export function findRules(prepared: Prepared): Rule[] {
  const { width, height, rule } = prepared;
  const strips = 10;
  const stripW = Math.floor(width / strips);
  const peaksPerStrip: { x: number; y: number }[][] = [];
  for (let s = 0; s < strips; s += 1) {
    const profile = new Float32Array(height);
    for (let y = 0; y < height; y += 1) {
      let sum = 0;
      for (let x = s * stripW; x < (s + 1) * stripW; x += 1) sum += rule[y * width + x];
      profile[y] = sum / stripW;
    }
    // Silliqlash va cho'qqilar.
    const smooth = new Float32Array(height);
    for (let y = 2; y < height - 2; y += 1) {
      smooth[y] = (profile[y - 2] + profile[y - 1] + profile[y] + profile[y + 1] + profile[y + 2]) / 5;
    }
    let max = 0;
    for (const v of smooth) if (v > max) max = v;
    const peaks: { x: number; y: number }[] = [];
    const window = Math.max(6, Math.round(height / 60));
    for (let y = window; y < height - window; y += 1) {
      const v = smooth[y];
      if (v < max * 0.25) continue;
      let isPeak = true;
      for (let k = y - window; k <= y + window; k += 1) {
        if (smooth[k] > v || (smooth[k] === v && k < y)) {
          isPeak = false;
          break;
        }
      }
      if (isPeak) peaks.push({ x: (s + 0.5) * stripW, y });
    }
    peaksPerStrip.push(peaks);
  }

  // Cho'qqilarni chiziqlarga ulash: o'rtadagi tasmadan boshlab qo'shnilarga.
  const spacing = (() => {
    const gaps: number[] = [];
    for (const peaks of peaksPerStrip) for (let i = 1; i < peaks.length; i += 1) gaps.push(peaks[i].y - peaks[i - 1].y);
    gaps.sort((a, b) => a - b);
    return gaps[Math.floor(gaps.length / 2)] ?? height / 20;
  })();
  const tracks: { x: number; y: number }[][] = [];
  const order = Array.from({ length: strips }, (_, i) => i).sort(
    (a, b) => Math.abs(a - strips / 2) - Math.abs(b - strips / 2),
  );
  for (const s of order) {
    for (const peak of peaksPerStrip[s]) {
      let best: { x: number; y: number }[] | null = null;
      let bestDistance = spacing * 0.35;
      for (const track of tracks) {
        // Shu chiziqning eng yaqin nuqtasidan chiziqli bashorat.
        const nearest = track.reduce((a, b) => (Math.abs(b.x - peak.x) < Math.abs(a.x - peak.x) ? b : a));
        const slope = track.length >= 2 ? fitLine(track).a : 0;
        const predicted = nearest.y + slope * (peak.x - nearest.x);
        const distance = Math.abs(predicted - peak.y);
        if (distance < bestDistance && !track.some((p) => p.x === peak.x)) {
          bestDistance = distance;
          best = track;
        }
      }
      if (best) best.push(peak);
      else tracks.push([peak]);
    }
  }
  return tracks
    .filter((track) => track.length >= Math.max(3, strips * 0.4))
    .map(fitLine)
    .sort((a, b) => ruleY(a, width / 2) - ruleY(b, width / 2));
}

function fitLine(points: { x: number; y: number }[]): Rule {
  const n = points.length;
  let sx = 0;
  let sy = 0;
  let sxx = 0;
  let sxy = 0;
  for (const p of points) {
    sx += p.x;
    sy += p.y;
    sxx += p.x * p.x;
    sxy += p.x * p.y;
  }
  const denominator = n * sxx - sx * sx;
  const a = Math.abs(denominator) < 1e-9 ? 0 : (n * sxy - sx * sy) / denominator;
  return { a, b: (sy - a * sx) / n };
}

export interface TextLine {
  /** Asosiy chiziq — yozuv tagidagi varaq chizig'i. */
  rule: Rule;
  blobs: Blob[];
}

/**
 * Siyoh bo'laklarini matn qatorlariga ajratadi: har bo'lak o'z «og'irlik
 * markazi» ostidagi eng yaqin varaq chizig'iga tegishli (yozuv chiziqqa
 * tayanib yoziladi; nuqta, yoy kabi ustki belgilar ham shu qatorga tushadi).
 */
export function textLines(found: Blob[], rules: Rule[], width: number, height: number): TextLine[] {
  const scale = Math.max(width, height) / 2000;
  const minArea = 25 * scale * scale;
  const lines = new Map<number, Blob[]>();
  for (const blob of found) {
    if (blob.area < minArea) continue;
    // Varaq chetiga tegib turgan bo'laklar (stol, varaq qirrasi) tashlanadi.
    if (blob.minX <= 1 || blob.minY <= 1 || blob.maxX >= width - 2 || blob.maxY >= height - 2) continue;
    let index = -1;
    for (let i = 0; i < rules.length; i += 1) {
      if (ruleY(rules[i], blob.cx) >= blob.cy - 2 * scale) {
        index = i;
        break;
      }
    }
    if (index < 0) continue;
    const list = lines.get(index) ?? [];
    list.push(blob);
    lines.set(index, list);
  }
  return Array.from(lines.entries())
    .sort((a, b) => a[0] - b[0])
    .map(([index, list]) => ({ rule: rules[index], blobs: list.sort((a, b) => a.minX - b.minX) }));
}

/** Qatordagi bir yoki bir nechta bo'lakdan iborat belgi/so'z. */
export interface Token {
  blobs: Blob[];
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
}

function tokenOf(list: Blob[]): Token {
  return {
    blobs: list,
    minX: Math.min(...list.map((b) => b.minX)),
    minY: Math.min(...list.map((b) => b.minY)),
    maxX: Math.max(...list.map((b) => b.maxX)),
    maxY: Math.max(...list.map((b) => b.maxY)),
  };
}

/**
 * Qatorni `count` ta tokenga (harf yoki so'z) ajratadi.
 *
 * 1. Gorizontal ustma-ust tushgan bo'laklar birlashadi (i/j nuqtasi, ŏ/ğ yoyi,
 *    t chizig'i — ular harf ustida turadi).
 * 2. Kichik va o'rta balandlikdagi bo'laklar (chiziqcha, tasodifiy dog') tashlanadi —
 *    lekin yuqoridagi (tutuq ʼ) va pastdagi (nuqta .) kichik belgilar qoladi.
 * 3. Qolganlar kutilgan songa eng katta oraliqlar bo'yicha bo'linadi: harflar
 *    (yoki so'zlar) orasidagi bo'shliq harf ichidagidan katta bo'ladi.
 */
export function splitTokens(line: TextLine, count: number, spacing: number): Token[] {
  // Ingichka gorizontal parchalar — chiziq qoldig'i yoki harflar orasidagi
  // chiziqcha: harf emas.
  const sorted = [...line.blobs]
    .filter((blob) => {
      const w = blob.maxX - blob.minX + 1;
      const h = blob.maxY - blob.minY + 1;
      return !(w > h * 3.2 && h < spacing * 0.1);
    })
    .sort((a, b) => a.minX - b.minX);
  // 1. Ustma-ust tushganlarni birlashtirish.
  const clusters: Blob[][] = [];
  for (const blob of sorted) {
    const last = clusters[clusters.length - 1];
    if (last) {
      const right = Math.max(...last.map((b) => b.maxX));
      const overlap = Math.min(right, blob.maxX) - Math.max(Math.min(...last.map((b) => b.minX)), blob.minX);
      const width = Math.min(blob.maxX - blob.minX, right - Math.min(...last.map((b) => b.minX)));
      if (overlap > -spacing * 0.03 && overlap >= width * 0.3) {
        last.push(blob);
        continue;
      }
    }
    clusters.push([blob]);
  }
  // 2. Shovqin: mayda bo'lak faqat qo'shnilaridan uzoqda bo'lsa tashlanadi
  // (so'z ichidagi kichik «i» qoladi); yuqoridagi tutuq va pastdagi nuqta ham
  // qoladi. Matndan uzoqdagi tik ingichka bo'lak — chegara chizig'i qoldig'i.
  const all = clusters.map(tokenOf);
  const kept = all.filter((token, index) => {
    const height = token.maxY - token.minY;
    const width = token.maxX - token.minX;
    const left = index > 0 ? token.minX - all[index - 1].maxX : Infinity;
    const right = index < all.length - 1 ? all[index + 1].minX - token.maxX : Infinity;
    const isolated = Math.min(left, right) > spacing * 0.9;
    if (isolated && width * 4 < height) return false;
    if (height >= spacing * 0.22 || width >= spacing * 0.5) return true;
    if (Math.min(left, right) < spacing * 0.3) return true;
    const center = (token.minY + token.maxY) / 2;
    const lineBase = ruleY(line.rule, (token.minX + token.maxX) / 2);
    const high = center < lineBase - spacing * 0.42; // tutuq belgisi
    const low = center > lineBase - spacing * 0.12; // nuqta
    return high || low;
  });
  if (kept.length <= count) return kept;
  // 3. Eng katta oraliqlar bo'yicha bo'lish.
  const gaps = kept.slice(1).map((token, index) => ({ index: index + 1, gap: token.minX - kept[index].maxX }));
  const cuts = gaps
    .sort((a, b) => b.gap - a.gap)
    .slice(0, count - 1)
    .map((gap) => gap.index)
    .sort((a, b) => a - b);
  const tokens: Token[] = [];
  let from = 0;
  for (const cut of [...cuts, kept.length]) {
    tokens.push(tokenOf(kept.slice(from, cut).flatMap((token) => token.blobs)));
    from = cut;
  }
  return tokens;
}

/** Qo'shni chiziqlar orasidagi o'rtacha masofa (rasm markazida). */
export function ruleSpacing(rules: Rule[], width: number): number {
  const ys = rules.map((rule) => ruleY(rule, width / 2)).sort((a, b) => a - b);
  const gaps = ys.slice(1).map((y, i) => y - ys[i]).sort((a, b) => a - b);
  return gaps[Math.floor(gaps.length / 2)] ?? 100;
}

/**
 * Bo'lakning chiziqlarga nisbatan «to'g'rilangan» balandligi: k-chiziqda k,
 * ikki chiziq o'rtasida k + 0,5. Perspektiva (chiziqlar qiya va turli
 * oraliqda) shu bilan yo'qoladi.
 */
export function rectifiedY(rules: Rule[], x: number, y: number): number {
  const ys = rules.map((rule) => ruleY(rule, x));
  if (ys.length === 0) return y;
  if (y <= ys[0]) return (y - ys[0]) / Math.max(1, (ys[1] ?? ys[0] + 100) - ys[0]);
  for (let k = 0; k < ys.length - 1; k += 1) {
    if (y < ys[k + 1]) return k + (y - ys[k]) / Math.max(1, ys[k + 1] - ys[k]);
  }
  const last = ys.length - 1;
  return last + (y - ys[last]) / Math.max(1, ys[last] - (ys[last - 1] ?? ys[last] - 100));
}

/**
 * Bo'laklarni yozuv qatorlariga ajratadi (chiziqqa qanday tayangani muhim emas):
 *
 * 1. har bo'lakning markazi chiziqlarga nisbatan to'g'rilanadi;
 * 2. «asosiy» (yirik) bo'laklar balandligi bo'yicha guruhlanadi — bir qatordagi
 *    harflar markazi bir-biridan chiziq oralig'ining ~45% idan uzoqlashmaydi;
 * 3. mayda bo'laklar (nuqta, yoy, tutuq) eng yaqin qatorga qo'shiladi;
 * 4. har qatorning asosiy chizig'i — harflar tanasining pastki chetiga eng
 *    yaqin varaq chizig'i.
 */
export function groupLines(found: Blob[], rules: Rule[], width: number, height: number): TextLine[] {
  const spacing = ruleSpacing(rules, width);
  const usable = found.filter(
    (blob) =>
      blob.area >= spacing * spacing * 0.0018 &&
      !(blob.minX <= 1 || blob.minY <= 1 || blob.maxX >= width - 2 || blob.maxY >= height - 2),
  );
  const major = usable.filter((blob) => Math.max(blob.maxX - blob.minX, blob.maxY - blob.minY) >= spacing * 0.22);
  const minor = usable.filter((blob) => !major.includes(blob));

  const ry = (blob: Blob) => rectifiedY(rules, blob.cx, blob.cy);
  const groups: { center: number; blobs: Blob[] }[] = [];
  for (const blob of [...major].sort((a, b) => ry(a) - ry(b))) {
    const value = ry(blob);
    const group = groups.find((item) => Math.abs(item.center - value) < 0.45);
    if (group) {
      group.blobs.push(blob);
      group.center = group.blobs.reduce((sum, item) => sum + ry(item), 0) / group.blobs.length;
    } else {
      groups.push({ center: value, blobs: [blob] });
    }
  }
  // Juda kam siyohli «qatorlar» — shovqin.
  const real = groups.filter((group) => group.blobs.length >= 2);
  for (const blob of minor) {
    const value = ry(blob);
    let best: (typeof real)[number] | null = null;
    let bestDistance = 0.75;
    for (const group of real) {
      const inRange = group.blobs.some((item) => blob.cx >= item.minX - spacing * 0.6 && blob.cx <= item.maxX + spacing * 0.6);
      const distance = Math.abs(group.center - value);
      if (inRange && distance < bestDistance) {
        bestDistance = distance;
        best = group;
      }
    }
    best?.blobs.push(blob);
  }

  // Siyohi juda kam qatorlar (varaq chetidagi dog'lar) tashlanadi.
  const inkOf = (group: (typeof real)[number]) => group.blobs.reduce((sum, blob) => sum + blob.area, 0);
  const typical = [...real].map(inkOf).sort((a, b) => a - b)[Math.floor(real.length / 2)] ?? 0;
  return real
    .filter((group) => inkOf(group) >= typical * 0.2)
    .sort((a, b) => a.center - b.center)
    .map((group) => {
      // Asosiy chiziq: yirik harflarning pastki chetlari medianasiga eng yaqin chiziq.
      const bottoms = group.blobs
        .filter((blob) => major.includes(blob))
        .map((blob) => rectifiedY(rules, blob.cx, blob.maxY))
        .sort((a, b) => a - b);
      const median = bottoms[Math.floor(bottoms.length * 0.4)] ?? group.center;
      const index = Math.max(0, Math.min(rules.length - 1, Math.round(median)));
      return { rule: rules[index], blobs: group.blobs.sort((a, b) => a.minX - b.minX) };
    });
}
