/**
 * Telegram Mini App (WebApp) yordamchilari.
 *
 * Studio sahifasi ikki xil rejimda ishlaydi:
 *  1. oddiy brauzerda — natija faqat shu yerda ko'rinadi va yuklab olinadi;
 *  2. Telegram ichida (Mini App) — natijani `initData` bilan botga yuborib,
 *     to'g'ridan-to'g'ri chatga qaytarish mumkin.
 *
 * Bu fayl SDK'ga bog'liq emas: Telegram skripti (`telegram-web-app.js`) sahifa
 * ochilganda `window.Telegram.WebApp` ni o'zi yaratadi. Skript ulanmagan bo'lsa
 * (oddiy brauzer), hamma funksiya xavfsiz `null`/`false` qaytaradi.
 */
import { fontEntry } from "@/lib/handwriting/fonts.generated";
import { INK_OPTIONS, PAGE_FORMAT_OPTIONS, PAPER_OPTIONS } from "@/lib/handwriting/options";
import type {
  InkColor,
  NotebookStyle,
  PageFormat,
  PageSide,
  PaperType,
  PersonalStyle,
} from "@/lib/handwriting/types";

/* ------------------------------------------------------------------ */
/* SDK tiplari (kerakli qismi)                                          */
/* ------------------------------------------------------------------ */

export interface TelegramWebAppUser {
  id: number;
  first_name?: string;
  last_name?: string;
  username?: string;
  language_code?: string;
  photo_url?: string;
  is_premium?: boolean;
}

export interface TelegramInitDataUnsafe {
  query_id?: string;
  user?: TelegramWebAppUser;
  auth_date?: number;
  hash?: string;
}

export interface TelegramThemeParams {
  bg_color?: string;
  text_color?: string;
  hint_color?: string;
  link_color?: string;
  button_color?: string;
  button_text_color?: string;
  secondary_bg_color?: string;
  header_bg_color?: string;
}

export interface TelegramHapticFeedback {
  impactOccurred(style: "light" | "medium" | "heavy" | "rigid" | "soft"): void;
  notificationOccurred(type: "error" | "success" | "warning"): void;
  selectionChanged(): void;
}

export interface TelegramWebApp {
  initData: string;
  initDataUnsafe: TelegramInitDataUnsafe;
  version: string;
  platform: string;
  colorScheme: "light" | "dark";
  themeParams: TelegramThemeParams;
  viewportHeight?: number;
  isExpanded?: boolean;
  ready(): void;
  expand(): void;
  /** Vertikal surish bilan yopishni o'chiradi (Bot API 7.7+). */
  disableVerticalSwipes?(): void;
  close(): void;
  openLink?(url: string): void;
  showAlert?(message: string, callback?: () => void): void;
  setHeaderColor?(color: string): void;
  setBackgroundColor?(color: string): void;
  onEvent?(event: string, handler: () => void): void;
  offEvent?(event: string, handler: () => void): void;
  HapticFeedback?: TelegramHapticFeedback;
}

declare global {
  interface Window {
    Telegram?: { WebApp?: TelegramWebApp };
  }
}

/* ------------------------------------------------------------------ */
/* Aniqlash                                                             */
/* ------------------------------------------------------------------ */

/** Telegram WebApp obyekti (Mini App ichida bo'lmasa `null`). */
export function getTelegramWebApp(): TelegramWebApp | null {
  if (typeof window === "undefined") return null;
  return window.Telegram?.WebApp ?? null;
}

/**
 * Sahifa Telegram Mini App sifatida ochilganmi.
 *
 * Faqat `initData` mavjud bo'lsa `true`: aynan shu satr botga yuboriladi va
 * bot uni token bilan tekshirib, chat ID'ni aniqlaydi.
 */
export function isMiniApp(): boolean {
  const app = getTelegramWebApp();
  return typeof app?.initData === "string" && app.initData.length > 0;
}

/** Mini App ichidagi foydalanuvchi ismi (faqat ko'rsatish uchun). */
export function miniAppUserName(): string | null {
  const user = getTelegramWebApp()?.initDataUnsafe?.user;
  if (!user) return null;
  const full = [user.first_name, user.last_name].filter(Boolean).join(" ");
  return full || user.username || null;
}

/* ------------------------------------------------------------------ */
/* Chatga yuborish                                                      */
/* ------------------------------------------------------------------ */

