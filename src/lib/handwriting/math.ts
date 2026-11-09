import type { Atom, StrokePath } from "./types";

/**
 * Matematika yozuvi: `\frac{a}{b}`, `\sqrt{x}`, `x^2`, `a_1` va `$...$`
 * ko'rinishidagi ifodalarni odatiy matn qatoriga sig'adigan "atom"larga
 * aylantiradi. Natija oddiy qo'lyozma shrifti bilan chiziladi.
 */

export interface MathFont {
  /** Belgi kengligi (em birligida). */
  advance(ch: string): number;
  /** Belgi chizilishi mumkinmi (shriftda yoki qalam harakatlarida). */
  usable(ch: string): boolean;
  /** Shriftda yo'q, lekin qalam harakatlari kutubxonasida bor. */
  needsSymbol(ch: string): boolean;
}

export interface MathContext {
  font: MathFont;
  warnings: Set<string>;
  /** Katak daftarda katak o'lchami (piksel) — jadval chiziqlari kataklarga tushadi. */
  cell?: number;
}

const LATEX_NAMES: Record<string, string> = {
  alpha: "α",
  beta: "β",
  gamma: "γ",
  delta: "δ",
  epsilon: "ε",
  varepsilon: "ε",
  zeta: "ζ",
  eta: "η",
  theta: "θ",
  iota: "ι",
  kappa: "κ",
  lambda: "λ",
  mu: "μ",
  nu: "ν",
  xi: "ξ",
  pi: "π",
  rho: "ρ",
  sigma: "σ",
  tau: "τ",
  upsilon: "υ",
  phi: "φ",
  chi: "χ",
  psi: "ψ",
  omega: "ω",
  Gamma: "Γ",
  Delta: "Δ",
  Theta: "Θ",
  Lambda: "Λ",
  Pi: "Π",
  Sigma: "Σ",
  Phi: "Φ",
  Psi: "Ψ",
  Omega: "Ω",
  infty: "∞",
  times: "×",
  cdot: "·",
  div: "÷",
  pm: "±",
  mp: "∓",
  le: "≤",
  leq: "≤",
  ge: "≥",
  geq: "≥",
  ne: "≠",
  neq: "≠",
  approx: "≈",
  equiv: "≡",
  sum: "∑",
  prod: "∏",
  int: "∫",
  oint: "∮",
  partial: "∂",
  nabla: "∇",
  in: "∈",
  notin: "∉",
  subset: "⊂",
  subseteq: "⊆",
  cup: "∪",
  cap: "∩",
  emptyset: "∅",
  to: "→",
  rightarrow: "→",
  leftarrow: "←",
  leftrightarrow: "↔",
  Rightarrow: "⇒",
  Leftrightarrow: "⇔",
  angle: "∠",
  perp: "⊥",
  parallel: "∥",
  deg: "°",
  because: "∵",
  therefore: "∴",
  propto: "∝",
  sim: "∼",
  supset: "⊃",
  land: "∧",
  lor: "∨",
  neg: "¬",
  lnot: "¬",
  implies: "⇒",
  iff: "⇔",
  longrightarrow: "→",
  uparrow: "↑",
  downarrow: "↓",
  triangle: "∆",
  bigtriangleup: "∆",
  degree: "°",
  circ: "°",
  ast: "∗",
  star: "∗",
  oplus: "⊕",
  otimes: "⊗",
  iint: "∬",
  varphi: "φ",
  vartheta: "θ",
  varrho: "ρ",
  varsigma: "σ",
  lt: "<",
  gt: ">",
  colon: ":",
  vert: "|",
  mid: "|",
  lbrace: "{",
  rbrace: "}",
  langle: "<",
  rangle: ">",
  percent: "%",
};

/**
 * Funksiya nomlari — oddiy harflar bilan (kursivsiz) yoziladi, argumentdan
 * kichik bo'shliq bilan ajratiladi. O'zbek maktabidagi tg/ctg ham bor.
 */
const FUNCTION_NAMES = new Set([
  "sin", "cos", "tan", "tg", "cot", "ctg", "sec", "csc", "cosec",
  "arcsin", "arccos", "arctan", "arctg", "arccot", "arcctg",
  "sinh", "cosh", "tanh", "coth", "sh", "ch", "th", "cth",
  "log", "ln", "lg", "exp", "det", "dim", "ker", "gcd", "lcm", "sgn", "arg", "rank", "Re", "Im",
  "max", "min", "sup", "inf",
]);

/** Pastki/yuqori indeksi belgining ostiga va ustiga yoziladigan operatorlar. */
const LIMIT_OPERATORS: Record<string, string> = {
  lim: "lim",
  sum: "∑",
  prod: "∏",
  max: "max",
  min: "min",
  sup: "sup",
  inf: "inf",
  bigcup: "∪",
  bigcap: "∩",
};

/** Integrallar: chegaralari belgining yonida (maktab uslubi). */
const INTEGRALS: Record<string, string> = { int: "∫", iint: "∬", oint: "∫" };

const MAX_DEPTH = 8;

/** Indekslar (daraja/pastki indeks) asosiy shriftdan shu nisbatda kichik bo'ladi. */
const SCRIPT_SCALE = 0.62;

function glyphAtom(ch: string, size: number, ctx: MathContext): Atom {
  const width = ctx.font.advance(ch) * size;
  // «·» (ko'paytirish nuqtasi) shriftlarda juda mayda — doim aniq qalam nuqtasi.
  const useSymbol = ch === "·" || ctx.font.needsSymbol(ch);
  return {
    width,
    ascent: 0.72 * size,
    descent: 0.26 * size,
    render(sink, x, baseline, alpha) {
      if (useSymbol) sink.symbol(ch, x, baseline, size, alpha);
      else sink.glyph(ch, x, baseline, size, alpha);
    },
  };
}

function spaceAtom(size: number, factor = 0.32): Atom {
  return {
    width: size * factor,
    ascent: 0,
    descent: 0,
    render() {
      /* bo'shliq hech narsa chizmaydi */
    },
  };
}

