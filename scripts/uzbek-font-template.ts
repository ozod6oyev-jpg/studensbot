/**
 * O'zbek qo'l yozuvi shrifti uchun namuna varag'ini (A4 PDF) yasaydi:
 *   bun run font:template            → public/shrift-namunasi.pdf (+ .png)
 *
 * Varaq chop etiladi, o'quvchi kataklarga harflarni o'z qo'li bilan yozadi,
 * so'ng surati `bun run font:make` ga beriladi. Bot ham shu PDF ni
 * `/shablon` buyrug'i bilan yuboradi.
 */
import { readFile, writeFile } from "node:fs/promises";
import jpeg from "jpeg-js";
import { parseFont } from "../src/lib/handwriting/font";
import { fontEntry } from "../src/lib/handwriting/fonts.generated";
import { renderTemplate } from "../src/lib/handwriting/glyph-template";
import { buildPdf } from "../src/lib/handwriting/pdf";
import { encodePng } from "../src/lib/handwriting/png";

const out = process.argv.slice(2).find((arg) => !arg.startsWith("--")) ?? new URL("../public/shrift-namunasi.pdf", import.meta.url).pathname;
const entry = fontEntry("patrickhand");
if (!entry) throw new Error("patrickhand shrifti topilmadi");
const label = parseFont("patrickhand", new Uint8Array(await readFile(new URL(`../src/assets/fonts/${entry.file}`, import.meta.url))));

// 200 dpi — chop etishga yetarli, PDF hajmi esa kichik.
const image = renderTemplate(label, 200 / 25.4);
const jpg = jpeg.encode({ data: image.rgba, width: image.width, height: image.height }, 92).data;
await writeFile(out, buildPdf([{ jpeg: new Uint8Array(jpg), width: image.width, height: image.height }], { title: "O'zbek qo'l yozuvi — shrift namunasi" }));
// Ko'rib chiqish uchun PNG nusxasi faqat so'ralganda (`--png`).
if (process.argv.includes("--png")) {
  await writeFile(out.replace(/\.pdf$/, ".png"), await encodePng(image.rgba, image.width, image.height));
}
console.log(`✓ Namuna varag'i: ${out}`);
