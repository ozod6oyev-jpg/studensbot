# Daftar

Matnni qo'lyozma daftar varaqasiga aylantiradigan dvigatel va Telegram bot (@SThomework_bot).
Bot shaxsiy: faqat oq ro'yxatdagi chatga javob beradi.

> Eski TypeScript versiyasi (bot va React Mini App) 2026-11-15 da Python'ga almashtirildi; uning
> kodi faqat git tarixida qoladi (`git show 0c65958:bot/index.ts`). Yangi Mini App (HTML/CSS/JS) hali yo'q.

## Tuzilma

```
studensbot/
├── README.md
├── pyproject.toml         bog'liqliklar, ruff va pytest sozlamalari
├── uv.lock                aniq versiyalar (uv sync)
├── deploy/                serverga o'rnatish: install.sh, daftar-bot.service
├── assets/
│   ├── fonts/             41 ta qo'lyozma shrift: <id>.ttf
│   │   └── licenses/      har shrift litsenziyasi: <id>.txt
│   └── templates/         foydalanuvchiga yuboriladigan shablonlar (qo'lyozma namunasi varaqasi)
├── daftar/                Python paketi
│   ├── config.py          sozlamalar (.env): token, oq ro'yxat, ma'lumotlar papkasi
│   ├── store/             SQLite: chat sozlamalari, daftarlar, betlar, tahrir tarixi
│   │   └── legacy.py      eski (TS) bot ma'lumotlarini ko'chirish
│   ├── notebook/          daftarga yozish (betlarga taqsimlash), bet/PDF, shriftlar ko'rgazmasi
│   ├── bot/               Telegram bot (aiogram 3)
│   │   ├── ui.py          tugmalar, matnlar, klaviaturalar
│   │   ├── handlers.py    oqimlar: menyu, daftarlar, yozish joyi, sozlamalar, yozish
│   │   ├── middleware.py  oq ro'yxat (begonaga jimlik), chat navbati
│   │   └── send.py        betlar (albom) va PDF yuborish
│   ├── photo/             daftar surati
│   │   ├── look.py        unikallik: daftar ko'rinishi va surat sharoiti (daftar ID'sidan)
│   │   ├── scene.py       ochiq daftar, betlar egilishi, kamera, yorug'lik
│   │   └── texture.py     qog'oz sirti va stol
│   └── engine/            qo'lyozma dvigateli
│       ├── style.py       qog'oz, siyoh, format, uslub
│       ├── hand.py        yozuvchining qo'li: harflar shakli, qiyaligi, qalinligi
│       ├── fonts.py       shriftlar: HarfBuzz shakllantirish, Skia konturlar
│       ├── paper.py       varaq geometriyasi va qog'ozni chizish
│       ├── layout.py      matn → atomlar → qatorlar → betlar
│       ├── ink.py         qalam: tebranish, siyoh, chiziqlar
│       ├── render.py      PNG/JPEG va vektor PDF
│       ├── shapes.py      geometrik shakllar va grafiklar
│       ├── physics.py     fizika chizmalari: kuchlar, optika, maydon
│       ├── circuit.py     elektr zanjirlari
│       ├── problem.py     masala: Berilgan | XBS | Yechish
│       ├── symbols.py     shriftda yo'q belgilar (qalam harakatlari)
│       ├── data/          fonts.json (shriftlar ro'yxati), symbols.json
│       └── math/          matematika: parser → TeX qoidalari bilan joylash
└── tests/                 pytest testlari
```

