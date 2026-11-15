"""Daftar — matnni qo'lyozma daftar varaqasiga aylantiruvchi dvigatel va Telegram bot."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
"""Loyiha ildizi (repozitoriya papkasi)."""

ASSETS = ROOT / "assets"
FONT_DIR = ASSETS / "fonts"
"""Qo'lyozma shriftlari: `<id>.ttf`, litsenziyalari — `licenses/<id>.txt`."""
TEMPLATE_DIR = ASSETS / "templates"
"""Foydalanuvchiga yuboriladigan shablonlar (qo'lyozma namunasi varaqasi)."""