/** Kasr: surat ustida, maxraj pastda, orasida qalam bilan chizilgan chiziq. */
function fractionAtom(numerator: Atom, denominator: Atom, size: number): Atom {
  const padding = 0.14 * size;
  const barThickness = Math.max(1.3, 0.05 * size);
  const gap = 0.13 * size;
  const width = Math.max(numerator.width, denominator.width) + padding * 2;
  const axis = 0.3 * size; // chiziqning asosiy chiziqdan balandligi
  const ascent = axis + gap + numerator.descent + numerator.ascent + 0.04 * size;
  const descent = Math.max(0, gap + barThickness / 2 + denominator.ascent + denominator.descent - axis);

  return {
    width,
    ascent,
    descent: descent + 0.04 * size,
    render(sink, x, baseline, alpha) {
      const barY = baseline - axis;
      const numeratorBaseline = barY - gap - numerator.descent;
      const denominatorBaseline = barY + gap + barThickness / 2 + denominator.ascent;
      numerator.render(sink, x + (width - numerator.width) / 2, numeratorBaseline, alpha);
      denominator.render(sink, x + (width - denominator.width) / 2, denominatorBaseline, alpha);
      sink.line(x, barY, x + width, barY, barThickness, alpha);
    },
  };
}

/** Ildiz: qalam bilan chizilgan "tirqish" va ustki chiziq. */
function radicalAtom(body: Atom, size: number, index?: Atom): Atom {
  // Raqamlar va harflarning pastga qismi odatda bo'sh bo'ladi, shuning uchun
  // ustki chiziqni "descent"ning faqat bir qismidan hisoblaymiz — aks holda
  // chiziq matndan ancha balandda qolib ketadi.
  const tickHeight = body.ascent + body.descent * 0.32 + 0.09 * size;
  const tickWidth = tickHeight * 0.5;
  const overline = Math.max(0.08 * size, 0.06 * size);
  const bodyOffset = tickWidth + 0.06 * size;
  const indexWidth = index ? index.width + 0.04 * size : 0;
  const width = bodyOffset + body.width + overline;
  const ascent = tickHeight + 0.06 * size + (index ? 0.16 * size : 0);

  return {
    width: width + indexWidth,
    ascent,
    descent: Math.max(body.descent, tickHeight * 0.16),
    render(sink, x, baseline, alpha) {
      const top = baseline - tickHeight;
      const left = x + indexWidth;
      const thickness = Math.max(1.4, 0.07 * size);
      // Tirqish: matn koordinatalarida chizamiz ("√" ning qo'lda chizilgan shakli).
      const hookTop = { x: left + tickWidth * 0.18, y: baseline - tickHeight * 0.42 };
      const hookBottom = { x: left + tickWidth * 0.5, y: baseline + tickHeight * 0.12 };
      const hookCorner = { x: left + tickWidth, y: top };
      sink.line(hookTop.x, hookTop.y, hookBottom.x, hookBottom.y, thickness, alpha);
      sink.line(hookBottom.x, hookBottom.y, hookCorner.x, hookCorner.y, thickness, alpha);
      sink.line(
        hookCorner.x,
        top,
        hookCorner.x + body.width + overline,
        top,
        thickness * 0.85,
        alpha,
      );
      if (index) index.render(sink, x + 0.02 * size, top + 0.28 * size, alpha);
      body.render(sink, left + bodyOffset, baseline, alpha);
    },
  };
}

/** Daraja (yuqori indeks) va pastki indeks. */
function scriptAtom(base: Atom, script: Atom, isSuper: boolean, size: number): Atom {
  // Baland ifodada (qavs, kasr) daraja uning tepasiga, indeks pastiga suriladi.
  const shift = isSuper ? Math.max(0.4 * size, base.ascent - 0.25 * size) : Math.max(0.18 * size, base.descent - 0.1 * size);
  const width = base.width + Math.max(0, script.width - 0.06 * size);
  return {
    width,
    ascent: isSuper ? Math.max(base.ascent, script.ascent + shift) : base.ascent,
    descent: isSuper ? base.descent : Math.max(base.descent, script.descent + shift),
    render(sink, x, baseline, alpha) {
      base.render(sink, x, baseline, alpha);
      script.render(
        sink,
        x + base.width - 0.03 * size,
        isSuper ? baseline - shift : baseline + shift,
        alpha,
      );
    },
  };
}

/** Ifoda markazi (kasr chizig'i, minus) asosiy chiziqdan shu balandlikda. */
const AXIS = 0.3;

/** Atomni boshqa atom ustiga/ostiga joylash (limit, yig'indi chegaralari). */
function stackAtom(center: Atom, above: Atom | null, below: Atom | null, size: number): Atom {
  const gap = 0.08 * size;
  const width = Math.max(center.width, above?.width ?? 0, below?.width ?? 0);
  const ascent = center.ascent + (above ? gap + above.descent + above.ascent : 0);
  const descent = center.descent + (below ? gap + below.ascent + below.descent : 0);
  return {
    width,
    ascent,
    descent,
    render(sink, x, baseline, alpha) {
      center.render(sink, x + (width - center.width) / 2, baseline, alpha);
      if (above) above.render(sink, x + (width - above.width) / 2, baseline - center.ascent - gap - above.descent, alpha);
      if (below) below.render(sink, x + (width - below.width) / 2, baseline + center.descent + gap + below.ascent, alpha);
    },
  };
}

/** Kattalashtirilgan belgi (∑, ∫), markazi ifoda o'qida. */
function bigGlyphAtom(ch: string, size: number, scale: number, ctx: MathContext): Atom {
  const big = size * scale;
  const inner = glyphAtom(ch, big, ctx);
  // Belgining o'z markazi (asosiy chiziqdan) va ifoda o'qi orasidagi farq.
  const shift = (0.72 - 0.26) / 2 * big - AXIS * size;
  return {
    width: inner.width,
    ascent: inner.ascent - shift,
    descent: inner.descent + shift,
    render(sink, x, baseline, alpha) {
      inner.render(sink, x, baseline + shift, alpha);
    },
  };
}

