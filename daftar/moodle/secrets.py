"""Moodle parollarini SQLite ichida ochiq ko'rinishda saqlamaslik uchun oddiy shifrlash.

To'liq production shifrlash uchun `.env` faylida `MOODLE_SECRET_KEY` (tasodifiy uzun satr)
berilishi tavsiya etiladi. Kalit o'zgarsa, foydalanuvchi profil parolini qayta kiritishi kerak.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

_PREFIX = "enc1:"


def _key_bytes(secret_key: str) -> bytes:
    seed = secret_key.strip() or "daftar-local-moodle-key"
    return hashlib.sha256(seed.encode("utf-8")).digest()


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def seal_secret(plain: str, secret_key: str) -> str:
    """Matnni kodlaydi (`enc1:<base64>`)."""
    if not plain:
        return ""
    key = _key_bytes(secret_key)
    nonce = secrets.token_bytes(12)
    raw = plain.encode("utf-8")
    stream = _keystream(key, nonce, len(raw))
    cipher = bytes(a ^ b for a, b in zip(raw, stream, strict=True))
    tag = hmac.new(key, nonce + cipher, hashlib.sha256).digest()[:16]
    return _PREFIX + base64.urlsafe_b64encode(nonce + tag + cipher).decode("ascii")


def reveal_secret(sealed: str, secret_key: str) -> str:
    """`seal_secret` bilan kodlangan matnni ochadi."""
    if not sealed:
        return ""
    if not sealed.startswith(_PREFIX):
        return sealed
    blob = base64.urlsafe_b64decode(sealed[len(_PREFIX) :].encode("ascii"))
    if len(blob) < 28:
        raise ValueError("Saqlangan parol buzilgan.")
    nonce, tag, cipher = blob[:12], blob[12:28], blob[28:]
    key = _key_bytes(secret_key)
    expected = hmac.new(key, nonce + cipher, hashlib.sha256).digest()[:16]
    if not hmac.compare_digest(tag, expected):
        raise ValueError("MOODLE_SECRET_KEY mos kelmadi — parolni qayta kiriting.")
    stream = _keystream(key, nonce, len(cipher))
    return bytes(a ^ b for a, b in zip(cipher, stream, strict=True)).decode("utf-8")
