"""Takrorlanadigan "tasodifiy" sonlar (mulberry32): bir xil urug' — bir xil varaq."""

from __future__ import annotations

_MASK = 0xFFFFFFFF


def _imul(a: int, b: int) -> int:
    return (a * b) & _MASK


class Rng:
    __slots__ = ("_state",)

    def __init__(self, seed: int) -> None:
        self._state = seed & _MASK

    def next(self) -> float:
        """[0, 1) oralig'ida son."""
        self._state = (self._state + 0x6D2B79F5) & _MASK
        t = self._state
        t = _imul(t ^ (t >> 15), t | 1)
        t ^= (t + _imul(t ^ (t >> 7), t | 61)) & _MASK
        return ((t ^ (t >> 14)) & _MASK) / 4294967296

    def signed(self) -> float:
        """[-1, 1) oralig'ida son."""
        return self.next() * 2 - 1

    def range(self, low: float, high: float) -> float:
        return low + self.next() * (high - low)

    def gauss(self) -> float:
        """Taxminiy normal taqsimot (o'rtacha 0, og'ish ~1) — 4 ta tekis sonning yig'indisi."""
        return (self.next() + self.next() + self.next() + self.next() - 2.0) * 1.732