/** Daraja va pastki indeks birga (`C_n^k`, `x_1^2`, integral chegaralari). */
function subSupAtom(base: Atom, sub: Atom | null, sup: Atom | null, size: number, tight = false): Atom {
  const supShift = Math.max(0.4 * size, base.ascent - 0.25 * size);
  const subShift = Math.max(0.18 * size, tight ? base.descent * 0.85 : 0.18 * size);
  const extra = Math.max(sub?.width ?? 0, sup?.width ?? 0);
  return {
    width: base.width + Math.max(0, extra - 0.04 * size),
    ascent: Math.max(base.ascent, sup ? sup.ascent + supShift : 0),
    descent: Math.max(base.descent, sub ? sub.descent + subShift : 0),
    render(sink, x, baseline, alpha) {
      base.render(sink, x, baseline, alpha);
      const sx = x + base.width - 0.03 * size;
      if (sup) sup.render(sink, sx, baseline - supShift, alpha);
      if (sub) sub.render(sink, tight ? sx - 0.12 * size : sx, baseline + subShift, alpha);
    },
  };
}

type Delimiter = "(" | ")" | "[" | "]" | "{" | "}" | "|" | "‖" | ".";

/**
 * Ichidagi ifoda balandligiga moslashadigan qavs — qalam bilan chiziladi.
 * `ascent`/`descent` — qamraladigan balandlik (asosiy chiziqdan).
 */
function delimiterAtom(kind: Delimiter, ascent: number, descent: number, size: number): Atom {
  if (kind === ".") return { width: 0, ascent, descent, render() {} };
  const top = ascent + 0.04 * size;
  const bottom = descent + 0.04 * size;
  const height = top + bottom;
  const w = Math.min(0.42 * size, Math.max(0.2 * size, height * 0.12));
  const pen = Math.max(1.3, 0.065 * size);
  const width = w + 0.12 * size;
  const left = kind === "(" || kind === "[" || kind === "{";
  return {
    width,
    ascent: top,
    descent: bottom,
    render(sink, x, baseline, alpha) {
      // Qalam koordinatalari: y yuqoriga musbat (strokes() talabi), o'lcham 1 = piksel.
      const yTop = top;
      const yBottom = -bottom;
      const x0 = x + 0.06 * size;
      const x1 = x0 + w;
      const outer = left ? x1 : x0; // qavs uchlari
      const inner = left ? x0 : x1; // qavs qorni
      const paths: StrokePath[] = [];
      const points = (list: [number, number][]): StrokePath => ({ points: list.map(([px, py]) => ({ x: px, y: py })), width: pen });
      if (kind === "(" || kind === ")") {
        const steps = 16;
        const list: [number, number][] = [];
        for (let i = 0; i <= steps; i += 1) {
          const t = i / steps;
          const y = yTop + (yBottom - yTop) * t;
          const bulge = Math.sin(Math.PI * t);
          list.push([outer + (inner - outer) * bulge, y]);
        }
        paths.push(points(list));
      } else if (kind === "[" || kind === "]") {
        paths.push(points([[outer, yTop], [inner, yTop], [inner, yBottom], [outer, yBottom]]));
      } else if (kind === "{" || kind === "}") {
        const mid = (yTop + yBottom) / 2;
        const tip = left ? x0 - 0.02 * size : x1 + 0.02 * size;
        const body = (x0 + x1) / 2;
        paths.push(points([[outer, yTop], [body, yTop - (yTop - mid) * 0.12], [body, mid + (yTop - mid) * 0.18], [tip, mid]]));
        paths.push(points([[tip, mid], [body, mid - (mid - yBottom) * 0.18], [body, yBottom + (mid - yBottom) * 0.12], [outer, yBottom]]));
      } else if (kind === "|") {
        paths.push(points([[(x0 + x1) / 2, yTop], [(x0 + x1) / 2, yBottom]]));
      } else if (kind === "‖") {
        paths.push(points([[x0 + w * 0.3, yTop], [x0 + w * 0.3, yBottom]]));
        paths.push(points([[x0 + w * 0.75, yTop], [x0 + w * 0.75, yBottom]]));
      }
      sink.strokes(paths, 0, baseline, 1, alpha);
    },
  };
}

/** Atomni ikki qavs orasiga oladi (qavslar balandligi ichiga moslanadi). */
function fencedAtom(body: Atom, open: Delimiter, close: Delimiter, size: number): Atom {
  const ascent = Math.max(body.ascent, 0.7 * size);
  const descent = Math.max(body.descent, 0.22 * size);
  const left = delimiterAtom(open, ascent, descent, size);
  const right = delimiterAtom(close, ascent, descent, size);
  return {
    width: left.width + body.width + right.width,
    ascent: left.ascent,
    descent: left.descent,
    render(sink, x, baseline, alpha) {
      left.render(sink, x, baseline, alpha);
      body.render(sink, x + left.width, baseline, alpha);
      right.render(sink, x + left.width + body.width, baseline, alpha);
    },
  };
}

/** Matritsa / sistema / jadval: qatorlar `\\`, ustunlar `&` bilan. */
function gridAtom(cells: Atom[][], size: number, align: "center" | "left", columnGap = 0.7): Atom {
  const columns = Math.max(0, ...cells.map((row) => row.length));
  const widths = Array.from({ length: columns }, (_, c) => Math.max(0, ...cells.map((row) => row[c]?.width ?? 0)));
  const rows = cells.map((row) => ({
    ascent: Math.max(0.62 * size, ...row.map((cell) => cell.ascent)),
    descent: Math.max(0.2 * size, ...row.map((cell) => cell.descent)),
  }));
  const rowGap = 0.22 * size;
  const gap = columnGap * size;
  const total = rows.reduce((sum, row) => sum + row.ascent + row.descent, 0) + rowGap * Math.max(0, rows.length - 1);
  const width = widths.reduce((a, b) => a + b, 0) + gap * Math.max(0, columns - 1);
  // Butun jadval markazi ifoda o'qida.
  const ascent = total / 2 + AXIS * size;
  const descent = total - ascent;
  return {
    width,
    ascent,
    descent,
    render(sink, x, baseline, alpha) {
      let y = baseline - ascent;
      cells.forEach((row, r) => {
        const rowBaseline = y + rows[r].ascent;
        let cx = x;
        for (let c = 0; c < columns; c += 1) {
          const cell = row[c];
          if (cell) cell.render(sink, align === "left" ? cx : cx + (widths[c] - cell.width) / 2, rowBaseline, alpha);
          cx += widths[c] + gap;
        }
        y = rowBaseline + rows[r].descent + rowGap;
      });
    },
  };
}

