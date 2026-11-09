/**
 * Jadval fayllarini (Excel `.xlsx`, `.csv`, `.tsv`) daftar jadvaliga aylantirish.
 *
 * Natija — dvigatel chizadigan LaTeX `tabular` matni (chegara chiziqlari
 * bilan). `.xlsx` — ZIP ichidagi XML: tashqi kutubxonasiz, Node'ning `zlib`
 * moduli bilan o'qiladi (birinchi varaq, matn va sonlar).
 */
import { inflateRawSync } from "node:zlib";

/** Bitta jadvalda ko'pi bilan shuncha ustun (daftar kengligiga sig'ishi uchun). */
export const MAX_TABLE_COLUMNS = 8;

/* ------------------------------------------------------------------ */
/* CSV                                                                 */
/* ------------------------------------------------------------------ */

/** CSV/TSV: ajratuvchi (vergul, nuqtali vergul, tab) o'zi aniqlanadi, qo'shtirnoqlar hisobga olinadi. */
export function parseCsv(text: string): string[][] {
  const clean = text.replace(/^﻿/, "").replace(/\r\n?/g, "\n");
  const firstLine = clean.split("\n")[0] ?? "";
  const counts = [",", ";", "\t"].map((d) => ({ d, n: firstLine.split(d).length }));
  const delimiter = counts.sort((a, b) => b.n - a.n)[0].d;
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < clean.length; i += 1) {
    const ch = clean[i];
    if (quoted) {
      if (ch === '"' && clean[i + 1] === '"') {
        cell += '"';
        i += 1;
      } else if (ch === '"') quoted = false;
      else cell += ch;
      continue;
    }
    if (ch === '"') quoted = true;
    else if (ch === delimiter) {
      row.push(cell);
      cell = "";
    } else if (ch === "\n") {
      row.push(cell);
      rows.push(row);
      row = [];
      cell = "";
    } else cell += ch;
  }
  if (cell.length > 0 || row.length > 0) {
    row.push(cell);
    rows.push(row);
  }
  return trimTable(rows);
}

/* ------------------------------------------------------------------ */
/* XLSX                                                                */
/* ------------------------------------------------------------------ */

/** ZIP arxivdan fayllarni o'qiydi (markaziy katalog orqali). */
function unzip(bytes: Uint8Array): Map<string, Uint8Array> {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  let eocd = -1;
  for (let i = bytes.length - 22; i >= Math.max(0, bytes.length - 65557); i -= 1) {
    if (view.getUint32(i, true) === 0x06054b50) {
      eocd = i;
      break;
    }
  }
  if (eocd < 0) throw new Error("Excel fayli o'qilmadi (ZIP emas).");
  const count = view.getUint16(eocd + 10, true);
  let offset = view.getUint32(eocd + 16, true);
  const files = new Map<string, Uint8Array>();
  const decoder = new TextDecoder();
  for (let n = 0; n < count; n += 1) {
    if (view.getUint32(offset, true) !== 0x02014b50) break;
    const method = view.getUint16(offset + 10, true);
    const compressed = view.getUint32(offset + 20, true);
    const nameLength = view.getUint16(offset + 28, true);
    const extraLength = view.getUint16(offset + 30, true);
    const commentLength = view.getUint16(offset + 32, true);
    const local = view.getUint32(offset + 42, true);
    const name = decoder.decode(bytes.subarray(offset + 46, offset + 46 + nameLength));
    const localName = view.getUint16(local + 26, true);
    const localExtra = view.getUint16(local + 28, true);
    const start = local + 30 + localName + localExtra;
    const data = bytes.subarray(start, start + compressed);
    if (method === 0) files.set(name, data);
    else if (method === 8) files.set(name, new Uint8Array(inflateRawSync(data)));
    offset += 46 + nameLength + extraLength + commentLength;
  }
  return files;
}

function xmlText(value: string): string {
  return value
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&apos;/g, "'")
    .replace(/&#(\d+);/g, (_, code) => String.fromCodePoint(Number(code)))
    .replace(/&amp;/g, "&");
}

/** «B3» → ustun indeksi (0 dan). */
function columnIndex(ref: string): number {
  const letters = /^[A-Z]+/.exec(ref)?.[0] ?? "A";
  let index = 0;
  for (const ch of letters) index = index * 26 + (ch.charCodeAt(0) - 64);
  return index - 1;
}

/** Sonni daftarga yarasha ko'rinishda: ortiqcha kasr xonalari kesiladi. */
function formatNumber(raw: string): string {
  const value = Number(raw);
  if (!Number.isFinite(value)) return raw;
  if (Number.isInteger(value)) return String(value);
  return String(Number(value.toPrecision(6))).replace(".", ",");
}