/**
 * Botning Mini App manzili. Sahifa va bot odatda bitta domenda turadi
 * (nginx `/mini-app/` yo'lini bot portiga proxy qiladi), shuning uchun
 * standart qiymat — nisbiy yo'l. Boshqa domendagi bot uchun:
 * `VITE_MINI_APP_ENDPOINT=https://bot.example.com/mini-app/send`
 */
export const MINI_APP_ENDPOINT =
  (import.meta.env.VITE_MINI_APP_ENDPOINT as string | undefined)?.trim() || "/mini-app/send";

/**
 * Holat so'rovi manzili: chatdagi daftarlar ro'yxati va tanlangan daftarning
 * joriy yozish joyi. Boshqa domendagi bot uchun:
 * `VITE_MINI_APP_STATE_ENDPOINT=https://bot.example.com/mini-app/state`
 */
export const MINI_APP_STATE_ENDPOINT =
  (import.meta.env.VITE_MINI_APP_STATE_ENDPOINT as string | undefined)?.trim() ||
  "/mini-app/state";

/**
 * Daftar amallari manzili (yaratish, nomlash, o'chirish, orqaga qaytarish,
 * PDF kitob). Boshqa domendagi bot uchun:
 * `VITE_MINI_APP_NOTEBOOK_ENDPOINT=https://bot.example.com/mini-app/notebook`
 */
export const MINI_APP_NOTEBOOK_ENDPOINT =
  (import.meta.env.VITE_MINI_APP_NOTEBOOK_ENDPOINT as string | undefined)?.trim() ||
  "/mini-app/notebook";

/**
 * Shaxsiy uslub manzili (namunani o'lchash, uslubni yoqish/o'chirish).
 * Boshqa domendagi bot uchun:
 * `VITE_MINI_APP_STYLE_ENDPOINT=https://bot.example.com/mini-app/style`
 */
export const MINI_APP_STYLE_ENDPOINT =
  (import.meta.env.VITE_MINI_APP_STYLE_ENDPOINT as string | undefined)?.trim() ||
  "/mini-app/style";

/**
 * Yuboriladigan matnning eng katta uzunligi.
 *
 * Botdagi `MAX_MINI_APP_CHARS` bilan **bir xil** bo'lishi kerak: chegaradan uzun
 * matnni bot 400 bilan rad etadi (jimgina qisqartirilmaydi), shuning uchun
 * Studio ham tugmani o'chirib, sababini shu yerda aytadi.
 * `check:mini-app` ikkala qiymat mos kelishini tekshiradi.
 */
export const MINI_APP_TEXT_LIMIT = 4000;

export interface MiniAppSendPayload {
  /** Daftarga yoziladigan matn. */
  text: string;
  /** Studio'dagi sozlamalar — bot ularni saqlab, o'sha uslubda yozadi. */
  style?: Partial<NotebookStyle>;
  /** Qaysi daftarga yozish (bo'lmasa — botdagi ochiq daftar). */
  notebookId?: string;
  /** Nechanchi qatordan yozish (1 dan boshlab). */
  startLine?: number;
  /** `false` — faqat daftarga saqlash, chatga hech narsa yuborilmaydi. */
  deliver?: boolean;
}

/* ------------------------------------------------------------------ */
/* Uslubni tekshirish (botdan kelgan ma'lumot ishonchsiz)               */
/* ------------------------------------------------------------------ */

/**
 * Sonni xavfsiz oraliqqa keltiradi (chetdagi qiymat qabul qilinadi).
 *
 * Botdan kelgan uslub chat sozlamalaridan o'qiladi: eski versiyada saqlangan
 * yoki qo'lda tahrirlangan faylda kutilmagan qiymat bo'lishi mumkin. Bunday
 * qiymat bilan varaqa chizish yoki qatorlar ro'yxatini tayyorlash cheksiz
 * davom etishi mumkin (`linesPerPageFor()` `lineGap` ga bo'ladi), shuning uchun
 * oraliqdan tashqari son rad etilmaydi — chetga qisqartiriladi.
 *
 * Oraliqlar botdagi `sanitizeStudioStyle()` bilan **bir xil**: shunda bot
 * saqlagan uslub Studio'da aynan o'sha ko'rinishda chiziladi.
 */
function clampNumber(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, Math.round(value)));
}