/**
 * Chegara chiziqli jadval (`tabular`, `array` — `{|c|l|r|}` va `\\hline`).
 *
 * Katak daftarda (`cell` > 0) ustunlar kengligi va qator balandligi katakka
 * karrali qilinadi: jadval chiziqlari daftar kataklari ustidan o'tadi.
 */
function tableAtom(
  cells: Atom[][],
  size: number,
  aligns: ("l" | "c" | "r")[],
  vlines: Set<number>,
  hlines: Set<number>,
  cell: number,
): Atom {
  const columns = Math.max(aligns.length, ...cells.map((row) => row.length));
  const pad = 0.28 * size;
  const snap = (value: number) => (cell > 0 ? Math.max(cell, Math.ceil(value / cell - 0.05) * cell) : value);
  const widths = Array.from({ length: columns }, (_, c) =>
    snap(Math.max(0.6 * size, ...cells.map((row) => row[c]?.width ?? 0)) + pad * 2),
  );
  const rowHeights = cells.map((row) =>
    snap(Math.max(0.62 * size, ...row.map((item) => item.ascent)) + Math.max(0.22 * size, ...row.map((item) => item.descent)) + pad),
  );
  const width = widths.reduce((a, b) => a + b, 0);
  const total = rowHeights.reduce((a, b) => a + b, 0);
  // Jadval tepasi katak chizig'iga tushishi uchun (asosiy chiziq katak chizig'ida)
  // yuqori qism katakka karrali.
  const ascent = cell > 0 ? Math.ceil((total / 2 + AXIS * size) / cell) * cell : total / 2 + AXIS * size;
  const descent = total - ascent;
  return {
    width,
    ascent,
    descent,
    render(sink, x, baseline, alpha) {
      const top = baseline - ascent;
      const pen = Math.max(1.2, 0.05 * size);
      let y = top;
      cells.forEach((row, r) => {
        const height = rowHeights[r];
        // Qator ichidagi asosiy chiziq: pastki chegaradan biroz yuqorida.
        const rowBaseline = y + height - Math.max(0.22 * size, ...row.map((item) => item.descent)) - pad / 2;
        let cx = x;
        for (let c = 0; c < columns; c += 1) {
          const item = row[c];
          if (item) {
            const align = aligns[c] ?? "c";
            const offset = align === "l" ? pad * 1.5 : align === "r" ? widths[c] - pad * 1.5 - item.width : (widths[c] - item.width) / 2;
            item.render(sink, cx + offset, rowBaseline, alpha);
          }
          cx += widths[c];
        }
        y += height;
      });
      // Gorizontal chiziqlar: \hline qayerda bo'lsa (r — shu qator tepasida).
      let edge = top;
      for (let r = 0; r <= cells.length; r += 1) {
        if (hlines.has(r)) sink.line(x, edge, x + width, edge, pen, alpha);
        edge += rowHeights[r] ?? 0;
      }
      let vx = x;
      for (let c = 0; c <= columns; c += 1) {
        if (vlines.has(c)) sink.line(vx, top, vx, top + total, pen, alpha);
        vx += widths[c] ?? 0;
      }
    },
  };
}

/** Ustki belgi: kesma (`\overline{AB}`), vektor strelkasi, qalpoqcha, nuqta. */
function accentAtom(body: Atom, kind: string, size: number): Atom {
  const gap = 0.06 * size;
  const mark = kind === "dot" || kind === "ddot" ? 0.1 * size : 0.16 * size;
  return {
    width: body.width,
    ascent: body.ascent + gap + mark,
    descent: body.descent,
    render(sink, x, baseline, alpha) {
      body.render(sink, x, baseline, alpha);
      const y = baseline - body.ascent - gap - mark / 2;
      const pen = Math.max(1.2, 0.055 * size);
      const left = x + 0.04 * size;
      const right = x + body.width - 0.02 * size;
      const mid = (left + right) / 2;
      if (kind === "overline" || kind === "bar") {
        sink.line(left, y, right, y, pen, alpha);
      } else if (kind === "vec" || kind === "overrightarrow") {
        // Vektor strelkasi harf ustida markazda (kamida 0,45 em uzunlikda).
        const half = Math.max((right - left) / 2, 0.22 * size);
        const start = kind === "vec" ? mid - half : left;
        const end = kind === "vec" ? mid + half : right + 0.06 * size;
        sink.line(start, y, end, y, pen, alpha);
        sink.line(end, y, end - 0.12 * size, y - 0.07 * size, pen, alpha);
        sink.line(end, y, end - 0.12 * size, y + 0.07 * size, pen, alpha);
      } else if (kind === "hat" || kind === "widehat") {
        const half = kind === "hat" ? 0.13 * size : (right - left) / 2;
        sink.line(mid - half, y + 0.06 * size, mid, y - 0.07 * size, pen, alpha);
        sink.line(mid, y - 0.07 * size, mid + half, y + 0.06 * size, pen, alpha);
      } else if (kind === "tilde") {
        const w = 0.16 * size;
        sink.line(mid - w, y + 0.03 * size, mid - w / 3, y - 0.04 * size, pen, alpha);
        sink.line(mid - w / 3, y - 0.04 * size, mid + w / 3, y + 0.04 * size, pen, alpha);
        sink.line(mid + w / 3, y + 0.04 * size, mid + w, y - 0.03 * size, pen, alpha);
      } else if (kind === "dot" || kind === "ddot") {
        const r = 0.045 * size;
        const dots = kind === "dot" ? [mid] : [mid - 0.09 * size, mid + 0.09 * size];
        for (const dx of dots) sink.line(dx - r, y, dx + r, y, r * 2, alpha);
      }
    },
  };
}

/** Oddiy matn (funksiya nomi, `\text{...}`): harflar ketma-ket, bo'shliqlar saqlanadi. */
function textAtom(text: string, size: number, ctx: MathContext): Atom {
  const atoms: Atom[] = [];
  for (const ch of text) {
    if (ch === " ") atoms.push(spaceAtom(size, 0.3));
    else if (ctx.font.usable(ch)) atoms.push(glyphAtom(ch, size, ctx));
  }
  return collapse(atoms.length > 0 ? atoms : [spaceAtom(size, 0)]);
}

