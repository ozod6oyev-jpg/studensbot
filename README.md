# Daftar

Matnni qo'lyozma daftar varaqasiga aylantiradigan dvigatel va Telegram bot (@SThomework_bot).
Bot shaxsiy: faqat oq ro'yxatdagi chatga javob beradi.

> **Holat:** loyiha Python'ga ko'chirilmoqda (`python` branch). Ishlab turgan bot hozircha eski
> TypeScript versiyasida (`main` branch, serverda `/opt/daftar-bot`). Eski kod git tarixida:
> `git show main:bot/index.ts`.

## Tuzilma

```
studensbot/
├── README.md
├── pyproject.toml         bog'liqliklar, ruff va pytest sozlamalari
├── uv.lock                aniq versiyalar (uv sync)
├── assets/
│   ├── fonts/             40 ta qo'lyozma shrift: <id>.ttf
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
│   └── engine/            qo'lyozma dvigateli
│       ├── style.py       qog'oz, siyoh, format, uslub
│       ├── fonts.py       shriftlar: HarfBuzz shakllantirish, Skia konturlar
│       ├── paper.py       varaq geometriyasi va qog'ozni chizish
│       ├── layout.py      matn → atomlar → qatorlar → betlar
│       ├── ink.py         qalam: tebranish, siyoh, chiziqlar
│       ├── render.py      PNG/JPEG va vektor PDF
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

## Qoidalar

- Har fayl o'z papkasida: shriftlar — `assets/fonts`, ma'lumot — `daftar/engine/data`, testlar — `tests`.
  Ildizda faqat loyiha sozlamalari turadi.
- Shrift fayli nomi — shrift identifikatori (`caveat.ttf`), litsenziyasi — `licenses/caveat.txt`.
- Vaqtinchalik rasm va skriptlar loyiha ichida qolmaydi.
- Maxfiy kalitlar (`.env`) va ma'lumotlar (`data/`) git'ga kirmaydi.
- Bot yopiq: `ALLOWED_CHAT_IDS` bo'sh bo'lsa hech kimga javob bermaydi, `*` — hammaga ochiq.