/** Kasr sonlar uchun: yumaloqlamasdan chegaraga qisqartiradi. */
function clampFraction(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

/** Shrift o'lchami, qator oralig'i va chegara — botdagi qiymatlar bilan bir xil. */
const FONT_SIZE_RANGE = [26, 52] as const;
const LINE_GAP_RANGE = [30, 120] as const;
const MARGIN_LEFT_RANGE = [40, 260] as const;

function isPaper(value: unknown): value is PaperType {
  return PAPER_OPTIONS.some((option) => option.id === value);
}

function isInk(value: unknown): value is InkColor {
  return INK_OPTIONS.some((option) => option.id === value);
}

function isPageFormat(value: unknown): value is PageFormat {
  return PAGE_FORMAT_OPTIONS.some((option) => option.id === value);
}

function isPageSide(value: unknown): value is PageSide {
  return value === "recto" || value === "verso";
}

/** Shaxsiy uslub o'lchovlari (namunadan hisoblangan) — barchasi sonlar. */
function sanitizePersonal(raw: unknown): PersonalStyle | undefined {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return undefined;
  const input = raw as Record<string, unknown>;
  if (typeof input.baseFont !== "string") return undefined;

  // Oraliqlar `calibrate.ts` namunadan hisoblagan qiymatlardan biroz kengroq —
  // haqiqiy namuna hech qachon chetga chiqmaydi, buzuq qiymat esa qisqartiriladi.
  const ranges = {
    slant: [-30, 30],
    stretch: [0.6, 1.6],
    weight: [0.5, 2.2],
    tracking: [0.6, 1.6],
    wobble: [0, 1],
    drift: [0, 10],
    sizeScale: [0.6, 1.6],
  } as const;
  const keys = Object.keys(ranges) as (keyof typeof ranges)[];
  const numbers: Partial<Record<keyof typeof ranges, number>> = {};
  for (const key of keys) {
    const value = input[key];
    if (typeof value !== "number" || !Number.isFinite(value)) return undefined;
    const [min, max] = ranges[key];
    numbers[key] = clampFraction(value, min, max);
  }
  return { baseFont: input.baseFont, ...numbers } as PersonalStyle;
}

/**
 * Botdan kelgan uslubni xavfsiz o'qish: faqat ma'lum maydonlar qabul qilinadi,
 * notanish yoki buzuq qiymatlar tashlanadi. Shu tufayli Studio eskisi bilan
 * ishlashda davom etadi (bot yangi maydon qo'shsa ham yiqilmaydi).
 */
export function sanitizeStyle(raw: unknown): Partial<NotebookStyle> {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return {};
  const input = raw as Record<string, unknown>;
  const style: Partial<NotebookStyle> = {};

  if (isPaper(input.paper)) style.paper = input.paper;
  if (isInk(input.ink)) style.ink = input.ink;
  if (typeof input.font === "string" && fontEntry(input.font)) style.font = input.font;
  if (typeof input.fontSize === "number" && Number.isFinite(input.fontSize)) {
    style.fontSize = clampNumber(input.fontSize, ...FONT_SIZE_RANGE);
  }
  if (typeof input.lineGap === "number" && Number.isFinite(input.lineGap)) {
    style.lineGap = clampNumber(input.lineGap, ...LINE_GAP_RANGE);
  }
  if (typeof input.marginLeft === "number" && Number.isFinite(input.marginLeft)) {
    style.marginLeft = clampNumber(input.marginLeft, ...MARGIN_LEFT_RANGE);
  }
  if (typeof input.marginLine === "boolean") style.marginLine = input.marginLine;
  if (typeof input.wobble === "number" && Number.isFinite(input.wobble)) {
    style.wobble = clampFraction(input.wobble, 0, 1);
  }
  if (typeof input.seed === "number" && Number.isFinite(input.seed)) {
    style.seed = clampNumber(Math.floor(input.seed), 0, 999_999);
  }
  if (typeof input.mathMode === "boolean") style.mathMode = input.mathMode;
  if (isPageFormat(input.pageFormat)) style.pageFormat = input.pageFormat;
  // `startSide` — betning tomoni: chegara chapda (recto) yoki o'ngda (verso).
  if (isPageSide(input.startSide)) style.startSide = input.startSide;
  const personal = sanitizePersonal(input.personal);
  if (personal) style.personal = personal;

  return style;
}

/* ------------------------------------------------------------------ */
/* Daftarlar va yozish joyi (Mini App'da tanlash uchun)                 */
/* ------------------------------------------------------------------ */

/** Mini App'dan chaqiriladigan daftar amali (botdagi tugmalar bilan bir xil). */
export type MiniAppNotebookAction =
  | "create"
  | "rename"
  | "remove"
  | "undo"
  | "book"
  /** Bitta betdagi yozuvni o'chirish (kitob ko'rinishidan). */
  | "clearSide"
  /** Betlar/qatorlar/so'zlar bo'yicha oraliqni o'chirish. */
  | "deleteRange"
  /** Yozilgan betlarni joriy uslubda (shrift, o'lcham, siyoh) qayta yozish. */
  | "restyle";

/** O'chirish oralig'ining bir nuqtasi (hammasi 1 dan boshlanadi). */
export interface MiniAppPoint {
  /** Bet indeksi (0 dan boshlanadi). */
  side: number;
  /** Qator raqami (1 dan). */
  line: number;
  /** Qatordagi so'z raqami (1 dan). */
  word: number;
}

/** `manageNotebook()` uchun so'rov: amal va unga kerakli maydonlar. */
export interface MiniAppNotebookPayload {
  action: MiniAppNotebookAction;
  /** Qaysi daftar ustida ish bajariladi (`create` uchun shart emas). */
  notebookId?: string;
  /** Yangi nom (`create`/`rename`). */
  title?: string;
  /** Yangi daftar varaqlari soni (`create`): 12/36/48/96. */
  sheets?: number;
  /** Yangi daftar qog'ozi (`create`): `lined`/`grid`/`plain`. */
  paper?: PaperType;
  /** Qaysi betdagi yozuv o'chiriladi (`clearSide`): 0 dan boshlanadi. */
  sideIndex?: number;
  /** Oraliq boshlanishi (`deleteRange`). */
  from?: MiniAppPoint;
  /** Oraliq tugashi (`deleteRange`). */
  to?: MiniAppPoint;
  /** `restyle`: qo'llanadigan uslub (Studio'dagi joriy sozlamalar). */
  style?: Partial<NotebookStyle>;
  /** `restyle`: qaysi betlar (berilmasa — butun daftar). */
  sideIndexes?: number[];
}

export interface MiniAppNotebookResult {
  ok: boolean;
  /** Foydalanuvchiga ko'rsatiladigan qisqa xabar (xato bo'lsa ham shu). */
  message: string;
  /** Yaratilgan/o'zgargan daftar id'si — uni tanlab qo'yish uchun. */
  notebookId?: string | null;
  title?: string | null;
}

/** Chatdagi bitta daftar — Mini App ro'yxati uchun qisqa ko'rinish. */
export interface MiniAppNotebook {
  id: string;
  title: string;
  /** Varaq soni (12/36/48/96). */
  sheets: number;
  paper: PaperType;
  /** Band qilingan betlar soni. */
  usedSides: number;
  /** Jami betlar soni (`sheets * 2`). */
  capacity: number;
  /** Botda ochiq (faol) daftarmi. */
  active: boolean;
}

/** Daftardagi bitta bet (Studio uni ko'rsatadi): matn va shu betning uslubi. */
export interface MiniAppPreviousSide {
  index: number;
  text: string;
  style?: Partial<NotebookStyle>;
}

/**
 * Tanlangan daftarning joriy beti: shu betdan keyingi yozuv davom etadi.
 * `text` — betdagi mavjud matn (Studio uni chizib ko'rsatadi), `nextLine` esa
 * taklif qilinadigan boshlanish qatori (1 dan boshlab).
 *
 * `style` va `previous` botning yangiroq versiyasida qo'shilgan — eski javobda
 * bo'lmasligi mumkin, shuning uchun ixtiyoriy.
 */
export interface MiniAppSide {
  sideIndex: number;
  sideCount: number;
  text: string;
  /** Shu betning uslubi (betni o'z qog'ozi va siyohi bilan chizish uchun). */
  style?: Partial<NotebookStyle>;
  /** Yangi bet boshlanayotgan bo'lsa — oxirgi yozilgan bet. */
  previous?: MiniAppPreviousSide | null;
  linesPerPage: number;
  usedLines: number;
  nextLine: number;
  freeLines: number;
}

/**
 * Ochilgan daftardagi bitta bet (kitob ko'rinishining bir tomoni). `style` —
 * shu betning o'z uslubi (chegara tomoni bet indeksiga qarab almashadi).
 */
export interface MiniAppSpreadSide {
  index: number;
  text: string;
  style: Partial<NotebookStyle>;
}

/**
 * Daftarning ochilgan ko'rinishi: chap va o'ng bet muqovadan birlashtirilgan
 * holda. Yozilmagan bet `null` — o'sha tomonda bo'sh varaqa chiziladi.
 */
export interface MiniAppSpread {
  /** Nechanchi ko'rinish (0 dan boshlanadi): `[2k, 2k+1]` betlar jufti. */
  index: number;
  /** Jami ko'rinishlar soni (band betlar bo'yicha). */
  total: number;
  left: MiniAppSpreadSide | null;
  right: MiniAppSpreadSide | null;
  usedSides: number;
  capacity: number;
}

/** Chatdagi saqlangan shaxsiy uslub (qisqa ko'rinish). */
export interface MiniAppStyleInfo {
  id: string;
  name: string;
  baseFont: string;
  summary: string;
  /** Hozir yoqilgan uslubmi. */
  active: boolean;
}

export interface MiniAppState {
  notebooks: MiniAppNotebook[];
  activeId: string | null;
  side: MiniAppSide | null;
  /** Daftar ochiq ko'rinishda — faqat `spreadIndex` so'ralganda keladi. */
  spread: MiniAppSpread | null;
  /** Chatdagi saqlangan uslublar (Mini App'da uslubni almashtirish uchun). */
  styles: MiniAppStyleInfo[];
  /** Yoqilgan uslub id'si (bo'lmasa — `null`). */
  styleId: string | null;
  style: Partial<NotebookStyle>;
}

export interface MiniAppStateResult {
  ok: boolean;
  state?: MiniAppState;
  /** Foydalanuvchiga ko'rsatiladigan qisqa xabar (xato bo'lsa). */
  message?: string;
}

export interface MiniAppSendResult {
  ok: boolean;
  /** `pages` — alohida varaqalar yuborildi, `notebook` — ochiq daftarga yozildi. */
  mode?: "pages" | "notebook";
  pages?: number;
  notebook?: string | null;
  /** Foydalanuvchiga ko'rsatiladigan qisqa xabar. */
  message: string;
}

const SEND_TIMEOUT_MS = 90_000;
/** Holat so'rovi tez bo'lishi kerak: daftar ro'yxati darhol ko'rinadi. */
const STATE_TIMEOUT_MS = 15_000;
/** Daftar amali (PDF kitob ham shu yo'ldan ketadi — chizish uzoq davom etadi). */
const NOTEBOOK_TIMEOUT_MS = 180_000;

/** Chatga yuborish natijasini o'qiladigan xabarga aylantiradi. */
function describeResult(payload: {
  mode?: "pages" | "notebook";
  pages?: number;
  notebook?: string | null;
}): string {
  if (payload.mode === "notebook" && payload.notebook) {
    return `✅ «${payload.notebook}» daftariga yozildi — chatga yuborildi.`;
  }
  if (payload.mode === "notebook") return "✅ Chatdagi ochiq daftarga yozildi.";
  const pages = payload.pages ?? 0;
  return pages > 1 ? `✅ ${pages} varaqa chatga yuborildi.` : "✅ Varaqa chatga yuborildi.";
}

/**
 * Studiodagi matn va sozlamalarni botga yuboradi; bot ularni tekshirib
 * (`initData`), o'sha chatda daftar varaqasini chizib qaytaradi.
 *
 * Xatolar ham natija sifatida qaytariladi — UI'ni yiqitmasligi uchun.
 */
export async function sendToChat(payload: MiniAppSendPayload): Promise<MiniAppSendResult> {
  const app = getTelegramWebApp();
  const initData = app?.initData ?? "";

  if (!initData) {
    return {
      ok: false,
      message:
        "Bu tugma faqat Telegram ichida ishlaydi. Botni ochib, menyudagi «Studio» tugmasi bilan kiring.",
    };
  }

  const text = payload.text.trim();
  if (text.length === 0) {
    return { ok: false, message: "Avval matn yozing — bot uni daftarga ko'chirib beradi." };
  }
  if (text.length > MINI_APP_TEXT_LIMIT) {
    // Bot ham xuddi shu chegarada rad etadi — matn jimgina qisqartirilmaydi.
    return {
      ok: false,
      message: `Matn juda uzun: ${text.length} belgi, chegara — ${MINI_APP_TEXT_LIMIT}. Matnni bo'lib yuboring.`,
    };
  }

  let response: Response;
  try {
    response = await fetch(MINI_APP_ENDPOINT, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        initData,
        text,
        style: payload.style ?? {},
        ...(payload.notebookId ? { notebookId: payload.notebookId } : {}),
        ...(payload.startLine ? { startLine: payload.startLine } : {}),
        ...(payload.deliver === false ? { deliver: false } : {}),
      }),
      signal: AbortSignal.timeout(SEND_TIMEOUT_MS),
    });
  } catch {
    return {
      ok: false,
      message: "Bot serveriga ulanib bo'lmadi. Internetni tekshirib, qaytadan urinib ko'ring.",
    };
  }

  let body: (Partial<MiniAppSendResult> & { error?: string }) | null = null;
  try {
    body = (await response.json()) as Partial<MiniAppSendResult> & { error?: string };
  } catch {
    body = null;
  }

  if (!response.ok || body?.ok !== true) {
    const detail = body?.message ?? body?.error;
    if (response.status === 401 || response.status === 403) {
      return {
        ok: false,
        message: "Telegram ma'lumotlari eskirgan. Studio'ni yopib, botdan qaytadan oching.",
      };
    }
    return { ok: false, message: detail ?? `Yuborilmadi (HTTP ${response.status}).` };
  }

  return {
    ok: true,
    mode: body.mode,
    pages: body.pages,
    notebook: body.notebook,
    message: body.message ?? describeResult(body),
  };
}