/**
 * Fizik birlik: `m/s^2` → m kasr ustida, s² ostida («taqsim» qilib); `kg.m`,
 * `kg*m`, `kg~m` → `kg·m`. Daraja (`^`) va yunon harflari (`\Omega`, `\mu`) ham bor.
 */
function unitAtom(unit: string, ctx: MathContext, size: number, depth: number): Atom {
  const normalize = (part: string) =>
    part
      .trim()
      .replace(/\\cdot/g, "·")
      .replace(/(?<=[\p{L}°)}\d])[.*~](?=[\p{L}\\])/gu, "·")
      .replace(/\s+/g, "·");
  const parts = unit.split("/").map(normalize).filter((part) => part.length > 0);
  const atomOf = (part: string) => collapse(parseSequence(part, 0, ctx, size, depth + 1).atoms);
  if (parts.length === 0) return spaceAtom(size, 0);
  if (parts.length === 1) return atomOf(parts[0]);
  return fractionAtom(atomOf(parts[0]), atomOf(parts.slice(1).join("·")), size * 0.92);
}

/** `_x` va `^y` (istalgan tartibda) — operator chegaralari uchun. */
function parseLimits(
  src: string,
  index: number,
  ctx: MathContext,
  size: number,
): { sub: Atom | null; sup: Atom | null; next: number } {
  let sub: Atom | null = null;
  let sup: Atom | null = null;
  let i = skipSpaces(src, index);
  for (let round = 0; round < 2; round += 1) {
    if (src[i] !== "_" && src[i] !== "^") break;
    const parsed = parseScript(src, i, ctx, size);
    if (!parsed) break;
    if (parsed.isSuper) sup = parsed.script;
    else sub = parsed.script;
    i = skipSpaces(src, parsed.next);
  }
  return { sub, sup, next: i };
}

/** `{...}` ichidagi matnni (xom holda) o'qiydi. */
function rawGroup(src: string, index: number): { text: string; next: number } | null {
  const i = skipSpaces(src, index);
  if (src[i] !== "{") return null;
  const close = findClosing(src, i, "{", "}");
  if (close === -1) return null;
  return { text: src.slice(i + 1, close), next: close + 1 };
}

/** `\left(` … `\right)` uchun qavs belgisi. */
function readDelimiter(src: string, index: number): { kind: Delimiter; next: number } | null {
  const i = skipSpaces(src, index);
  const two = src.slice(i, i + 2);
  if (two === "\\{" ) return { kind: "{", next: i + 2 };
  if (two === "\\}") return { kind: "}", next: i + 2 };
  if (src.startsWith("\\|", i)) return { kind: "‖", next: i + 2 };
  if (src.startsWith("\\lbrace", i)) return { kind: "{", next: i + 7 };
  if (src.startsWith("\\rbrace", i)) return { kind: "}", next: i + 7 };
  if (src.startsWith("\\vert", i)) return { kind: "|", next: i + 5 };
  const ch = src[i];
  if (ch === "(" || ch === ")" || ch === "[" || ch === "]" || ch === "|" || ch === ".") return { kind: ch, next: i + 1 };
  return null;
}

/** `\begin{env}` … `\end{env}` ichidagi kataklar. */
function parseEnvironment(
  src: string,
  index: number,
  env: string,
  ctx: MathContext,
  size: number,
  depth: number,
): { atom: Atom; next: number } | null {
  const endTag = `\\end{${env}}`;
  // Ichma-ich bir xil muhitlar uchun chuqurlikni hisoblaymiz.
  let level = 1;
  let i = index;
  let end = -1;
  while (i < src.length) {
    const nextBegin = src.indexOf(`\\begin{${env}}`, i);
    const nextEnd = src.indexOf(endTag, i);
    if (nextEnd === -1) break;
    if (nextBegin !== -1 && nextBegin < nextEnd) {
      level += 1;
      i = nextBegin + env.length + 8;
      continue;
    }
    level -= 1;
    if (level === 0) {
      end = nextEnd;
      break;
    }
    i = nextEnd + endTag.length;
  }
  if (end === -1) return null;
  let body = src.slice(index, end);
  // `array` / `tabular` ustun tavsifi: `{|c|l|r|}` — tekislash va vertikal chiziqlar.
  let spec: string | null = null;
  if ((env === "array" || env === "tabular") && body.trimStart().startsWith("{")) {
    const group = rawGroup(body, 0);
    if (group) {
      spec = group.text;
      body = body.slice(group.next);
    }
  }
  // \hline — qaysi qator chegarasida gorizontal chiziq borligi.
  const hlines = new Set<number>();
  {
    let rowIndex = 0;
    let braces = 0;
    for (let k = 0; k < body.length; k += 1) {
      if (body[k] === "{") braces += 1;
      else if (body[k] === "}") braces -= 1;
      else if (body.startsWith("\\hline", k)) hlines.add(rowIndex);
      else if (body[k] === "\\" && body[k + 1] === "\\" && braces === 0) {
        rowIndex += 1;
        k += 1;
      }
    }
    body = body.replace(/\\hline/g, "");
  }
  // Qatorlar va kataklarni ajratish (ichki guruhlar ichidagi `&` hisoblanmaydi).
  const rows: string[][] = [[""]];
  let braces = 0;
  for (let k = 0; k < body.length; k += 1) {
    const ch = body[k];
    if (ch === "\\" && body[k + 1] === "\\" && braces === 0) {
      rows.push([""]);
      k += 1;
      continue;
    }
    if (ch === "\\") {
      rows[rows.length - 1][rows[rows.length - 1].length - 1] += ch + (body[k + 1] ?? "");
      k += 1;
      continue;
    }
    if (ch === "{") braces += 1;
    if (ch === "}") braces -= 1;
    if (ch === "&" && braces === 0) {
      rows[rows.length - 1].push("");
      continue;
    }
    rows[rows.length - 1][rows[rows.length - 1].length - 1] += ch;
  }
  const cells = rows
    .filter((row) => row.some((cell) => cell.trim().length > 0))
    .map((row) =>
      row.map((cell) => {
        const atoms = parseSequence(cell.trim(), 0, ctx, size, depth + 1).atoms;
        return atoms.length > 0 ? collapse(atoms) : spaceAtom(size, 0);
      }),
    );
  if (cells.length === 0) return null;
  if (spec !== null && (spec.includes("|") || hlines.size > 0 || env === "tabular")) {
    const aligns: ("l" | "c" | "r")[] = [];
    const vlines = new Set<number>();
    for (const ch of spec.replace(/\s+/g, "")) {
      if (ch === "|") vlines.add(aligns.length);
      else if (ch === "l" || ch === "c" || ch === "r") aligns.push(ch);
      else if (ch === "p") aligns.push("l");
    }
    // Oxirgi qatordan keyingi \hline — jadval pastki chegarasi.
    const rowsCount = cells.length;
    const lines = new Set([...hlines].map((r) => Math.min(r, rowsCount)));
    return { atom: tableAtom(cells, size, aligns, vlines, lines, ctx.cell ?? 0), next: end + endTag.length };
  }
  const isCases = env === "cases" || env === "system" || env === "aligned" || env === "align" || env === "align*";
  const grid = gridAtom(cells, size, isCases ? "left" : "center", isCases ? 0.4 : 0.7);
  const next = end + endTag.length;
  const fences: Record<string, [Delimiter, Delimiter]> = {
    pmatrix: ["(", ")"],
    bmatrix: ["[", "]"],
    Bmatrix: ["{", "}"],
    vmatrix: ["|", "|"],
    Vmatrix: ["‖", "‖"],
    cases: ["{", "."],
    system: ["{", "."],
  };
  const fence = fences[env];
  return { atom: fence ? fencedAtom(grid, fence[0], fence[1], size) : grid, next };
}