/** Excel (`.xlsx`) faylining birinchi varag'i. */
export function parseXlsx(bytes: Uint8Array): string[][] {
  const files = unzip(bytes);
  const decoder = new TextDecoder();
  const read = (name: string) => {
    const data = files.get(name);
    return data ? decoder.decode(data) : "";
  };
  const shared: string[] = [];
  for (const item of read("xl/sharedStrings.xml").matchAll(/<si>([\s\S]*?)<\/si>/g)) {
    const parts = [...item[1].matchAll(/<t[^>]*>([\s\S]*?)<\/t>/g)].map((m) => xmlText(m[1]));
    shared.push(parts.join(""));
  }
  // Birinchi varaq: workbook tartibidagi birinchi sheet.
  const sheetName =
    [...files.keys()].filter((name) => /^xl\/worksheets\/sheet\d+\.xml$/.test(name)).sort((a, b) => {
      const na = Number(/sheet(\d+)/.exec(a)?.[1] ?? 0);
      const nb = Number(/sheet(\d+)/.exec(b)?.[1] ?? 0);
      return na - nb;
    })[0] ?? "";
  const sheet = read(sheetName);
  if (!sheet) throw new Error("Excel faylida varaq topilmadi.");
  const rows: string[][] = [];
  for (const rowMatch of sheet.matchAll(/<row[^>]*?(?:\/>|>([\s\S]*?)<\/row>)/g)) {
    const row: string[] = [];
    for (const cellMatch of (rowMatch[1] ?? "").matchAll(/<c\b([^>]*?)(?:\/>|>([\s\S]*?)<\/c>)/g)) {
      const attrs = cellMatch[1];
      const inner = cellMatch[2] ?? "";
      const ref = /\br="([A-Z]+\d+)"/.exec(attrs)?.[1] ?? "";
      const type = /\bt="(\w+)"/.exec(attrs)?.[1] ?? "";
      const value = /<v>([\s\S]*?)<\/v>/.exec(inner)?.[1];
      let text = "";
      if (type === "s" && value !== undefined) text = shared[Number(value)] ?? "";
      else if (type === "inlineStr") text = [...inner.matchAll(/<t[^>]*>([\s\S]*?)<\/t>/g)].map((m) => xmlText(m[1])).join("");
      else if (type === "b") text = value === "1" ? "ha" : "yo'q";
      else if (value !== undefined) text = type === "str" ? xmlText(value) : formatNumber(value);
      const col = ref ? columnIndex(ref) : row.length;
      while (row.length < col) row.push("");
      row[col] = text;
    }
    rows.push(row);
  }
  return trimTable(rows);
}

/** Bo'sh qator va ustunlarni olib tashlaydi, qatorlarni bir xil uzunlikka keltiradi. */
function trimTable(rows: string[][]): string[][] {
  const kept = rows.map((row) => row.map((cell) => cell.trim())).filter((row) => row.some((cell) => cell.length > 0));
  const width = Math.max(0, ...kept.map((row) => row.length));
  const used = Array.from({ length: width }, (_, c) => kept.some((row) => (row[c] ?? "").length > 0));
  return kept.map((row) => used.map((on, c) => (on ? row[c] ?? "" : null)).filter((cell): cell is string => cell !== null));
}

/* ------------------------------------------------------------------ */
/* LaTeX                                                               */
/* ------------------------------------------------------------------ */

/** Katak matni: formula (`$…$` yoki `\…`) o'z holida, oddiy matndagi maxsus belgilar ekranlanadi. */
function cellLatex(value: string): string {
  if (/^\$.*\$$/.test(value)) return value.slice(1, -1);
  if (value.includes("\\")) return value;
  return value.replace(/([&%#_^{}$])/g, "\\$1");
}

/**
 * Jadvalni LaTeX `tabular` qiladi (barcha chegara chiziqlari bilan).
 * Ustunlar ko'p bo'lsa — birinchi `MAX_TABLE_COLUMNS` tasi olinadi.
 */
export function toTabular(rows: string[][]): string {
  const columns = Math.min(MAX_TABLE_COLUMNS, Math.max(1, ...rows.map((row) => row.length)));
  const numeric = (c: number) => rows.slice(1).every((row) => !row[c] || /^[-+]?\d+([.,]\d+)?%?$/.test(row[c]));
  const spec = `|${Array.from({ length: columns }, (_, c) => (numeric(c) ? "c" : "l")).join("|")}|`;
  const body = rows
    .map((row) => Array.from({ length: columns }, (_, c) => cellLatex(row[c] ?? "")).join(" & "))
    .join(" \\\\ \\hline ");
  return `\\begin{tabular}{${spec}}\\hline ${body} \\\\ \\hline\\end{tabular}`;
}

/** Fayl turini aniqlab, jadvalni o'qiydi. */
export function readTableFile(bytes: Uint8Array, filename: string): string[][] {
  const lower = filename.toLowerCase();
  if (lower.endsWith(".xlsx") || (bytes[0] === 0x50 && bytes[1] === 0x4b)) return parseXlsx(bytes);
  if (lower.endsWith(".xls")) throw new Error("Eski .xls formati qo'llab-quvvatlanmaydi — faylni .xlsx yoki .csv qilib saqlang.");
  return parseCsv(new TextDecoder().decode(bytes));
}
