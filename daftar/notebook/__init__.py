"""Daftar xizmati: yozish (betlarga taqsimlash), betlar va PDF, shriftlar ko'rgazmasi."""

from daftar.notebook.pages import (
    book_pdf,
    render_side,
    side_files,
    side_image,
    side_jpeg,
    side_label,
    style_for,
)
from daftar.notebook.subjects import SUBJECTS, Subject, is_english, is_exact_science, paper_for
from daftar.notebook.writer import MAX_CHARS, Position, WriteResult, plan, write

__all__ = [
    "MAX_CHARS",
    "SUBJECTS",
    "Position",
    "Subject",
    "WriteResult",
    "book_pdf",
    "is_english",
    "is_exact_science",
    "paper_for",
    "plan",
    "render_side",
    "side_files",
    "side_image",
    "side_jpeg",
    "side_label",
    "style_for",
    "write",
]