/**
 * Chatdagi daftarlar ro'yxatini va tanlangan daftarning joriy joyini so'raydi.
 *
 * `notebookId` berilsa, bot o'sha daftarni ochiq (faol) qilib belgilaydi va
 * uning joriy beti haqida ma'lumot qaytaradi — Studio shu asosda «qaysi
 * qatordan yozamiz?» tanlovini daftar varaqasining o'zida ko'rsatadi.
 *
 * Xatolar ham natija sifatida qaytariladi — UI'ni yiqitmasligi uchun.
 */
export async function fetchNotebookState(
  notebookId?: string | null,
  spreadIndex?: number,
): Promise<MiniAppStateResult> {
  const spreadSide = (raw: unknown): MiniAppSpreadSide | null => {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
    const side = raw as { index?: unknown; text?: unknown; style?: unknown };
    if (typeof side.index !== "number" || !Number.isFinite(side.index)) return null;
    return {
      index: Math.max(0, Math.floor(side.index)),
      text: typeof side.text === "string" ? side.text : "",
      style: sanitizeStyle(side.style),
    };
  };
  const app = getTelegramWebApp();
  const initData = app?.initData ?? "";

  if (!initData) {
    return {
      ok: false,
      message:
        "Daftarlar ro'yxati faqat Telegram ichida ko'rinadi — bot menyusidagi «Studio» tugmasi bilan kiring.",
    };
  }

  let response: Response;
  try {
    response = await fetch(MINI_APP_STATE_ENDPOINT, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        initData,
        ...(notebookId ? { notebookId } : {}),
        ...(typeof spreadIndex === "number" && spreadIndex >= 0
          ? { spreadIndex: Math.floor(spreadIndex) }
          : {}),
      }),
      signal: AbortSignal.timeout(STATE_TIMEOUT_MS),
    });
  } catch {
    return {
      ok: false,
      message: "Bot serveriga ulanib bo'lmadi. Internetni tekshirib, qaytadan urinib ko'ring.",
    };
  }

  type StateBody = Partial<MiniAppState> & { ok?: boolean; error?: string; message?: string };
  let body: StateBody | null = null;
  try {
    body = (await response.json()) as StateBody;
  } catch {
    body = null;
  }

  if (!response.ok || body?.ok !== true) {
    const detail = body?.message ?? body?.error;
    if (response.status === 401 || response.status === 403) {
      return {
        ok: false,
        message: "Telegram ma'lumotlari eskirgan. Studio'ni yopib, botdan qaytadan oching.",
      };
    }
    return { ok: false, message: detail ?? `Daftarlar ro'yxati olinmadi (HTTP ${response.status}).` };
  }

  const notebooks = body?.notebooks;
  const rawStyles = (body as { styles?: unknown } | null)?.styles;
  const styles: MiniAppStyleInfo[] = Array.isArray(rawStyles)
    ? rawStyles.flatMap((entry) => {
        if (!entry || typeof entry !== "object" || Array.isArray(entry)) return [];
        const item = entry as Record<string, unknown>;
        if (typeof item.id !== "string" || typeof item.name !== "string") return [];
        return [
          {
            id: item.id,
            name: item.name,
            baseFont: typeof item.baseFont === "string" ? item.baseFont : "",
            summary: typeof item.summary === "string" ? item.summary : "",
            active: item.active === true,
          },
        ];
      })
    : [];
  const rawSpread = (body as { spread?: unknown } | null)?.spread;
  const spread: MiniAppSpread | null =
    rawSpread && typeof rawSpread === "object" && !Array.isArray(rawSpread)
      ? (() => {
          const input = rawSpread as {
            index?: unknown;
            total?: unknown;
            left?: unknown;
            right?: unknown;
            usedSides?: unknown;
            capacity?: unknown;
          };
          const number = (value: unknown, fallback: number): number =>
            typeof value === "number" && Number.isFinite(value) ? Math.max(0, Math.floor(value)) : fallback;
          return {
            index: number(input.index, 0),
            total: Math.max(1, number(input.total, 1)),
            left: spreadSide(input.left),
            right: spreadSide(input.right),
            usedSides: number(input.usedSides, 0),
            capacity: number(input.capacity, 0),
          };
        })()
      : null;

  return {
    ok: true,
    state: {
      notebooks: Array.isArray(notebooks) ? notebooks : [],
      activeId: typeof body?.activeId === "string" ? body.activeId : null,
      side: body?.side ?? null,
      spread,
      styles,
      styleId: typeof body?.styleId === "string" ? body.styleId : null,
      style: sanitizeStyle(body?.style),
    },
  };
}

