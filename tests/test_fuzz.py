"""Buzuq kirishga chidamlilik: tasodifiy LaTeX bo'laklari parser va chizishni yiqitmasligi, osiltirmasligi kerak."""

from __future__ import annotations

import random
import signal

import pytest

from daftar.engine import NotebookStyle, Paper, render_notebook
from daftar.engine.math import math_spans, parse

PIECES = [
    r"\frac", "{", "}", "^", "_", r"\sqrt", "[", "]", r"\left(", r"\right)", r"\begin{pmatrix}",
    r"\end{pmatrix}", "&", r"\\", "x", "2", "+", "=", r"\int", r"\sum", r"\lim", " ", r"\SI{", r"\vec",
    "$", "$$", r"\begin{cases}", r"\end{cases}", r"\hline", r"\text{", r"\unknown", r"\left.",
    r"\right|", "α", "²", "√", ",", r"\,", r"\begin{tabular}{|c|}", "\\", "\t", "____", "va",
]  # fmt: skip


class Hang(Exception):
    pass


def _alarm(*_: object) -> None:
    raise Hang


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_random_latex_never_crashes_or_hangs(seed: int):
    rng = random.Random(seed)
    previous = signal.signal(signal.SIGALRM, _alarm)
    try:
        for k in range(600):
            src = "".join(rng.choice(PIECES) for _ in range(rng.randint(1, 16)))
            signal.alarm(3)
            try:
                math_spans(src)
                parse(src)
                if k % 12 == 0:
                    render_notebook(f"a {src} b", NotebookStyle(paper=rng.choice(list(Paper))))
            finally:
                signal.alarm(0)
    finally:
        signal.signal(signal.SIGALRM, previous)
