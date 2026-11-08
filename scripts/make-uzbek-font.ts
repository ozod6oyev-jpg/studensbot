/**
 * Namuna varag'i suratidan o'zbek qo'l yozuvi shriftini yasab, kutubxonaga qo'shadi:
 *
 *   bun run font:make -- --id malika --name "Malika" surat1.jpg [surat2.jpg ...]
 *
 * Bir nechta surat berilsa, har bir harf birinchi o'qilgan suratdan olinadi
 * (masalan, bir varaqda yetishmagan harflar ikkinchisidan to'ldiriladi).
 * Kichik harflarning hammasi bo'lishi shart; qolgan yetishmagan belgilar
 * (raqam, tinish belgisi) zaxira shriftda chiziladi va bu aytib o'tiladi.
 *
 * Natija: src/assets/fonts/uz-<id>.ttf, litsenziya izohi va
 * src/assets/fonts/local-fonts.json dagi yozuv — keyin shriftlar manifesti
 * qayta yig'iladi va shrift bot/Studio ro'yxatida «O'zbek qo'l yozuvi»
 * toifasida paydo bo'ladi. Ko'rib chiqish uchun namuna rasm ham yoziladi.
 */
import { existsSync } from "node:fs";
import { readFile, writeFile } from "node:fs/promises";
import { spawnSync } from "node:child_process";
import { buildFont, extractGlyphs } from "../src/lib/handwriting/glyph-extract";
import { decodeSampleImage } from "../src/lib/handwriting/image";
import { renderNotebook } from "../src/lib/handwriting/render";
import { FALLBACK_FONT_ID, fontEntry } from "../src/lib/handwriting/fonts.generated";

const args = process.argv.slice(2);
const option = (name: string): string | undefined => {
  const index = args.indexOf(`--${name}`);
  if (index < 0) return undefined;
  const value = args[index + 1];
  args.splice(index, 2);
  return value;
};
const id = option("id")?.toLowerCase();
const name = option("name");
const author = option("author") ?? name;
const replace = args.includes("--replace");
const photos = args.filter((arg) => !arg.startsWith("--"));

function fail(message: string): never {
  console.error(`XATO: ${message}`);
  process.exit(1);
}
if (!id || !/^[a-z0-9]{3,24}$/.test(id)) fail("--id kerak: 3–24 ta kichik lotin harfi yoki raqam (masalan --id malika)");
if (!name) fail("--name kerak: ko'rsatiladigan nom (masalan --name \"Malika\")");
if (photos.length === 0) fail("kamida bitta namuna surati kerak (JPEG yoki PNG)");
if (fontEntry(id) && !replace) fail(`«${id}» id'li shrift allaqachon bor — almashtirish uchun --replace qo'shing`);

const images = [];
for (const path of photos) {
  if (!existsSync(path)) fail(`fayl topilmadi: ${path}`);
  images.push(decodeSampleImage(new Uint8Array(await readFile(path)), 4000));
}

const report = extractGlyphs(images);
const lowerMissing = report.missing.filter((ch) => /[a-z]/.test(ch));
if (lowerMissing.length > 0) {
  fail(`kichik harflar o'qilmadi: ${lowerMissing.join(" ")} — kataklarni to'ldirib, qaytadan suratga oling`);
}
console.log(`✓ ${report.glyphs.length} ta belgi o'qildi`);
if (report.missing.length > 0) {
  console.log(`  ⚠️ yetishmaydi (zaxira shriftda chiziladi): ${report.missing.join(" ")}`);
}

const file = `uz-${id}.ttf`;
const ttf = buildFont(report.glyphs, `${name} Uzbek Hand`);
await writeFile(new URL(`../src/assets/fonts/${file}`, import.meta.url), ttf);
await writeFile(
  new URL(`../src/assets/fonts/licenses/${id}.txt`, import.meta.url),
  [
    `${name} — o'zbek qo'l yozuvi shrifti.`,
    "",
    `Shrift ${author ?? name} qo'l yozuvi namunasidan (Student Daftari namuna varag'i) yasalgan.`,
    "Shakllar namuna egasining roziligi bilan faqat Student Daftari loyihasida ishlatiladi.",
    `Yasalgan sana: ${new Date().toISOString().slice(0, 10)}`,
    "",
  ].join("\n"),
);

const listUrl = new URL("../src/assets/fonts/local-fonts.json", import.meta.url);
const list: { id: string; file: string; label: string }[] = existsSync(listUrl)
  ? JSON.parse(await readFile(listUrl, "utf8"))
  : [];
const record = { id, file, label: `${name} — o'zbek qo'l yozuvi` };
const at = list.findIndex((item) => item.id === id);
if (at >= 0) list[at] = record;
else list.push(record);
await writeFile(listUrl, `${JSON.stringify(list, null, 2)}\n`);

// Manifestni qayta yig'amiz (mavjud shriftlar qayta yuklanmaydi).
const rebuilt = spawnSync(process.execPath, [new URL("./fetch-fonts.ts", import.meta.url).pathname], { stdio: "inherit" });
if (rebuilt.status !== 0) fail("shriftlar manifesti qayta yig'ilmadi");

// Ko'rib chiqish uchun namuna.
const fallback = fontEntry(FALLBACK_FONT_ID);
const fonts: Record<string, Uint8Array> = { [id]: ttf };
if (fallback) fonts[FALLBACK_FONT_ID] = new Uint8Array(await readFile(new URL(`../src/assets/fonts/${fallback.file}`, import.meta.url)));
const preview = await renderNotebook({
  text: "Oʻzbekiston — mening Vatanim! Gʻalaba, sharq, choy, tong.\nMaktabda 2024-yil 5-sentyabr: (a+b)=c, 50% \"aʼlo\"?",
  style: { font: id, paper: "lined", pageFormat: "notebook" },
  fonts,
});
const previewPath = `uz-${id}-namuna.png`;
await writeFile(previewPath, preview.pages[0].png);
console.log(`✓ Shrift tayyor: src/assets/fonts/${file}  (namuna: ${previewPath})`);
