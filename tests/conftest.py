"""Testlar tashqi tarmoqqa chiqmaydi: haqiqiy Moodle yoki Telegram'ga so'rov ketib qolmasin."""

from __future__ import annotations

import socket
from typing import Any

import pytest

_REAL = socket.getaddrinfo


def _local_only(host: Any, *args: Any, **kwargs: Any) -> Any:
    if host not in (None, "localhost", "127.0.0.1", "::1"):
        raise AssertionError(f"Test tashqi tarmoqqa chiqmoqchi: {host}")
    return _REAL(host, *args, **kwargs)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", _local_only)
