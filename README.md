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

Mahalliy `reference/` papkasi (git'ga kirmaydi) — ma'lumotnoma materiallar: qo'lyozma namunasi surati,
eski Mini App skrinshotlari.

## Ishga tushirish

Python 3.12 va [uv](https://docs.astral.sh/uv/) kerak. Serverda Skia uchun `libegl1` paketi o'rnatilgan bo'lishi shart.

```bash
uv sync                                   # muhitni o'rnatish
uv run pytest                             # testlar
uv run ruff check daftar tests            # kod tekshiruvi
uv run ruff format daftar tests           # formatlash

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
- Maxfiy kalitlar (`.env`) git'ga kirmaydi.