function skipSpaces(src: string, index: number): number {
  let i = index;
  while (i < src.length && (src[i] === " " || src[i] === "\t")) i += 1;
  return i;
}

function findClosing(src: string, index: number, open: string, close: string): number {
  let depth = 0;
  for (let i = index; i < src.length; i += 1) {
    const ch = src[i];
    if (ch === "\\") {
      i += 1;
      continue;
    }
    if (ch === open) depth += 1;
    else if (ch === close) {
      depth -= 1;
      if (depth === 0) return i;
    }
  }
  return -1;
}

/** `{...}` guruhini yoki bitta belgini atom sifatida o'qiydi. */
function parseGroup(src: string, index: number, ctx: MathContext, size: number, depth: number): { atom: Atom; next: number } | null {
  let i = skipSpaces(src, index);
  if (i >= src.length) return null;

  if (src[i] === "{") {
    const close = findClosing(src, i, "{", "}");
    if (close === -1) return null;
    const inner = src.slice(i + 1, close);
    const sequence = parseSequence(inner, 0, ctx, size, depth + 1);
    if (sequence.atoms.length === 0) return null;
    const atom: Atom = sequence.atoms.length === 1 ? sequence.atoms[0] : collapse(sequence.atoms);
    return { atom, next: close + 1 };
  }

  if (src[i] === "(") {
    const close = findClosing(src, i, "(", ")");
    if (close === -1) return null;
    const inner = src.slice(i + 1, close);
    const sequence = parseSequence(inner, 0, ctx, size, depth + 1);
    const innerAtom = sequence.atoms.length === 0 ? null : collapse(sequence.atoms);
    const openParen = glyphAtom("(", size, ctx);
    const closeParen = glyphAtom(")", size, ctx);
    const body = innerAtom ?? spaceAtom(size, 0);
    const atom: Atom = {
      width: openParen.width + body.width + closeParen.width,
      ascent: Math.max(openParen.ascent, body.ascent),
      descent: Math.max(openParen.descent, body.descent),
      render(sink, x, baseline, alpha) {
        openParen.render(sink, x, baseline, alpha);
        body.render(sink, x + openParen.width, baseline, alpha);
        closeParen.render(sink, x + openParen.width + body.width, baseline, alpha);
      },
    };
    return { atom, next: close + 1 };
  }

  const atom = parseMathAtom(src, i, ctx, size, depth);
  if (atom) return atom;

  // Oddiy bitta belgi — masalan `x_1`, `b^2` yoki `\frac a b`.
  if (src[i] === "\\") return null;
  if (!ctx.font.usable(src[i])) return null;
  return { atom: glyphAtom(src[i], size, ctx), next: i + 1 };
}

/** Bir nechta atomni bitta bo'lakka birlashtiradi (guruhlar uchun). */
function collapse(atoms: Atom[]): Atom {
  const width = atoms.reduce((sum, atom) => sum + atom.width, 0);
  const ascent = atoms.reduce((max, atom) => Math.max(max, atom.ascent), 0);
  const descent = atoms.reduce((max, atom) => Math.max(max, atom.descent), 0);
  return {
    width,
    ascent,
    descent,
    render(sink, x, baseline, alpha) {
      let cursor = x;
      for (const atom of atoms) {
        atom.render(sink, cursor, baseline, alpha);
        cursor += atom.width;
      }
    },
  };
}

/**
 * `src[index]` dan boshlab matematik ifodani (kasr, ildiz, belgi, `$...$`)
 * o'qishga harakat qiladi. Bo'lmasa `null`.
 */