Ish paytida yaratiladigan `data/` (SQLite baza) va `.env` git'ga kirmaydi.
Mahalliy `reference/` papkasi (git'ga kirmaydi) — ma'lumotnoma materiallar: qo'lyozma namunasi surati,
eski Mini App skrinshotlari.

## Ishga tushirish

Python 3.12 va [uv](https://docs.astral.sh/uv/) kerak. Serverda Skia uchun `libegl1` paketi o'rnatilgan bo'lishi shart.

```bash
uv sync                                   # muhitni o'rnatish
uv run pytest                             # testlar
uv run ruff check daftar tests            # kod tekshiruvi
uv run ruff format daftar tests           # formatlash

# bot (.env da TELEGRAM_BOT_TOKEN va ALLOWED_CHAT_IDS bo'lishi kerak)
uv run python -m daftar.bot

# eski bot ma'lumotlarini ko'chirish (settings.json, notebooks.json → SQLite)
uv run python -m daftar.store.legacy /var/lib/daftar-bot data/daftar.sqlite3

# varaqni chizib ko'rish
uv run python -m daftar.engine "Kasr: \frac{3}{4} + \frac{1}{2}" -o varaq.png
uv run python -m daftar.engine -f matn.txt --paper grid --font marckscript --scale 2 -o varaq.png
uv run python -m daftar.engine -f matn.txt -o daftar.pdf
```

## Matn yozish imkoniyatlari

- `# Sarlavha` — o'rtada; `\qalam{matn}` — oddiy qalamda.
- Jadval: `| a | b |` qatorlari. Shakl: `[uchburchak ABC AB=3 BC=5 AC=4]`, grafik: `[grafik y=x^2 x=-3..3]`.
- Matematika oddiy yoziladi: `(x+1)/(x-2)`, `x^2`, `√(x+1)`, `lim x->0`, `∫_0^1 x^2 dx`, `(1 2; 3 4)`, `{ x+y=5; x-y=1`;
  LaTeX ham ishlaydi. Tushunarsiz joy haqida bot yozuvdan keyin aytadi. Namunalar: `daftar/notebook/cheatsheet.py`.
- Koordinata chizmalari: `[vektor a=(3;1)]`, `[koordinata A(1;1) B(5;1)]`, `[fazo A(2;3;4)]`, `[o'q (-2;5]]`.
- Fizika masalasi `Berilgan: … Topish kerak: … Yechish: …` qatorlaridan ustunlarga o'zi joylashadi
  (Berilgan | XBS | Yechish; `r = 10 sm = 0,1 m` dagi ikkinchi qiymat XBS ustuniga tushadi).
  Bet oxirida joy yetmasa, masala javobigacha maydaroq yoziladi (katakda har katakka bir qator); eng maydasida
  ham sig'masagina keyingi betga o'tadi.
- Har foydalanuvchining o'z qo'li bor: shrift o'sha, lekin harflar shakli, bo'yi, qiyaligi, qalinligi va siyohi
  ozgina o'zgacha; bir kishining daftarlari ham bir-biridan (kamroq) farq qiladi. Hammasi `chat_id` va daftar
  ID'sidan hisoblanadi (`engine/hand.py`), «🎲 Boshqacha yozsin» qo'lni almashtiradi.
- Ingliz tili daftarida («Ingliz tili», «Xorijiy til», «English» …) harflar ulanmaydi, bosmaga yaqin yoziladi;
  shrifti alohida tanlanadi (`Prefs.english_font`). Transkripsiya belgilari (`[ˈmeʒə]`), `✓`, `✗` yoziladi.
- Tagiga chizish: `__so'z__`, `com__pu__ter` yoki Telegram'ning Underline belgisi; `____` — bo'sh joy chizig'i.
- Birliklar oddiy yoziladi: `9,8 m/s2`, `8,8*10^3 kg/m3`, `4200 J/(kg*K)`. Indekslar: `F_ishq`, `t_o'rt`, `ε0`.
- Jadval kataklarini birlashtirish: `<<` — chapdagisi bilan, `^^` — tepadagisi bilan. Test variantlari
  `A) … B) … C) …` teng ustunlarda turadi.
- Fizika chizmalari: `[kuchlar N mg F]`, `[qiya tekislik 30 N mg Fishq]`, `[zanjir ε,r R1 (R2 | R3) A]`,
  `[zaryadlar +Q1 -Q2 r=1,5 m]`, `[linza F=2 d=3]`, `[jarayon 1(1;4) 2(3;4) 3(3;1) 1-2-3-1]`;
  o'qlari birlikli grafik: `[grafik S=2t^2 t=0..3 o'qlar=t,s;S,m]`, tajriba nuqtalariga `to'g'ri` chiziq.
- «Yangi daftar» besh fanni taklif qiladi (`daftar/notebook/subjects.py`): matematika, fizika, ingliz tili — katak,
  dinshunoslik — yo'l-yo'l, kompyuter grafikasi — oq A4 varaq.
- Buyruq faqat `/start`; qolgani tugmalarda.
- Betlar odatda ochiq daftar surati bo'lib chiqadi; sozlamada «toza varaq» tanlansa — tekis varaq va vektor PDF.

## Server

```bash
sudo deploy/install.sh                    # o'rnatish yoki yangilash (kod → /opt/daftar, ma'lumot → /var/lib/daftar)
systemctl status daftar-bot               # holat
journalctl -u daftar-bot -f               # loglar
```

`/opt/daftar/.env` qo'lda yaratiladi (chmod 600): `TELEGRAM_BOT_TOKEN`, `ALLOWED_CHAT_IDS`.
`install.sh` uni yaratmaydi va hech qachon ustidan yozmaydi.

## Qoidalar

- Har fayl o'z papkasida: shriftlar — `assets/fonts`, ma'lumot — `daftar/engine/data`, testlar — `tests`.
  Ildizda faqat loyiha sozlamalari turadi.
- Shrift fayli nomi — shrift identifikatori (`caveat.ttf`), litsenziyasi — `licenses/caveat.txt`.
- Vaqtinchalik rasm va skriptlar loyiha ichida qolmaydi.
- Maxfiy kalitlar (`.env`) va ma'lumotlar (`data/`) git'ga kirmaydi.
- Bot yopiq: `ALLOWED_CHAT_IDS` bo'sh bo'lsa hech kimga javob bermaydi, `*` — hammaga ochiq.
