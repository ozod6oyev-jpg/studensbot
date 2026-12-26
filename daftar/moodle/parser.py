"""Moodle HTML sahifalari va biriktirilgan fayllarni parse qilish (kutubxonasiz, stdlib)."""

from __future__ import annotations

import html
import re
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse
from xml.etree import ElementTree as ET

from daftar.moodle.dates import DATE_PATTERN
from daftar.moodle.status import read_site_status

_WS = re.compile(r"\s+")
_COURSE_ID = re.compile(r"/course/view\.php\?[^#]*\bid=(\d+)")
_MOD_LINK = re.compile(r"/mod/(assign|quiz|resource)/view\.php\?[^#]*\bid=(\d+)")
_CAPTCHA_HINTS = re.compile(
    r"(g-recaptcha|h-captcha|cf-turnstile|recaptcha/api|verify you are human|captcha_element)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class LoginFormInfo:
    action: str
    logintoken: str | None
    has_captcha: bool


@dataclass(frozen=True)
class ParsedCourse:
    course_id: int
    fullname: str
    url: str


@dataclass(frozen=True)
class ParsedAttachment:
    name: str
    url: str


@dataclass(frozen=True)
class ParsedItem:
    item_id: int
    course_id: int
    kind: str
    title: str
    url: str
    description: str = ""
    opens_at: str | None = None
    closes_at: str | None = None
    site_status: str = ""
    site_grade: str = ""
    attachments: list[ParsedAttachment] = field(default_factory=list)


def _clean_text(value: str) -> str:
    return _WS.sub(" ", html.unescape(value)).strip()


class _LinkCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            attr_map = dict(attrs)
            href = attr_map.get("href")
            if href:
                self._href = href
                self._chunks = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._chunks.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._href is not None:
            self.links.append((self._href, _clean_text("".join(self._chunks))))
            self._href = None
            self._chunks = []


class _LoginFormParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_login_form = False
        self.action: str | None = None
        self.logintoken: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = dict(attrs)
        if t == "form":
            action = attr_map.get("action") or ""
            form_id = attr_map.get("id") or ""
            if "login" in action.lower() or "login" in form_id.lower():
                self.in_login_form = True
                self.action = action or self.action
        elif t == "input" and self.in_login_form and attr_map.get("name") == "logintoken":
            self.logintoken = attr_map.get("value") or ""

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "form" and self.in_login_form:
            self.in_login_form = False


def parse_login_form(page_html: str, base_url: str) -> LoginFormInfo:
    parser = _LoginFormParser()
    parser.feed(page_html)
    action = urljoin(base_url.rstrip("/") + "/", parser.action or "/login/index.php")
    return LoginFormInfo(
        action=action,
        logintoken=parser.logintoken,
        has_captcha=bool(_CAPTCHA_HINTS.search(page_html)),
    )


def parse_courses_html(page_html: str, base_url: str) -> list[ParsedCourse]:
    collector = _LinkCollector()
    collector.feed(page_html)
    found: dict[int, ParsedCourse] = {}
    for href, text in collector.links:
        abs_url = urljoin(base_url.rstrip("/") + "/", href)
        match = _COURSE_ID.search(abs_url)
        if not match or not text:
            continue
        course_id = int(match.group(1))
        if course_id <= 1:
            continue
        prev = found.get(course_id)
        if prev is None or len(text) > len(prev.fullname):
            found[course_id] = ParsedCourse(
                course_id=course_id,
                fullname=text[:140],
                url=abs_url,
            )
    return list(found.values())


def parse_course_items_html(page_html: str, base_url: str, course_id: int) -> list[ParsedItem]:
    collector = _LinkCollector()
    collector.feed(page_html)
    found: dict[int, ParsedItem] = {}
    for href, text in collector.links:
        abs_url = urljoin(base_url.rstrip("/") + "/", href)
        match = _MOD_LINK.search(abs_url)
        if not match or not text:
            continue
        kind, raw_id = match.group(1), match.group(2)
        item_id = int(raw_id)
        title = re.sub(r"\s+(Assignment|Topshiriq|Quiz|Test|File|Fayl)\s*$", "", text, flags=re.IGNORECASE)
        found.setdefault(
            item_id,
            ParsedItem(
                item_id=item_id,
                course_id=course_id,
                kind=kind,
                title=title.strip()[:200] or f"{kind} #{item_id}",
                url=abs_url,
            ),
        )
    return list(found.values())


def _strip_tags(fragment: str) -> str:
    cleaned = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", fragment, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<br\s*/?>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"</p\s*>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    lines = [_clean_text(line) for line in cleaned.splitlines()]
    return "\n".join(line for line in lines if line).strip()


_OPEN_LABELS = r"(?:Opened|Opens|Open|Allow submissions from|Ochilgan|Ochiladi|Открыто|Разрешить сдачу с)"
_CLOSE_LABELS = r"(?:Due|Closed|Closes|Close|Cut-off date|Tugaydi|Yopiladi|Topshirish muddati|Срок сдачи|Закрыто)"


def _extract_date_for(text: str, label_pattern: str) -> str | None:
    # Yorliqdan keyin faqat hafta kuni va sana kelishi mumkin: «Open course index» sana emas
    pattern = rf"\b{label_pattern}\s*:?\s*(?:[^\W\d]+,?\s+)?({DATE_PATTERN})"
    match = re.search(pattern, text, re.IGNORECASE)
    return _clean_text(match.group(1)) if match else None


def parse_assignment_html(
    page_html: str,
    base_url: str,
    course_id: int,
    item_id: int,
    title: str,
    url: str,
    kind: str = "assign",
) -> ParsedItem:
    """Topshiriq yoki test sahifasidan tavsif, ochilish/yopilish sanalari va biriktirilgan fayllarni ajratadi."""
    intro_match = re.search(
        r'id=["\']intro["\'][^>]*>(.*?)</div>\s*(?:<div[^>]+class=["\'](?:fileuploadsubmission|activity-dates|submissionstatustable|quizinfo))',
        page_html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if intro_match:
        description = _strip_tags(intro_match.group(1))
    else:
        fallback = re.search(r'<div[^>]+id=["\']intro["\'][^>]*>(.*?)</div>', page_html, re.IGNORECASE | re.DOTALL)
        description = _strip_tags(fallback.group(1)) if fallback else ""

    plain = _strip_tags(page_html)
    opens_at = _extract_date_for(plain, _OPEN_LABELS)
    closes_at = _extract_date_for(plain, _CLOSE_LABELS)
    site_status, site_grade = read_site_status(page_html, kind)

    collector = _LinkCollector()
    collector.feed(page_html)
    attachments: list[ParsedAttachment] = []
    seen_urls: set[str] = set()
    for href, text in collector.links:
        if "pluginfile.php" not in href:
            continue
        abs_url = urljoin(base_url.rstrip("/") + "/", href)
        if abs_url in seen_urls:
            continue
        seen_urls.add(abs_url)
        path_name = unquote(Path(urlparse(abs_url).path).name)
        name = text or path_name or "fayl"
        attachments.append(ParsedAttachment(name=name[:120], url=abs_url))

    return ParsedItem(
        item_id=item_id,
        course_id=course_id,
        kind=kind,
        title=title,
        url=url,
        description=description[:4000],
        opens_at=opens_at,
        closes_at=closes_at,
        site_status=site_status,
        site_grade=site_grade,
        attachments=attachments,
    )


def extract_file_text(path: Path, max_chars: int = 8000) -> str:
    """TXT/MD/CSV/HTML/DOCX fayllardan matn ajratadi (PDF va rasmlar Gemini'ga bevosita yuboriladi)."""
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md", ".csv", ".json", ".py", ".tex"}:
        return path.read_text("utf-8", errors="replace")[:max_chars]
    if suffix in {".html", ".htm"}:
        return _strip_tags(path.read_text("utf-8", errors="replace"))[:max_chars]
    if suffix == ".docx":
        try:
            with zipfile.ZipFile(path) as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            texts = [elem.text for elem in root.iter() if elem.tag.endswith("}t") and elem.text]
            return _clean_text(" ".join(texts))[:max_chars]
        except Exception:
            return ""
    return ""


@dataclass
class MoodleAccount:
    """Saytga kirgan foydalanuvchining o'z profili."""

    full_name: str = ""
    details: list[tuple[str, str]] = field(default_factory=list)
    courses: list[ParsedCourse] = field(default_factory=list)


def _plain(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def parse_profile_html(page_html: str) -> MoodleAccount:
    """`/user/profile.php`: ism va «Email», «Shahar», «Oxirgi kirish» kabi qatorlar."""
    account = MoodleAccount()
    for pattern in (
        r'<span[^>]+class="[^"]*\busertext\b[^"]*"[^>]*>(.*?)</span>',
        r'class="[^"]*\bpage-header-headings\b[^"]*"[^>]*>\s*<h\d[^>]*>(.*?)</h\d>',
        r"<title>([^:|<]+)",
    ):
        m = re.search(pattern, page_html, re.I | re.S)
        if m and _plain(m.group(1)):
            account.full_name = _plain(m.group(1))[:120]
            break
    for m in re.finditer(r"<dt\b[^>]*>(.*?)</dt>\s*<dd\b[^>]*>(.*?)</dd>", page_html, re.I | re.S):
        label, value = _plain(m.group(1)), _plain(m.group(2))
        if label and value and "/course=" not in m.group(2) and "course=" not in m.group(2):
            account.details.append((label[:60], value[:200]))
    return account


def parse_sesskey(page_html: str) -> str:
    m = re.search(r'"sesskey"\s*:\s*"(\w+)"', page_html) or re.search(r"[?&;]sesskey=(\w+)", page_html)
    return m.group(1) if m else ""


def parse_ajax_courses(payload: object, base_url: str) -> list[ParsedCourse] | None:
    """Moodle 4 kurslar ro'yxati (AJAX javobi); javob xato bo'lsa — `None`."""
    try:
        reply = payload[0]  # type: ignore[index]
        if reply["error"]:
            return None
        return [
            ParsedCourse(
                course_id=int(c["id"]),
                fullname=_plain(html.unescape(c["fullname"]))[:140],
                url=f"{base_url}/course/view.php?id={int(c['id'])}",
            )
            for c in reply["data"]["courses"]
        ]
    except (KeyError, IndexError, TypeError, ValueError):
        return None