export function parseMathAtom(
  src: string,
  index: number,
  ctx: MathContext,
  size: number,
  depth = 0,
): { atom: Atom; next: number } | null {
  if (depth > MAX_DEPTH || index >= src.length) return null;
  const ch = src[index];

  if (ch === "$") {
    const close = src.indexOf("$", index + 1);
    if (close === -1) return null;
    const inner = src.slice(index + 1, close);
    const sequence = parseSequence(inner, 0, ctx, size, depth + 1);
    if (sequence.atoms.length === 0) return null;
    return { atom: collapse(sequence.atoms), next: close + 1 };
  }

  if (ch === "\\") {
    const nameMatch = /^\\([a-zA-Z]+)/.exec(src.slice(index));
    if (!nameMatch) {
      // `\{`, `\}` kabi ekranlangan belgilar; `\,` `\;` `\:` `\!` — bo'shliqlar.
      const escaped = src[index + 1];
      const spacing: Record<string, number> = { ",": 0.17, ":": 0.22, ";": 0.28, "!": 0, " ": 0.3 };
      if (escaped !== undefined && spacing[escaped] !== undefined) {
        return { atom: spaceAtom(size, spacing[escaped]), next: index + 2 };
      }
      if (escaped) return { atom: glyphAtom(escaped, size, ctx), next: index + 2 };
      return null;
    }
    const name = nameMatch[1];
    const after = index + nameMatch[0].length;

    if (name === "frac" || name === "dfrac" || name === "tfrac") {
      const numerator = parseGroup(src, after, ctx, size, depth);
      if (!numerator) return null;
      const denominator = parseGroup(src, numerator.next, ctx, size, depth);
      if (!denominator) return null;
      return { atom: fractionAtom(numerator.atom, denominator.atom, size), next: denominator.next };
    }

    if (name === "sqrt") {
      let cursor = after;
      let indexAtom: Atom | undefined;

      // \sqrt[3]{x}
      if (src[cursor] === "[") {
        const close = findClosing(src, cursor, "[", "]");
        if (close !== -1) {
          const inner = src.slice(cursor + 1, close);
          const sequence = parseSequence(inner, 0, ctx, size, depth + 1);
          indexAtom = sequence.atoms.length > 0 ? collapse(sequence.atoms) : undefined;
          cursor = close + 1;
        }
      } else if (src[cursor] === "{") {
        // `\sqrt{3}{x}` ko'rinishidagi indeks: birinchi guruh indeks bo'lishi
        // uchun undan keyin yana bir guruh (ildiz ostidagi ifoda) turishi shart.
        const close = findClosing(src, cursor, "{", "}");
        if (close !== -1 && isNumericIndex(src.slice(cursor + 1, close))) {
          const after = skipSpaces(src, close + 1);
          if (after < src.length && (src[after] === "{" || src[after] === "(")) {
            const sequence = parseSequence(src.slice(cursor + 1, close), 0, ctx, size, depth + 1);
            indexAtom = sequence.atoms.length > 0 ? collapse(sequence.atoms) : undefined;
            cursor = close + 1;
          }
        }
      }

      const body = parseGroup(src, cursor, ctx, size, depth);
      if (!body) return null;
      return { atom: radicalAtom(body.atom, size, indexAtom), next: body.next };
    }

    // Chegarali operatorlar: lim, ∑, ∏, max — chegaralar ostida va ustida.
    if (LIMIT_OPERATORS[name] !== undefined) {
      const op = LIMIT_OPERATORS[name];
      const center = op.length > 1 ? textAtom(op, size, ctx) : bigGlyphAtom(op, size, 1.45, ctx);
      const limits = parseLimits(src, after, ctx, size);
      return { atom: collapse([stackAtom(center, limits.sup, limits.sub, size), spaceAtom(size, 0.12)]), next: limits.next };
    }

    // Integral: katta belgi, chegaralari yonida (tepa va past).
    if (INTEGRALS[name] !== undefined) {
      const sign = bigGlyphAtom(INTEGRALS[name], size, 1.6, ctx);
      const limits = parseLimits(src, after, ctx, size);
      return { atom: collapse([subSupAtom(sign, limits.sub, limits.sup, size, true), spaceAtom(size, 0.1)]), next: limits.next };
    }

    // Funksiyalar: sin, cos, log... (oddiy harflar + kichik bo'shliq).
    if (FUNCTION_NAMES.has(name)) {
      const limits = parseLimits(src, after, ctx, size * 0.9);
      const word = textAtom(name, size, ctx);
      // log_2, sin^2 — indeks yonida (ostida emas).
      const withScripts = limits.sub || limits.sup ? subSupAtom(word, limits.sub, limits.sup, size) : word;
      return { atom: collapse([withScripts, spaceAtom(size, 0.24)]), next: limits.next };
    }
    if (name === "operatorname" || name === "text" || name === "mathrm" || name === "textrm" || name === "mbox") {
      const group = rawGroup(src, after);
      if (!group) return null;
      return { atom: textAtom(group.text, size, ctx), next: group.next };
    }
    if (name === "mathbf" || name === "boldsymbol" || name === "mathit" || name === "mathbb" || name === "mathcal") {
      const group = parseGroup(src, after, ctx, size, depth);
      return group;
    }

    // Bo'shliqlar.
    const spaces: Record<string, number> = { quad: 1, qquad: 2, enspace: 0.5, thinspace: 0.17 };
    if (spaces[name] !== undefined) return { atom: spaceAtom(size, spaces[name]), next: after };

    // Uch nuqta.
    if (name === "cdots" || name === "ldots" || name === "dots" || name === "dotsb" || name === "dotsc") {
      return { atom: textAtom(name === "cdots" ? "···" : "...", size, ctx), next: after };
    }

    // Birikma: \binom{n}{k} — qavs ichida, chiziqsiz.
    if (name === "binom" || name === "dbinom" || name === "tbinom") {
      const top = parseGroup(src, after, ctx, size, depth);
      if (!top) return null;
      const bottom = parseGroup(src, top.next, ctx, size, depth);
      if (!bottom) return null;
      return { atom: fencedAtom(gridAtom([[top.atom], [bottom.atom]], size, "center"), "(", ")", size), next: bottom.next };
    }

    // Ustki belgilar: kesma, vektor, qalpoqcha, nuqta (fizikada hosila).
    const accents = ["overline", "bar", "vec", "overrightarrow", "hat", "widehat", "tilde", "dot", "ddot"];
    if (accents.includes(name)) {
      const body = parseGroup(src, after, ctx, size, depth);
      if (!body) return null;
      return { atom: accentAtom(body.atom, name, size), next: body.next };
    }

    // \left( ... \right): qavslar ichidagi ifoda balandligiga moslashadi.
    if (name === "left") {
      const open = readDelimiter(src, after);
      if (!open) return null;
      // Mos \right ni topish (ichma-ich left/right hisobga olinadi).
      let level = 1;
      let k = open.next;
      while (k < src.length) {
        if (src.startsWith("\\left", k)) {
          level += 1;
          k += 5;
        } else if (src.startsWith("\\right", k)) {
          level -= 1;
          if (level === 0) break;
          k += 6;
        } else k += 1;
      }
      if (level !== 0) return null;
      const inner = parseSequence(src.slice(open.next, k), 0, ctx, size, depth + 1).atoms;
      const close = readDelimiter(src, k + 6);
      if (!close) return null;
      const body = inner.length > 0 ? collapse(inner) : spaceAtom(size, 0);
      return { atom: fencedAtom(body, open.kind, close.kind, size), next: close.next };
    }
    if (name === "right" || name === "big" || name === "Big" || name === "bigg" || name === "Bigg") {
      // Yolg'iz \right yoki \big — qavsning o'zi oddiy belgi bo'lib qoladi.
      return { atom: spaceAtom(size, 0), next: after };
    }

    // Muhitlar: matritsa, determinant, sistema, jadval.
    if (name === "begin") {
      const env = rawGroup(src, after);
      if (!env) return null;
      return parseEnvironment(src, env.next, env.text.trim(), ctx, size, depth);
    }

    // Fizik kattalik va birlik: \SI{9.8}{m/s^2}, \qty{5}{kg}, \si{m/s}, \unit{N.m}.
    if (name === "SI" || name === "qty" || name === "si" || name === "unit") {
      const first = rawGroup(src, after);
      if (!first) return null;
      if (name === "si" || name === "unit") {
        return { atom: unitAtom(first.text, ctx, size, depth), next: first.next };
      }
      const second = rawGroup(src, first.next);
      if (!second) return null;
      const number = collapse(parseSequence(first.text.trim(), 0, ctx, size, depth + 1).atoms);
      return {
        atom: collapse([number, spaceAtom(size, 0.2), unitAtom(second.text, ctx, size, depth)]),
        next: second.next,
      };
    }

    const mapped = LATEX_NAMES[name];
    if (mapped) {
      return { atom: glyphAtom(mapped, size, ctx), next: after };
    }

    ctx.warnings.add(`Noma'lum buyruq: \\${name}`);
    return null;
  }

  if (ch === "√") {
    const body = parseGroup(src, index + 1, ctx, size, depth);
    if (!body) return null;
    return { atom: radicalAtom(body.atom, size), next: body.next };
  }

  if (ch === "^" || ch === "_") {
    return null;
  }

  return null;
}