/**
 * Chatdagi daftar bilan amal bajaradi: yangi daftar yaratish, nomini
 * almashtirish, o'chirish, oxirgi tahrirni orqaga qaytarish yoki yozilgan
 * betlarni PDF kitob qilib chatga yuborish.
 *
 * Botga faqat `initData` ishonchli ma'lumot; `notebookId` esa tekshiriladi —
 * begona chatning daftari ustida amal bajarilmaydi. Xatolar ham natija
 * sifatida qaytariladi, shuning uchun UI yiqilmaydi.
 */
export async function manageNotebook(
  payload: MiniAppNotebookPayload,
): Promise<MiniAppNotebookResult> {
  const app = getTelegramWebApp();
  const initData = app?.initData ?? "";

  if (!initData) {
    return {
      ok: false,
      message: "Bu tugmalar faqat Telegram ichida ishlaydi. Bot menyusidagi «Studio» tugmasi bilan kiring.",
    };
  }

  let response: Response;
  try {
    response = await fetch(MINI_APP_NOTEBOOK_ENDPOINT, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        initData,
        action: payload.action,
        ...(payload.notebookId ? { notebookId: payload.notebookId } : {}),
        ...(payload.title ? { title: payload.title } : {}),
        ...(payload.sheets ? { sheets: payload.sheets } : {}),
        ...(payload.paper ? { paper: payload.paper } : {}),
        ...(typeof payload.sideIndex === "number" && payload.sideIndex >= 0
          ? { sideIndex: Math.floor(payload.sideIndex) }
          : {}),
        ...(payload.from ? { from: payload.from } : {}),
        ...(payload.to ? { to: payload.to } : {}),
        ...(payload.style ? { style: payload.style } : {}),
        ...(payload.sideIndexes ? { sideIndexes: payload.sideIndexes } : {}),
      }),
      signal: AbortSignal.timeout(NOTEBOOK_TIMEOUT_MS),
    });
  } catch {
    return {
      ok: false,
      message: "Bot serveriga ulanib bo'lmadi. Internetni tekshirib, qaytadan urinib ko'ring.",
    };
  }

  let body: (Partial<MiniAppNotebookResult> & { error?: string }) | null = null;
  try {
    body = (await response.json()) as Partial<MiniAppNotebookResult> & { error?: string };
  } catch {
    body = null;
  }

  if (response.status === 401 || response.status === 403) {
    return {
      ok: false,
      message: "Telegram ma'lumotlari eskirgan. Studio'ni yopib, botdan qaytadan oching.",
    };
  }
  if (!response.ok || body?.ok !== true) {
    return {
      ok: false,
      message: body?.message ?? body?.error ?? `Amal bajarilmadi (HTTP ${response.status}).`,
    };
  }

  return {
    ok: true,
    message: body.message ?? "✅ Bajarildi.",
    notebookId: body.notebookId ?? null,
    title: body.title ?? null,
  };
}

