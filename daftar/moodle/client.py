"""Moodle HTTP mijozi (aiohttp): login, kurslar, topshiriqlar va fayl yuklab olish.

Eslatma: agar saytda CAPTCHA yoki anti-bot to'sig'i aniqlansa, mijoz uni chetlab o'tishga
urinmaydi — `CaptchaBlockedError` qaytaradi va to'xtaydi.
"""

from __future__ import annotations

import base64
import binascii
import mimetypes
import re
from pathlib import Path
from urllib.parse import unquote, urlparse

import aiohttp

from daftar.moodle.parser import (
    MoodleAccount,
    ParsedCourse,
    ParsedItem,
    parse_ajax_courses,
    parse_assignment_html,
    parse_course_items_html,
    parse_courses_html,
    parse_login_form,
    parse_profile_html,
    parse_sesskey,
)
from daftar.moodle.quiz import (
    QuizPage,
    parse_preflight_form,
    parse_quiz_attempt_page,
    parse_quiz_review_summary,
    parse_quiz_start_info,
    quiz_error_text,
)

DEFAULT_TIMEOUT = aiohttp.ClientTimeout(total=30)
MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
MAX_IMAGE_BYTES = 8 * 1024 * 1024


class MoodleError(RuntimeError):
    """Moodle bilan ishlashdagi umumiy xato."""


class MoodleLoginError(MoodleError):
    """Sayt login yoki parolni qabul qilmadi."""


class CaptchaBlockedError(MoodleError):
    """Kirish sahifasida CAPTCHA yoki anti-bot tekshiruvi aniqlandi."""


class QuizConfirmNeeded(MoodleError):
    """Moodle testni boshlashdan oldin tasdiq so'radi (odatda vaqt cheklovi bor) — urinish hali boshlanmagan."""


def _page_name(url: str) -> str:
    return urlparse(url).path.rsplit("/", 1)[-1]


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w.\-]+", "_", name.strip(), flags=re.UNICODE).strip("._")
    return cleaned[:100] or "fayl"


