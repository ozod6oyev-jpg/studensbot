/**
 * O'zbek qo'l yozuvi shrifti yasash quvurini tekshiradi: `bun scripts/check-uzbek-font.ts`
 *
 * Haqiqiy surat o'rniga soxta «surat» yasaladi: shablon chiziladi, har katakka
 * mavjud qo'lyozma shrift bilan harf «yoziladi», keyin varaq telefon suratidek
 * qiya (perspektiva), notekis yoritilgan va shovqinli qilib qayta chiziladi.
 * Shu suratdan shrift yasaladi va natija tekshiriladi: burchaklar topildimi,
 * hamma harf o'qildimi, shrift ochiladimi va undagi harflar asl harflarga
 * o'xshaydimi (o'lcham va joylashuv).
 */
import { mkdir, readFile, writeFile } from "node:fs/promises";
import jpeg from "jpeg-js";
import { parseFont, glyphContours } from "../src/lib/handwriting/font";
import { fontEntry } from "../src/lib/handwriting/fonts.generated";
import { CELL_MM, GUIDE_MM, PAGE_MM, TEMPLATE_CHARS, renderTemplate, templateCells } from "../src/lib/handwriting/glyph-template";
import { buildFont, extractGlyphs, homography, project } from "../src/lib/handwriting/glyph-extract";
import { decodeSampleImage } from "../src/lib/handwriting/image";
import { InkCanvas } from "../src/lib/handwriting/raster";
import { renderNotebook } from "../src/lib/handwriting/render";
import { encodePng } from "../src/lib/handwriting/png";

const FONT_DIR = new URL("../src/assets/fonts/", import.meta.url);
const OUT = process.env.UZFONT_OUT ?? "/tmp/uzfont-check";
let failures = 0;
function assert(condition: boolean, message: string): void {
  console.log(`  ${condition ? "✓" : "✗"} ${message}`);
  if (!condition) failures += 1;
}
async function font(id: string) {
  const entry = fontEntry(id);
  if (!entry) throw new Error(`${id} yo'q`);
  return parseFont(id, new Uint8Array(await readFile(new URL(entry.file, FONT_DIR))));
}