/* ------------------------------------------------------------------ */
/* Shaxsiy uslub (uslubni nusxalash)                                    */
/* ------------------------------------------------------------------ */

/**
 * Mini App'dan chaqiriladigan uslub amali.
 *
 * `measure` — namuna suratlari yuboriladi va bot ularni o'lchab, o'z shrift
 * fayllari bilan solishtirib, eng yaqin qo'lyozmani tanlab, shaxsiy uslub
 * yasaydi (o'lchash ishi to'liq serverda — brauzerda shrift fayllari ham,
 * rasm dekodlash uchun `node:zlib` ham kerak bo'lmaydi).
 * `apply` — saqlangan uslubni yoqish, `remove` — o'chirish.
 */
export type MiniAppStyleAction = "measure" | "apply" | "remove";

export interface MiniAppStylePayload {
  action: MiniAppStyleAction;
  /** `measure`: so'zlar namunasi — JPEG baytlari base64'da (`data:` prefiksisiz). */
  wordsImage?: string;
  /** `measure`: raqamlar namunasi (ixtiyoriy), xuddi shunday base64 JPEG. */
  digitsImage?: string | null;
  /** `measure`: uslub nomi (bo'sh bo'lsa — standart nom). */
  name?: string;
  /** `apply`/`remove`: qaysi uslub. */
  styleId?: string;
}