class MoodleClient:
    def __init__(self, base_url: str, timeout: aiohttp.ClientTimeout = DEFAULT_TIMEOUT) -> None:
        self.base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._session: aiohttp.ClientSession | None = None

    async def __aenter__(self) -> MoodleClient:
        jar = aiohttp.CookieJar(unsafe=False)
        self._session = aiohttp.ClientSession(
            cookie_jar=jar,
            timeout=self._timeout,
            headers={"User-Agent": "DaftarMoodleSync/1.0 (+telegram-bot)"},
        )
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None

    @property
    def session(self) -> aiohttp.ClientSession:
        if self._session is None:
            raise RuntimeError("MoodleClient `async with` ichida ishlatilishi kerak.")
        return self._session

    async def _get_text(self, url: str) -> tuple[str, str]:
        async with self.session.get(url, allow_redirects=True) as resp:
            if resp.status >= 400:
                raise MoodleError(f"Moodle sahifasi ochilmadi ({resp.status}): {url}")
            return await resp.text(errors="replace"), str(resp.url)

    async def login(self, username: str, password: str) -> None:
        login_url = f"{self.base_url}/login/index.php"
        html_text, final_url = await self._get_text(login_url)
        info = parse_login_form(html_text, final_url)
        if info.has_captcha:
            raise CaptchaBlockedError(
                "Moodle kirish sahifasida CAPTCHA/tekshiruv aniqlandi. "
                "Avtomatik kirish to'xtatildi."
            )
        payload = {"username": username, "password": password}
        if info.logintoken is not None:
            payload["logintoken"] = info.logintoken
        async with self.session.post(info.action, data=payload, allow_redirects=True) as resp:
            body = await resp.text(errors="replace")
            after_url = str(resp.url)
        if "login/index.php" in after_url or "loginerrormessage" in body.lower():
            raise MoodleLoginError("Moodle login yoki parol noto'g'ri, yoki sessiya ochilmadi.")

    async def fetch_account(self) -> MoodleAccount:
        """Kirgan foydalanuvchining profili va kurslari."""
        body, _ = await self._get_text(f"{self.base_url}/user/profile.php")
        account = parse_profile_html(body)
        account.courses = await self.fetch_courses()
        return account

    async def _ajax_courses(self) -> list[ParsedCourse] | None:
        """Moodle 4 da kurslar sahifada yo'q — sayt ularni shu so'rov bilan yuklaydi."""
        method = "core_course_get_enrolled_courses_by_timeline_classification"
        body, _ = await self._get_text(f"{self.base_url}/my/")
        sesskey = parse_sesskey(body)
        if not sesskey:
            return None
        args = {"offset": 0, "limit": 0, "classification": "all", "sort": "fullname"}
        async with self.session.post(
            f"{self.base_url}/lib/ajax/service.php",
            params={"sesskey": sesskey, "info": method},
            json=[{"index": 0, "methodname": method, "args": args}],
        ) as resp:
            if resp.status >= 400:
                return None
            try:
                return parse_ajax_courses(await resp.json(content_type=None), self.base_url)
            except ValueError:
                return None

    async def fetch_courses(self) -> list[ParsedCourse]:
        courses = await self._ajax_courses()
        if courses is not None:
            return courses
        candidates = (
            f"{self.base_url}/my/courses.php",
            f"{self.base_url}/my/",
            f"{self.base_url}/",
        )
        for url in candidates:
            try:
                body, final_url = await self._get_text(url)
            except MoodleError:
                continue
            courses = parse_courses_html(body, final_url)
            if courses:
                return courses
        return []

    async def fetch_course_items(self, course_id: int) -> list[ParsedItem]:
        url = f"{self.base_url}/course/view.php?id={course_id}"
        body, final_url = await self._get_text(url)
        return parse_course_items_html(body, final_url, course_id)

    async def fetch_item_details(self, item: ParsedItem) -> ParsedItem:
        body, final_url = await self._get_text(item.url)
        return parse_assignment_html(
            body,
            final_url,
            course_id=item.course_id,
            item_id=item.item_id,
            title=item.title,
            url=item.url,
            kind=item.kind,
        )

    async def download_file(self, url: str, target_dir: Path, preferred_name: str = "") -> tuple[Path, str]:
        """Biriktirilgan faylni yuklab oladi. Qaytaradi: (saqlangan_yol, mime_type)."""
        target_dir.mkdir(parents=True, exist_ok=True)
        async with self.session.get(url, allow_redirects=True) as resp:
            if resp.status >= 400:
                raise MoodleError(f"Fayl yuklanmadi ({resp.status}): {url}")
            content_type = resp.headers.get("Content-Type", "").split(";")[0].strip()
            raw_name = preferred_name or unquote(Path(urlparse(str(resp.url)).path).name) or "fayl"
            filename = _safe_filename(raw_name)
            if "." not in filename and content_type:
                ext = mimetypes.guess_extension(content_type) or ""
                filename = f"{filename}{ext}"
            dest = target_dir / filename
            total = 0
            with dest.open("wb") as fh:
                async for chunk in resp.content.iter_chunked(65536):
                    total += len(chunk)
                    if total > MAX_ATTACHMENT_BYTES:
                        fh.close()
                        dest.unlink(missing_ok=True)
                        raise MoodleError(f"Fayl juda katta (>20 MB): {filename}")
                    fh.write(chunk)
        mime = content_type or (mimetypes.guess_type(dest.name)[0] or "application/octet-stream")
        return dest, mime

    async def _quiz_page(self, body: str, url: str, cmid: str) -> QuizPage:
        """Urinish sahifasini tekshirib o'qiydi: xato yoki begona sahifa bo'sh test bo'lib ko'rinmasin."""
        error = quiz_error_text(body)
        if error:
            raise MoodleError(f"Moodle rad etdi: {error}")
        name = _page_name(url)
        if name in ("review.php", "view.php"):
            raise MoodleError("Bu urinish Moodle'da yopilgan (vaqti tugagan yoki yakunlangan).")
        if name not in ("attempt.php", "summary.php"):
            raise MoodleError(f"Test sahifasi o'rniga boshqa sahifa ochildi ({name or url}).")
        page = parse_quiz_attempt_page(body, url, cmid=cmid)
        if not page.is_summary and not page.questions:
            raise MoodleError("Sahifadan savollarni o'qib bo'lmadi — testni Moodle saytida oching.")
        return page

    async def _load_images(self, page: QuizPage) -> QuizPage:
        for image in (image for q in page.questions for image in q.images):
            if image.url.startswith("data:"):
                head, _, payload = image.url.partition(",")
                if head.endswith(";base64"):
                    try:
                        image.data = base64.b64decode(payload)
                        image.mime_type = head[5:].split(";")[0]
                    except binascii.Error:
                        pass
                continue
            if urlparse(image.url).netloc != urlparse(self.base_url).netloc:
                continue  # begona saytga so'rov yuborilmaydi — chatda havolasi ko'rsatiladi
            try:
                async with self.session.get(image.url) as resp:
                    mime = resp.headers.get("Content-Type", "").split(";")[0].strip()
                    if resp.status < 400 and mime.startswith("image/") and (resp.content_length or 0) <= MAX_IMAGE_BYTES:
                        image.data, image.mime_type = await resp.read(), mime
            except (aiohttp.ClientError, TimeoutError):
                continue
        return page

    async def _post_quiz(self, url: str, data: dict[str, str] | list[tuple[str, str]]) -> tuple[str, str]:
        async with self.session.post(url, data=data, allow_redirects=True) as resp:
            body, final_url = await resp.text(errors="replace"), str(resp.url)
            error = quiz_error_text(body)
            if error or resp.status >= 400:
                raise MoodleError(f"Moodle rad etdi: {error or f'HTTP {resp.status}'}")
        return body, final_url

    async def start_or_resume_quiz(self, quiz_url: str, *, confirmed: bool = False) -> QuizPage:
        """Test urinishini davom ettiradi yoki yangi urinish boshlaydi (parolsiz testlar uchun).

        Moodle tasdiq so'rasa (vaqt cheklovi), `confirmed` bo'lmaguncha urinish boshlanmaydi.
        """
        body, final_url = await self._get_text(quiz_url)
        info = parse_quiz_start_info(body, final_url)
        if info.attempt_url:
            return await self.fetch_quiz_page(info.attempt_url, cmid=info.cmid)
        if info.requires_password:
            raise MoodleError("Bu test parol bilan himoyalangan — uni Moodle sahifasida oching.")
        if not info.start_action:
            raise MoodleError("Testni boshlash tugmasi topilmadi (muddati tugagan yoki urinishlar qolmagan).")
        after_html, after_url = await self._post_quiz(info.start_action, info.start_fields)
        if _page_name(after_url) == "startattempt.php":
            if re.search(r'name=["\']quizpassword["\']', after_html, re.I):
                raise MoodleError("Bu test parol talab qiladi — uni Moodle sahifasida oching.")
            preflight = parse_preflight_form(after_html, after_url)
            if preflight is None:
                raise MoodleError("Test sahifasiga o'tib bo'lmadi.")
            action, fields, notice = preflight
            if not confirmed:
                raise QuizConfirmNeeded(notice)
            after_html, after_url = await self._post_quiz(action, fields)
        return await self._load_images(await self._quiz_page(after_html, after_url, info.cmid))

    async def fetch_quiz_page(self, attempt_url: str, cmid: str = "") -> QuizPage:
        body, final_url = await self._get_text(attempt_url)
        return await self._load_images(await self._quiz_page(body, final_url, cmid))

    async def _refreshed(self, page: QuizPage) -> QuizPage:
        """Shu sahifani joriy sessiyada qayta ochadi: `sesskey` har kirishda yangi, eskisini Moodle rad etadi."""
        body, final_url = await self._get_text(page.url)
        fresh = await self._quiz_page(body, final_url, page.cmid)
        if fresh.attempt_id != page.attempt_id or fresh.is_summary != page.is_summary or (
            [q.slot for q in fresh.questions] != [q.slot for q in page.questions]
        ):
            raise MoodleError("Test sahifasi Moodle'da o'zgargan — testni qaytadan oching.")
        return fresh

    async def submit_quiz_page(self, page: QuizPage, answers: dict[str, list[str]]) -> QuizPage:
        """Foydalanuvchi tanlagan javoblarni Moodle'ga yuboradi va keyingi sahifani qaytaradi."""
        page = await self._refreshed(page)
        data: list[tuple[str, str]] = list(page.hidden_fields.items())
        for q in page.questions:
            if q.sequencecheck_name:
                data.append((q.sequencecheck_name, q.sequencecheck_value))
            chosen = answers.get(q.slot, [])
            if q.text_name:
                data.append((q.text_name, chosen[0] if chosen else q.text_value))
            elif not q.is_multi:
                if chosen and q.options:
                    data.append((q.options[0].name, chosen[0]))
            else:
                data.extend((opt.name, opt.value) for opt in q.options if f"{opt.name}:{opt.value}" in chosen)
        data.append((page.next_button_name, page.next_button_value))
        body, final_url = await self._post_quiz(page.action_url, data)
        return await self._load_images(await self._quiz_page(body, final_url, page.cmid))

    async def finish_quiz_attempt(self, summary_page: QuizPage) -> str:
        """Foydalanuvchi tasdiqlagandan keyin urinishni yakunlaydi va natija xulosasini qaytaradi."""
        if not summary_page.is_summary:
            raise MoodleError("Avval barcha sahifalardagi javoblarni saqlang.")
        page = await self._refreshed(summary_page)
        payload = {
            "attempt": page.attempt_id,
            "finishattempt": "1",
            "timeup": "0",
            "slots": "",
            "cmid": page.cmid,
            "sesskey": page.sesskey,
        }
        body, final_url = await self._post_quiz(page.finish_action_url, payload)
        if _page_name(final_url) not in ("review.php", "view.php"):
            raise MoodleError("Moodle test yakunlanganini tasdiqlamadi — saytda tekshiring.")
        return parse_quiz_review_summary(body)