async function main(): Promise<void> {
  await mkdir(OUT, { recursive: true });
  const label = await font("patrickhand");
  const hand = await font("kalam");
  const PX = 11.81;
  const template = renderTemplate(label, PX);
  await writeFile(`${OUT}/shablon.png`, await encodePng(template.rgba, template.width, template.height));

  // 1. Kataklarga «qo'lda» yozamiz (Kalam shrifti, to'q ko'k siyoh).
  const canvas = new InkCanvas(template.width, template.height, 2);
  const capEm = 0.66; // Kalam bosh harf balandligi ~0,66 em
  const em = ((GUIDE_MM.baseline - GUIDE_MM.cap) / capEm) * PX;
  for (const cell of templateCells()) {
    const ch = cell.char === "ʻ" ? "'" : cell.char;
    const glyph = glyphContours(hand, ch);
    if (!glyph) continue;
    const ox = (cell.x + CELL_MM.width * 0.38) * PX;
    const oy = (cell.y + GUIDE_MM.baseline) * PX;
    canvas.fill(glyph.map((contour) => contour.map((p) => ({ x: ox + p.x * em, y: oy + p.y * em }))));
  }
  const coverage = canvas.resolve(new Float32Array(template.width * template.height));
  const page = template.rgba;
  for (let i = 0, p = 0; i < coverage.length; i += 1, p += 4) {
    const s = coverage[i];
    if (s <= 0.001) continue;
    page[p] = page[p] * (1 - s) + 24 * s;
    page[p + 1] = page[p + 1] * (1 - s) + 48 * s;
    page[p + 2] = page[p + 2] * (1 - s) + 128 * s;
  }

  // 2. Telefon surati: qiya burchak, stol foni, notekis yorug'lik, shovqin.
  const W = 2600;
  const H = 3400;
  const corners = [
    { x: 230, y: 180 },
    { x: 2380, y: 300 },
    { x: 2470, y: 3220 },
    { x: 140, y: 3100 },
  ];
  const pageCorners = [
    { x: 0, y: 0 },
    { x: template.width, y: 0 },
    { x: template.width, y: template.height },
    { x: 0, y: template.height },
  ];
  const toPage = homography(corners, pageCorners);
  const photo = new Uint8Array(W * H * 4);
  let seed = 12345;
  const noise = () => ((seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff - 0.5) * 18;
  for (let y = 0; y < H; y += 1) {
    for (let x = 0; x < W; x += 1) {
      const p = project(toPage, x, y);
      const at = (y * W + x) * 4;
      const light = 0.78 + 0.2 * (x / W) - 0.08 * (y / H);
      const px = Math.round(p.x);
      const py = Math.round(p.y);
      let r = 92;
      let g = 70;
      let b = 52; // yog'och stol
      if (px >= 0 && py >= 0 && px < template.width && py < template.height) {
        const q = (py * template.width + px) * 4;
        r = page[q];
        g = page[q + 1];
        b = page[q + 2];
      }
      const n = noise();
      photo[at] = Math.max(0, Math.min(255, r * light + n));
      photo[at + 1] = Math.max(0, Math.min(255, g * light + n));
      photo[at + 2] = Math.max(0, Math.min(255, b * light * 0.96 + n));
      photo[at + 3] = 255;
    }
  }
  const jpg = jpeg.encode({ data: photo, width: W, height: H }, 85).data;
  await writeFile(`${OUT}/surat.jpg`, jpg);

  // 3. Suratdan shrift.
  console.log("\n=== Suratdan o'zbek shrifti yasash ===");
  const started = performance.now();
  const report = extractGlyphs([decodeSampleImage(new Uint8Array(jpg), 4000)]);
  const elapsed = Math.round(performance.now() - started);
  assert(report.missing.length === 0, `hamma ${TEMPLATE_CHARS.length} katak o'qildi (yo'q: ${report.missing.join(" ") || "—"}) — ${elapsed} ms`);
  const ttf = buildFont(report.glyphs, "Sinov Qo'lyozma");
  await writeFile(`${OUT}/sinov.ttf`, ttf);
  const made = parseFont("sinov", ttf);
  assert(made.font.glyphs.length >= TEMPLATE_CHARS.length, `shrift ochildi: ${made.font.glyphs.length} belgi`);
  for (const ch of ["ʻ", "'", "’"]) {
    assert(made.hasCodePoint(ch.codePointAt(0) ?? 0), `«${ch}» tutuq belgisi shriftda bor`);
  }

  // Harflar asl harflarga mos o'lchamda: bosh harf ~0,7 em, x-balandlik ~0,35 em, «p» asosiy chiziqdan pastda.
  const box = (ch: string) => {
    const contours = glyphContours(made, ch) ?? [];
    const ys = contours.flat().map((p) => p.y);
    return { top: -Math.min(...ys), bottom: Math.max(...ys) };
  };
  const H_ = box("H");
  const x_ = box("x");
  const p_ = box("p");
  assert(Math.abs(H_.top - 0.7) < 0.12, `«H» bosh harf balandligi ≈ 0,7 em (${H_.top.toFixed(2)})`);
  // Kichik va bosh harf nisbati asl yozuvdagidek saqlanadi (bu yerda — Kalam).
  const source = (ch: string) => -Math.min(...(glyphContours(hand, ch) ?? []).flat().map((p) => p.y));
  const expected = source("x") / source("H");
  assert(
    Math.abs(x_.top / H_.top - expected) < 0.06,
    `kichik/bosh harf nisbati asl yozuvdagidek (${(x_.top / H_.top).toFixed(2)} ≈ ${expected.toFixed(2)})`,
  );
  assert(p_.bottom > 0.15, `«p» ning dumi asosiy chiziqdan pastda (${p_.bottom.toFixed(2)} em)`);
  assert(Math.abs(box("o").bottom) < 0.06, `«o» asosiy chiziqqa tushadi (${box("o").bottom.toFixed(2)})`);

  // Namuna matn yangi shriftda.
  const sample = await renderNotebook({
    text: "Oʻzbekiston — mening Vatanim! Gʻalaba, sharq, choy, tong.\nMaktabda 2024-yil 5 sentyabr: (a+b)=c, 50% \"a'lo\"?",
    style: { font: "sinov", paper: "lined", pageFormat: "notebook" },
    fonts: { sinov: ttf },
  });
  await writeFile(`${OUT}/namuna.png`, sample.pages[0].png);
  console.log(`\nNatijalar: ${OUT}`);
  if (failures > 0) {
    console.error(`O'ZBEK SHRIFT TEKSHIRUVI YIQILDI: ${failures} ta shart bajarilmadi.`);
    process.exit(1);
  }
  console.log("O'zbek shrift tekshiruvi o'tdi: shablon → surat → harflar → .ttf.");
}

main().catch((error) => {
  console.error("O'ZBEK SHRIFT TEKSHIRUVI YIQILDI:", error);
  process.exit(1);
});
