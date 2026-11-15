"""Varaqni buyruq qatoridan chizish (dvigatelni tekshirish uchun).

uv run python -m daftar.engine "Matn va \\frac{1}{2}" -o varaq.png
uv run python -m daftar.engine -f matn.txt --paper grid --font marckscript --scale 2 -o varaq.png
uv run python -m daftar.engine -f matn.txt -o daftar.pdf
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from daftar.engine import NotebookStyle, PageFormat, Paper, render_notebook, render_pdf
from daftar.engine.style import INKS, format_for_paper


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m daftar.engine", description="Matnni qo'lyozma varaqqa chizadi."
    )
    parser.add_argument("text", nargs="?", help="matn (yoki -f bilan fayldan)")
    parser.add_argument("-f", "--file", type=Path, help="matn fayli")
    parser.add_argument("-o", "--out", type=Path, required=True, help="natija: .png, .jpg yoki .pdf")
    parser.add_argument("--paper", choices=[p.value for p in Paper], default=Paper.LINED.value)
    parser.add_argument("--format", choices=[f.value for f in PageFormat], help="varaq formati")
    parser.add_argument("--font", default="caveat")
    parser.add_argument("--ink", choices=sorted(INKS), default="blue")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--scale", type=float, default=1.0, help="rasm aniqligi (2 — ikki barobar)")
    args = parser.parse_args(argv)

    if args.file is not None:
        text = args.file.read_text("utf-8")
    elif args.text is not None:
        text = args.text
    else:
        parser.error("matn yoki -f fayl kerak")

    paper = Paper(args.paper)
    style = NotebookStyle(
        paper=paper,
        page_format=PageFormat(args.format) if args.format else format_for_paper(paper),
        font=args.font,
        ink=args.ink,
        seed=args.seed,
    )
    out: Path = args.out
    if out.suffix.lower() == ".pdf":
        out.write_bytes(render_pdf(text, style))
        pages = "PDF"
    else:
        result = render_notebook(text, style, scale=args.scale)
        for warning in result.warnings:
            print(f"ogohlantirish: {warning}", file=sys.stderr)
        for page in result.pages:
            target = out if len(result.pages) == 1 else out.with_stem(f"{out.stem}-{page.index}")
            data = page.jpeg() if out.suffix.lower() in (".jpg", ".jpeg") else page.png()
            target.write_bytes(data)
        pages = f"{len(result.pages)} varaq"
    print(f"{out} — {pages}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
