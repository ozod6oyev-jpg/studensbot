"""Moodle sinxronizatsiyasi: kurslarga 96 varaqli daftar yaratish, fayllarni yuklash va AI tahlil."""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from daftar.ai.gemini import GeminiError, analyze_item
from daftar.engine.style import Paper
from daftar.moodle.client import MoodleClient, MoodleError
from daftar.moodle.secrets import reveal_secret
from daftar.moodle.status import is_done, status_label
from daftar.notebook.subjects import is_exact_science, paper_for
from daftar.store import (
    MoodleAttachment,
    MoodleCourse,
    MoodleItem,
    MoodleProfile,
    Notebook,
    Store,
)
from daftar.store.models import TITLE_MAX

log = logging.getLogger(__name__)

COURSE_NOTEBOOK_SHEETS = 96

_MATHEMATICS_RE = re.compile(
    r"(mat[ei]m|algebr|geometr|arifmet|trigonometr|hisob|analiz|ehtimol|"
    r"матем|алгебр|геометр|арифмет|тригонометр|высш|анализ|вероятн)",
    re.IGNORECASE,
)


@dataclass
class SyncResult:
    courses_synced: int = 0
    notebooks_created: list[Notebook] = field(default_factory=list)
    new_items: list[tuple[MoodleCourse, MoodleItem]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def matches_subject_filter(course_name: str, subject_filter: str) -> bool:
    """`matematika` — faqat matematika kurslari, `all` — barcha kurslar, boshqa so'z — qism-satr qidirish."""
    filt = (subject_filter or "matematika").strip().casefold()
    if filt in ("", "all", "*"):
        return True
    if filt == "matematika":
        return bool(_MATHEMATICS_RE.search(course_name))
    return filt in course_name.casefold()


def _course_notebook_title(store: Store, chat_id: int, fullname: str) -> str:
    cleaned = re.sub(r"\s+", " ", fullname).strip()
    if len(cleaned) > TITLE_MAX:
        cleaned = cleaned[:TITLE_MAX].strip()
    return store.free_title(chat_id, cleaned or "Moodle kurs")


def ensure_course_notebook(store: Store, course: MoodleCourse) -> tuple[Notebook, bool]:
    """Kurs uchun alohida 96 varaqli daftar borligini ta'minlaydi. Qaytaradi: (notebook, yaratildimi)."""
    if course.notebook_id:
        existing = store.notebook(course.notebook_id)
        if existing is not None and existing.chat_id == course.chat_id:
            return existing, False

    default_paper = Paper.GRID if is_exact_science(course.fullname) else Paper.LINED
    paper = paper_for(course.fullname, default_paper)
    title = _course_notebook_title(store, course.chat_id, course.fullname)
    notebook = store.create_notebook(
        course.chat_id,
        sheets=COURSE_NOTEBOOK_SHEETS,
        paper=paper,
        title=title,
    )
    store.link_course_notebook(course.chat_id, course.moodle_course_id, notebook.id)  # type: ignore[attr-defined]
    course.notebook_id = notebook.id
    return notebook, True


def format_item_notification(course: MoodleCourse, item: MoodleItem) -> str:
    kind_label = (
        "📝 Topshiriq"
        if item.kind == "assign"
        else "🧪 Test"
        if item.kind == "quiz"
        else "📄 Material"
    )
    lines = [
        f"{kind_label}: {course.fullname}",
        f"📌 {item.title}",
    ]
    if status_label(item):
        lines.append(f"📍 Holati: {status_label(item)}")
    if item.opens_at:
        lines.append(f"🟢 Ochilgan: {item.opens_at}")
    if item.closes_at:
        lines.append(f"⏰ Tugaydi: {item.closes_at}")
    if item.attachments:
        names = ", ".join(a.name for a in item.attachments[:5])
        lines.append(f"📎 Biriktirilgan fayllar: {names}")
    if item.description:
        snippet = item.description.strip()
        if len(snippet) > 600:
            snippet = snippet[:597].rstrip() + "..."
        lines.extend(["", snippet])
    if item.ai_summary:
        lines.extend(["", "🤖 AI tahlili:", item.ai_summary])
    if item.url:
        lines.extend(["", f"🔗 {item.url}"])
    if item.kind == "assign":
        lines.extend(["", "✍️ Aniq nima qilinishini yozing — tayyorlab, kurs daftariga yozishga yordam beraman."])
    elif item.kind == "quiz":
        lines.extend(["", "ℹ️ Tugmani bossangiz, savollar shu chatga keladi. Javobni o'zingiz tanlaysiz, bot Moodle'ga kiritadi."])
    return "\n".join(lines)


async def sync_profile(
    store: Store,
    profile: MoodleProfile,
    *,
    files_dir: Path,
    secret_key: str = "",
    gemini_api_key: str | None = None,
    gemini_model: str = "gemini-2.5-flash",
    include_resources: bool = False,
    reuse_files: bool = False,
) -> SyncResult:
    """Profilni sinxronlaydi: kurslar → 96 varaqli daftarlar → yangi topshiriqlar → fayl → AI.

    `reuse_files` — oldin yuklangan fayllar qayta yuklanmaydi (avtomatik tekshiruv saytni ortiqcha band qilmasin).
    """
    result = SyncResult()
    password = reveal_secret(profile.secret, secret_key)
    if not password and not profile.ws_token:
        raise MoodleError("Profil paroli kiritilmagan.")

    try:
        async with MoodleClient(profile.base_url) as client:
            await client.login(profile.username, password)
            parsed_courses = await client.fetch_courses()
            selected = [c for c in parsed_courses if matches_subject_filter(c.fullname, profile.subject_filter)]
            # Agar matematika filtri bilan hech narsa topilmasa, barcha kurslarni ko'rsatish uchun ro'yxatni saqlab qolamiz.
            for pc in parsed_courses:
                store.upsert_moodle_course(  # type: ignore[attr-defined]
                    MoodleCourse(
                        chat_id=profile.chat_id,
                        moodle_course_id=pc.course_id,
                        fullname=pc.fullname,
                        url=pc.url,
                    )
                )

            for pc in selected:
                course = store.moodle_course(profile.chat_id, pc.course_id)  # type: ignore[attr-defined]
                if course is None:
                    continue
                result.courses_synced += 1
                notebook, created = ensure_course_notebook(store, course)
                if created:
                    result.notebooks_created.append(notebook)

                items = await client.fetch_course_items(pc.course_id)
                for raw_item in items:
                    if raw_item.kind == "resource" and not include_resources:
                        continue
                    try:
                        detailed = await client.fetch_item_details(raw_item)
                    except MoodleError as exc:
                        result.errors.append(f"{raw_item.title}: {exc}")
                        detailed = raw_item

                    saved_attachments: list[MoodleAttachment] = []
                    item_dir = files_dir / str(profile.chat_id) / str(pc.course_id) / str(detailed.item_id)
                    known = store.moodle_item(profile.chat_id, detailed.item_id) if reuse_files else None  # type: ignore[attr-defined]
                    saved = {a.url: a for a in known.attachments if a.local_path and Path(a.local_path).is_file()} if known else {}
                    for att in detailed.attachments[:5]:
                        if att.url in saved:
                            saved_attachments.append(saved[att.url])
                            continue
                        local_path: str | None = None
                        mime_type = ""
                        try:
                            dest, mime_type = await client.download_file(att.url, item_dir, att.name)
                            local_path = str(dest)
                        except MoodleError as exc:
                            result.errors.append(f"{att.name}: {exc}")
                        saved_attachments.append(
                            MoodleAttachment(
                                name=att.name,
                                url=att.url,
                                local_path=local_path,
                                mime_type=mime_type,
                            )
                        )

                    moodle_item = MoodleItem(
                        chat_id=profile.chat_id,
                        moodle_item_id=detailed.item_id,
                        moodle_course_id=pc.course_id,
                        kind=detailed.kind,
                        title=detailed.title,
                        url=detailed.url,
                        description=detailed.description,
                        opens_at=detailed.opens_at,
                        closes_at=detailed.closes_at,
                        status="new",
                        attachments=saved_attachments,
                    )
                    stored, is_new = store.upsert_moodle_item(moodle_item)  # type: ignore[attr-defined]
                    if is_new and gemini_api_key and detailed.kind in ("assign", "quiz"):
                        try:
                            summary = await analyze_item(
                                gemini_api_key, gemini_model, course.fullname, stored
                            )
                            store.set_moodle_item_summary(profile.chat_id, stored.moodle_item_id, summary)  # type: ignore[attr-defined]
                            stored.ai_summary = summary
                        except GeminiError as exc:
                            log.warning("Gemini tahlil xatosi (%s): %s", stored.title, exc)
                            result.errors.append(f"AI ({stored.title}): {exc}")

                    if detailed.site_status:  # sahifa ochilmagan bo'lsa, oldingi holat qoladi
                        stored.site_status, stored.site_grade = detailed.site_status, detailed.site_grade
                        store.set_site_status(
                            profile.chat_id, stored.moodle_item_id, detailed.site_status, detailed.site_grade
                        )
                    if is_new and not is_done(stored):
                        result.new_items.append((course, stored))

        profile.last_sync_at = time.time()
        profile.last_error = None
        store.mark_synced(profile.chat_id, profile.username, profile.last_sync_at, None)
    except Exception as exc:
        profile.last_error = str(exc)[:300]
        store.mark_synced(profile.chat_id, profile.username, None, profile.last_error)
        raise

    return result