function isNumericIndex(value: string): boolean {
  const trimmed = value.trim();
  return trimmed.length > 0 && Array.from(trimmed).every((ch) => /[0-9]/.test(ch));
}

/** `^` yoki `_` dan keyingi indeksni o'qiydi. */
export function parseScript(
  src: string,
  index: number,
  ctx: MathContext,
  size: number,
): { script: Atom; next: number; isSuper: boolean } | null {
  const marker = src[index];
  if (marker !== "^" && marker !== "_") return null;
  const isSuper = marker === "^";
  const group = parseGroup(src, index + 1, ctx, size * SCRIPT_SCALE, 1);
  if (!group) return null;
  return { script: group.atom, next: group.next, isSuper };
}

export function wrapScript(base: Atom, script: Atom, isSuper: boolean, size: number): Atom {
  return scriptAtom(base, script, isSuper, size);
}

/** Matematik ifodani atomlar ketma-ketligiga aylantiradi (indekslar va kasrlar bilan). */
function parseSequence(
  src: string,
  start: number,
  ctx: MathContext,
  size: number,
  depth: number,
): { atoms: Atom[] } {
  const atoms: Atom[] = [];
  let i = start;

  while (i < src.length && depth <= MAX_DEPTH) {
    const ch = src[i];

    if (ch === " ") {
      atoms.push(spaceAtom(size, 0.3));
      i += 1;
      continue;
    }

    if (ch === "^" || ch === "_") {
      const parsed = parseScript(src, i, ctx, size);
      if (parsed && atoms.length > 0) {
        const previous = atoms.pop() as Atom;
        // Ikkinchi indeks ham bo'lsa (`C_n^k`, `x_1^2`) — bir-birining ustida.
        const other = src[parsed.next] === (parsed.isSuper ? "_" : "^") ? parseScript(src, parsed.next, ctx, size) : null;
        if (other) {
          const sub = parsed.isSuper ? other.script : parsed.script;
          const sup = parsed.isSuper ? parsed.script : other.script;
          atoms.push(subSupAtom(previous, sub, sup, size));
          i = other.next;
        } else {
          atoms.push(scriptAtom(previous, parsed.script, parsed.isSuper, size));
          i = parsed.next;
        }
        continue;
      }
      i += 1;
      continue;
    }

    if (ch === "/") {
      const denominator = parseGroup(src, i + 1, ctx, size, depth);
      if (denominator && atoms.length > 0) {
        const numerator = atoms.pop() as Atom;
        atoms.push(fractionAtom(numerator, denominator.atom, size * 0.92));
        i = denominator.next;
        continue;
      }
      i += 1;
      continue;
    }

    const math = parseMathAtom(src, i, ctx, size, depth);
    if (math) {
      atoms.push(math.atom);
      i = math.next;
      continue;
    }

    if (ch === "(" || ch === ")") {
      atoms.push(glyphAtom(ch, size, ctx));
      i += 1;
      continue;
    }

    if (ctx.font.usable(ch)) {
      atoms.push(glyphAtom(ch, size, ctx));
      i += 1;
      continue;
    }

    ctx.warnings.add(`Belgi chizilmadi: ${ch}`);
    i += 1;
  }

  return { atoms };
}

/** `$...$` ichidagi ifodani atomlar ketma-ketligiga aylantiradi (kasr bilan). */
export function mathSequenceAtom(src: string, ctx: MathContext, size: number): Atom | null {
  const sequence = parseSequence(src, 0, ctx, size, 0);
  if (sequence.atoms.length === 0) return null;
  return collapse(sequence.atoms);
}

/** Kasr va ildizni tashqi kod uchun ochiq qilamiz (test va maxsus holatlar uchun). */
export { fractionAtom, radicalAtom };
