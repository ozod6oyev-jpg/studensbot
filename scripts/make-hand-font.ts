/**
 * Yo'l-yo'l varaqqa yozilgan qo'lyozma namunasidan **ulangan yozuv** shriftini yasaydi:
 *
 *   bun run hand:make -- --id malika --name "Malika" \
 *     --alphabet "a b d e f g h i j k l m n o|p q r s t u v x y z ŏ ğ sh ch ng ʼ" \
 *     --words "salom manfaatli iymon|avtomat nutq ohang" surat.jpg
 *
 * `--alphabet` — alifbo qatorlari (harflar alohida yozilgan), `--words` — so'z
 * qatorlari (harflar ulab yozilgan); qatorlar «|» bilan ajratiladi, tartibi
 * suratdagidek. Surat JPEG, PNG yoki HEIC (iPhone/Samsung) bo'lishi mumkin.
 *
 * Natija: src/assets/fonts/uz-<id>.ttf, kutubxona yozuvi va ko'rib chiqish
 * uchun namuna rasm (asl so'zlar yangi shriftda).
 */
import { existsSync, mkdtempSync } from "node:fs";
import { readFile, writeFile } from "node:fs/promises";
import { spawnSync } from "node:child_process";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { buildHandFont, extractHand } from "../src/lib/handwriting/handcopy/build";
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
const alphabet = (option("alphabet") ?? "").split("|").map((line) => line.trim()).filter(Boolean);
const words = (option("words") ?? "").split("|").map((line) => line.trim()).filter(Boolean);
const replace = args.includes("--replace");
const photo = args.find((arg) => !arg.startsWith("--"));

function fail(message: string): never {
  console.error(`XATO: ${message}`);
  process.exit(1);
}
if (!id || !/^[a-z0-9]{3,24}$/.test(id)) fail("--id kerak: 3–24 ta kichik lotin harfi yoki raqam");
if (!name) fail("--name kerak");
if (alphabet.length === 0) fail("--alphabet kerak (alifbo qatorlari «|» bilan)");
if (!photo || !existsSync(photo)) fail("namuna surati topilmadi");
if (fontEntry(id) && !replace) fail(`«${id}» allaqachon bor — almashtirish uchun --replace`);

// HEIC → JPEG (telefon surati).
let path = photo;
if (/\.hei[cf]$/i.test(photo)) {
  const out = join(mkdtempSync(join(tmpdir(), "hand-")), "surat.jpg");
  const converted = spawnSync("heif-convert", ["-q", "92", photo, out], { stdio: "ignore" });
  if (converted.status !== 0 || !existsSync(out)) fail("HEIC suratni o'qib bo'lmadi (heif-convert kerak) — JPEG yuboring");
  path = out;
}

const report = extractHand(decodeSampleImage(new Uint8Array(await readFile(path)), 3000), { alphabet, words });
console.log(`✓ qiyalik ${report.slantDeg.toFixed(1)}°, x-balandlik ${report.xHeightPx.toFixed(0)} px, ${report.variants.length} ta variant`);
console.log(`  ${Object.entries(report.counts).map(([ch, n]) => `${ch}:${n}`).join(" ")}`);
for (const warning of report.warnings) console.log(`  ⚠️ ${warning}`);
const missing = [..."abdefghijklmnopqrstuvxyz"].filter((ch) => !report.counts[ch]);
if (missing.length > 0) fail(`harflar topilmadi: ${missing.join(" ")}`);

const file = `uz-${id}.ttf`;
const ttf = buildHandFont(report, `${name} Uzbek Hand`);
await writeFile(new URL(`../src/assets/fonts/${file}`, import.meta.url), ttf);
await writeFile(
  new URL(`../src/assets/fonts/licenses/${id}.txt`, import.meta.url),
  `${name} — o'zbek qo'l yozuvi (ulangan yozuv).\n\nShrift ${name} qo'l yozuvi namunasidan yasalgan va egasining roziligi bilan\nfaqat Student Daftari loyihasida ishlatiladi.\nYasalgan sana: ${new Date().toISOString().slice(0, 10)}\n`,
);
const listUrl = new URL("../src/assets/fonts/local-fonts.json", import.meta.url);
const list: { id: string; file: string; label: string }[] = existsSync(listUrl) ? JSON.parse(await readFile(listUrl, "utf8")) : [];
const record = { id, file, label: `${name} — o'zbek qo'l yozuvi` };
const at = list.findIndex((item) => item.id === id);
if (at >= 0) list[at] = record;
else list.push(record);
await writeFile(listUrl, `${JSON.stringify(list, null, 2)}\n`);

const rebuilt = spawnSync(process.execPath, [new URL("./fetch-fonts.ts", import.meta.url).pathname], { stdio: "ignore" });
if (rebuilt.status !== 0) fail("shriftlar manifesti qayta yig'ilmadi");

const fallback = fontEntry(FALLBACK_FONT_ID);
const fonts: Record<string, Uint8Array> = { [id]: ttf };
if (fallback) fonts[FALLBACK_FONT_ID] = new Uint8Array(await readFile(new URL(`../src/assets/fonts/${fallback.file}`, import.meta.url)));
const preview = await renderNotebook({
  text: `${words.join("\n")}\n\nbugun maktabda oʻqituvchi bizga\nyangi dars oʻtdi, gʻoyat qiziq edi.`,
  style: { font: id, paper: "lined", pageFormat: "notebook", fontSize: 46 },
  fonts,
});
await writeFile(`uz-${id}-namuna.png`, preview.pages[0].png);
console.log(`✓ Shrift tayyor: src/assets/fonts/${file}  (namuna: uz-${id}-namuna.png)`);