export interface MiniAppStyleResult {
  ok: boolean;
  message: string;
  /** `measure` natijasi: saqlangan uslub haqida qisqa ma'lumot. */
  styleId?: string | null;
  name?: string | null;
  baseFont?: string | null;
  summary?: string | null;
}

/**
 * Shaxsiy uslub amalini botga yuboradi (o'lchash, yoqish, o'chirish).
 * Xatolar ham natija sifatida qaytariladi — UI yiqilmaydi.
 */
export async function manageStyle(payload: MiniAppStylePayload): Promise<MiniAppStyleResult> {
  const app = getTelegramWebApp();
  const initData = app?.initData ?? "";

  if (!initData) {
    return {
      ok: false,
      message: "Bu bo'lim faqat Telegram ichida ishlaydi. Bot menyusidagi «Studio» tugmasi bilan kiring.",
    };
  }

  let response: Response;
  try {
    response = await fetch(MINI_APP_STYLE_ENDPOINT, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        initData,
        action: payload.action,
        ...(payload.wordsImage ? { wordsImage: payload.wordsImage } : {}),
        ...(payload.digitsImage ? { digitsImage: payload.digitsImage } : {}),
        ...(payload.name ? { name: payload.name } : {}),
        ...(payload.styleId ? { styleId: payload.styleId } : {}),
      }),
      signal: AbortSignal.timeout(NOTEBOOK_TIMEOUT_MS),
    });
  } catch {
    return {
      ok: false,
      message: "Bot serveriga ulanib bo'lmadi. Internetni tekshirib, qaytadan urinib ko'ring.",
    };
  }

  let body: (Partial<MiniAppStyleResult> & { error?: string }) | null = null;
  try {
    body = (await response.json()) as Partial<MiniAppStyleResult> & { error?: string };
  } catch {
    body = null;
  }

  if (response.status === 401 || response.status === 403) {
    return {
      ok: false,
      message: "Telegram ma'lumotlari eskirgan. Studio'ni yopib, botdan qaytadan oching.",
    };
  }
  if (!response.ok || body?.ok !== true) {
    return {
      ok: false,
      message: body?.message ?? body?.error ?? `Amal bajarilmadi (HTTP ${response.status}).`,
    };
  }

  return {
    ok: true,
    message: body.message ?? "✅ Bajarildi.",
    styleId: body.styleId ?? null,
    name: body.name ?? null,
    baseFont: body.baseFont ?? null,
    summary: body.summary ?? null,
  };
}

/* ------------------------------------------------------------------ */
/* Kichik Telegram yordamchilari                                        */
/* ------------------------------------------------------------------ */

/** Native ko'rinish uchun qisqa tebranish (qo'llab-quvvatlanmasa jim o'tadi). */
export function haptic(kind: "success" | "error" | "tap" = "tap"): void {
  const feedback = getTelegramWebApp()?.HapticFeedback;
  if (!feedback) return;
  try {
    if (kind === "tap") feedback.impactOccurred("light");
    else feedback.notificationOccurred(kind);
  } catch {
    // Eski Telegram versiyalarida jim o'tamiz.
  }
}

/** Telegram oynasi ichida ogohlantirish; brauzerda oddiy `alert`. */
export function notify(message: string): void {
  const showAlert = getTelegramWebApp()?.showAlert;
  if (showAlert) {
    showAlert(message);
    return;
  }
  if (typeof window !== "undefined") window.alert(message);
}
