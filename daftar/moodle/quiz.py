"""Moodle test (quiz) HTML sahifalarini parse qilish — foydalanuvchi o'zi javob tanlashi uchun.

Bu modul faqat savollar, variantlar, `Next` / `Finish` formalari va yakuniy natija
matnini ajratib beradi. AI yordamida avtomatik javob kiritish yo'q.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import parse_qs, urljoin, urlparse

_WS = re.compile(r"\s+")


def _clean(value: str) -> str:
    return _WS.sub(" ", html.unescape(value)).strip()


def _strip_tags(fragment: str) -> str:
    cleaned = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", fragment, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<br\s*/?>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"</p\s*>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    lines = [_clean(line) for line in cleaned.splitlines()]
    return "\n".join(line for line in lines if line).strip()


@dataclass
class QuizOption:
    name: str
    value: str
    input_type: str
    """radio | checkbox | select"""
    label: str
    checked: bool = False


@dataclass
class QuizImage:
    number: int
    """Matndagi `[N-rasm]` belgisi raqami."""
    url: str
    data: bytes | None = None
    mime_type: str = ""


@dataclass
class QuizQuestion:
    number: str
    slot: str
    text: str
    options: list[QuizOption] = field(default_factory=list)
    sequencecheck_name: str = ""
    sequencecheck_value: str = ""
    text_name: str = ""
    """Javob yoziladigan maydon nomi (qisqa javob, son, esse); variantli savolda bo'sh."""
    text_value: str = ""
    images: list[QuizImage] = field(default_factory=list)

    @property
    def is_multi(self) -> bool:
        return any(opt.input_type == "checkbox" for opt in self.options)


@dataclass
class QuizPage:
    attempt_id: str
    cmid: str
    url: str
    action_url: str
    sesskey: str
    page: int
    questions: list[QuizQuestion] = field(default_factory=list)
    hidden_fields: dict[str, str] = field(default_factory=dict)
    next_button_name: str = "next"
    next_button_value: str = "Next page"
    has_next: bool = False
    is_summary: bool = False
    finish_action_url: str = ""
    page_urls: list[str] = field(default_factory=list)
    """Sahifalar bo'yicha navbat tugmalari (agar Moodle ochiq navigatsiyaga ruxsat bersa)."""


@dataclass
class QuizStartInfo:
    cmid: str
    attempt_url: str | None = None
    start_action: str | None = None
    start_fields: dict[str, str] = field(default_factory=dict)
    requires_password: bool = False
    info_text: str = ""


class _FormParser(HTMLParser):
    def __init__(self, target_id_or_hint: str) -> None:
        super().__init__(convert_charrefs=True)
        self.hint = target_id_or_hint.lower()
        self.in_form = False
        self.captured = False
        self.action = ""
        self.hidden: dict[str, str] = {}
        self.buttons: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        a = {k.lower(): (v or "") for k, v in attrs}
        if t == "form" and not self.captured:
            action = a.get("action", "")
            fid = a.get("id", "")
            if self.hint in action.lower() or self.hint in fid.lower():
                self.in_form = True
                self.action = action
        elif self.in_form and t == "input":
            itype = a.get("type", "").lower()
            name = a.get("name", "")
            value = a.get("value", "")
            if itype == "hidden" and name:
                self.hidden[name] = value
            elif itype == "submit" and name:
                self.buttons.append((name, value))

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "form" and self.in_form:
            self.in_form = False
            self.captured = True


def _extract_param(url: str, key: str) -> str:
    parsed = parse_qs(urlparse(url).query)
    values = parsed.get(key)
    return values[0] if values else ""


def quiz_error_text(page_html: str) -> str:
    """Moodle xato sahifasidagi matn (masalan, sessiya eskirgan); xato bo'lmasa — bo'sh satr."""
    m = re.search(
        r'<(p|div)[^>]+class=["\'][^"\']*\berrormessage\b[^"\']*["\'][^>]*>(.*?)</\1>', page_html, re.I | re.S
    )
    if m:
        return _strip_tags(m.group(2)) or "noma'lum xato"
    if re.search(r'data-rel=["\']fatalerror["\']', page_html, re.I):
        return "noma'lum xato"
    return ""


def parse_preflight_form(page_html: str, page_url: str) -> tuple[str, dict[str, str], str] | None:
    """Vaqt cheklangan test oldidagi tasdiqlash formasi: (manzil, maydonlar, ogohlantirish matni)."""
    m = re.search(r"<form\b(?:(?!</form>).)*?_qf__\w*preflight\w*.*?</form>", page_html, re.I | re.S)
    if not m:
        return None
    form = _FormParser("")
    form.feed(m.group(0))
    fields = dict(form.hidden)
    for name, value in form.buttons:
        if name == "submitbutton":
            fields[name] = value
    return urljoin(page_url, html.unescape(form.action)), fields, _strip_tags(m.group(0))[:400]


def parse_quiz_start_info(page_html: str, base_url: str) -> QuizStartInfo:
    """Quiz bosh sahifasidan boshlash/davom ettirish formasini ajratadi."""
    cmid = _extract_param(base_url, "id") or _extract_param(base_url, "cmid")
    requires_password = bool(re.search(r'name=["\']quizpassword["\']', page_html, re.IGNORECASE))

    attempt_match = re.search(
        r'href=["\']([^"\']*/mod/quiz/attempt\.php\?[^"\']+)["\']',
        page_html,
        flags=re.IGNORECASE,
    )
    attempt_url = urljoin(base_url, html.unescape(attempt_match.group(1))) if attempt_match else None

    form = _FormParser("startattempt.php")
    form.feed(page_html)
    start_action = urljoin(base_url, form.action) if form.captured and form.action else None
    if not cmid and "cmid" in form.hidden:
        cmid = form.hidden["cmid"]

    info_parts: list[str] = []
    for m in re.finditer(r'<div[^>]+class=["\'][^"\']*quizinfo[^"\']*["\'][^>]*>(.*?)</div>', page_html, re.I | re.S):
        txt = _strip_tags(m.group(1))
        if txt:
            info_parts.append(txt)
    if not info_parts:
        m = re.search(r'<div[^>]+id=["\']intro["\'][^>]*>(.*?)</div>', page_html, re.I | re.S)
        if m:
            info_parts.append(_strip_tags(m.group(1)))

    return QuizStartInfo(
        cmid=cmid,
        attempt_url=attempt_url,
        start_action=start_action,
        start_fields=form.hidden,
        requires_password=requires_password,
        info_text="\n".join(info_parts)[:1000],
    )


def _split_question_blocks(page_html: str) -> list[str]:
    starts = [m.start() for m in re.finditer(r'<div[^>]+id=["\']question-\d+-\d+["\'][^>]*>', page_html, re.I)]
    if not starts:
        starts = [m.start() for m in re.finditer(r'<div[^>]+class=["\'][^"\']*\bque\b[^"\']*["\']', page_html, re.I)]
    if not starts:
        return []
    blocks: list[str] = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(page_html)
        blocks.append(page_html[start:end])
    return blocks


def _inner_div(block: str, open_end: int) -> str:
    """Ochilgan `<div>` ning butun ichki qismi — ichma-ich div'lar bilan birga."""
    depth = 1
    for m in re.finditer(r"<(/?)div\b[^>]*>", block[open_end:], re.I):
        depth += -1 if m.group(1) else 1
        if depth == 0:
            return block[open_end : open_end + m.start()]
    return block[open_end:]


def _div_by(block: str, attr_pattern: str) -> str:
    m = re.search(rf"<div\b[^>]*{attr_pattern}[^>]*>", block, re.I)
    return _inner_div(block, m.end()) if m else ""


def _attr(tag: str, name: str) -> str:
    m = re.search(rf'(?<![\w-]){name}=(["\'])(.*?)\1', tag, re.I | re.S)
    return html.unescape(m.group(2)) if m else ""


def _mark_images(block: str, page_url: str) -> tuple[str, list[QuizImage]]:
    """Rasmlar o'rniga `[N-rasm]` qo'yadi va manzillarini yig'adi (Moodle belgichalari hisobga olinmaydi)."""
    images: list[QuizImage] = []

    def replace(m: re.Match[str]) -> str:
        src = _attr(m.group(0), "src")
        if not src or "/theme/" in src or re.search(r"\b(icon|questionflagimage)\b", _attr(m.group(0), "class")):
            return " "
        images.append(QuizImage(len(images) + 1, src if src.startswith("data:") else urljoin(page_url, src)))
        return f" [{len(images)}-rasm] "

    return re.sub(r"<img\b[^>]*>", replace, block, flags=re.I), images


def _choice_options(block: str) -> list[QuizOption]:
    labels_by_for: dict[str, str] = {}
    for lm in re.finditer(r'<label[^>]+for=["\']([^"\']+)["\'][^>]*>(.*?)</label>', block, re.I | re.S):
        labels_by_for[html.unescape(lm.group(1))] = _strip_tags(lm.group(2))

    options: list[QuizOption] = []
    for im in re.finditer(r"<input\b[^>]*>", block, re.I):
        tag = im.group(0)
        input_type, name, value = _attr(tag, "type").lower(), _attr(tag, "name"), _attr(tag, "value")
        if input_type not in ("radio", "checkbox") or not name or name.endswith(":flagged"):
            continue
        if value == "-1":  # Moodle "Clear my choice" yashirin qiymati
            continue
        label = labels_by_for.get(_attr(tag, "id"), "")
        labelled_by = _attr(tag, "aria-labelledby").split()
        if not label and labelled_by:
            inner = _div_by(block, rf'(?<![\w-])id=["\']{re.escape(labelled_by[0])}["\']')
            inner = re.sub(r'<span[^>]+class=["\']answernumber["\'][^>]*>.*?</span>', "", inner, flags=re.I | re.S)
            label = _strip_tags(inner)
        options.append(
            QuizOption(
                name=name,
                value=value,
                input_type=input_type,
                label=label or f"Variant {value}",
                checked=bool(re.search(r"\schecked\b", tag, re.I)),
            )
        )
    return options


def _select_questions(block: str, base: QuizQuestion) -> list[QuizQuestion]:
    """Moslashtirish savoli: har bir ro'yxat alohida variantli savolga aylanadi (slot `5.1`, `5.2`...)."""
    parts: list[QuizQuestion] = []
    for m in re.finditer(r"(<select\b[^>]*>)(.*?)</select>", block, re.I | re.S):
        name = _attr(m.group(1), "name")
        if not name:
            continue
        options = [
            QuizOption(
                name=name,
                value=_attr(om.group(1), "value"),
                input_type="select",
                label=_strip_tags(om.group(2)),
                checked=bool(re.search(r"\sselected\b", om.group(1), re.I)),
            )
            for om in re.finditer(r"(<option\b[^>]*>)(.*?)(?=</option>|<option\b|$)", m.group(2), re.I | re.S)
            if _attr(om.group(1), "value") not in ("", "0")  # "Choose..."
        ]
        stems = re.findall(r'<td[^>]+class=["\'][^"\']*\btext\b[^"\']*["\'][^>]*>(.*?)</td>', block[: m.start()], re.I | re.S)
        stem = _strip_tags(stems[-1]) if stems else f"{len(parts) + 1}-bo'sh joy"
        first = not parts
        parts.append(
            QuizQuestion(
                number=f"{base.number}.{len(parts) + 1}",
                slot=f"{base.slot}.{len(parts) + 1}",
                text=f"{base.text}\n👉 {stem}",
                options=options,
                sequencecheck_name=base.sequencecheck_name if first else "",
                sequencecheck_value=base.sequencecheck_value if first else "",
                images=base.images if first else [],
            )
        )
    return parts


def _parse_question_block(raw_block: str, fallback_idx: int, page_url: str = "") -> list[QuizQuestion]:
    block, images = _mark_images(raw_block, page_url)
    num_match = re.search(r'<span[^>]+class=["\'][^"\']*qno[^"\']*["\'][^>]*>(.*?)</span>', block, re.I | re.S)
    slot_match = re.search(r'id=["\']question-\d+-(\d+)["\']', block, re.I)
    seq_tag = next((t for t in re.findall(r"<input\b[^>]*>", block, re.I) if _attr(t, "name").endswith(":sequencecheck")), "")
    question = QuizQuestion(
        number=_strip_tags(num_match.group(1)) if num_match else str(fallback_idx),
        slot=slot_match.group(1) if slot_match else str(fallback_idx),
        text=_strip_tags(_div_by(block, r'class=["\'][^"\']*\bqtext\b[^"\']*["\']'))[:1500],
        options=_choice_options(block),
        sequencecheck_name=_attr(seq_tag, "name"),
        sequencecheck_value=_attr(seq_tag, "value"),
        images=images,
    )
    if question.options:
        return [question]
    selects = _select_questions(block, question)
    if selects:
        return selects
    for tag in re.findall(r"<input\b[^>]*>", block, re.I):
        if _attr(tag, "type").lower() in ("text", "number") and _attr(tag, "name"):
            question.text_name, question.text_value = _attr(tag, "name"), _attr(tag, "value")
            return [question]
    area = re.search(r"(<textarea\b[^>]*>)(.*?)</textarea>", block, re.I | re.S)
    if area and not _attr(area.group(1), "name").endswith("-comment"):
        question.text_name = _attr(area.group(1), "name")
        question.text_value = _strip_tags(html.unescape(area.group(2)))
    return [question] if question.text or question.text_name else []


def parse_quiz_attempt_page(page_html: str, page_url: str, cmid: str = "") -> QuizPage:
    """Test urinishi sahifasini (`attempt.php` yoki `summary.php`) parse qiladi."""
    is_summary = "summary.php" in page_url or bool(
        re.search(r'class=["\'][^"\']*quizsummaryofattempt[^"\']*["\']', page_html, re.I)
    )
    resolved_cmid = cmid or _extract_param(page_url, "cmid")
    attempt_id = _extract_param(page_url, "attempt")
    raw_page = _extract_param(page_url, "page")
    page_num = int(raw_page) if raw_page.isdigit() else 0

    form = _FormParser("processattempt.php")
    form.feed(page_html)
    action_url = urljoin(page_url, form.action) if form.captured and form.action else urljoin(page_url, "processattempt.php")
    attempt_id = attempt_id or form.hidden.get("attempt", "")
    resolved_cmid = resolved_cmid or form.hidden.get("cmid", "")
    sesskey = form.hidden.get("sesskey", "")
    if "thispage" in form.hidden and form.hidden["thispage"].isdigit():
        page_num = int(form.hidden["thispage"])

    next_name = "next"
    next_value = "Next page"
    has_next = False
    for bname, bval in form.buttons:
        if bname == "next":
            next_name, next_value = bname, bval or "Next page"
            has_next = form.hidden.get("nextpage") != "-1"  # -1 — oxirgi sahifa
            break

    questions: list[QuizQuestion] = []
    if not is_summary:
        for idx, block in enumerate(_split_question_blocks(page_html), start=1):
            questions.extend(_parse_question_block(block, idx, page_url))

    # Navigatsiya havolalarini yig'ish (full quiz ko'rish imkonini tekshirish uchun)
    page_urls_map: dict[int, str] = {}
    for m in re.finditer(r'href=["\']([^"\']*/mod/quiz/attempt\.php\?[^"\']+)["\']', page_html, re.I):
        href = urljoin(page_url, html.unescape(m.group(1)))
        if attempt_id and _extract_param(href, "attempt") != attempt_id:
            continue
        p = _extract_param(href, "page")
        p_idx = int(p) if p.isdigit() else 0
        page_urls_map.setdefault(p_idx, href)
    page_urls = [page_urls_map[k] for k in sorted(page_urls_map)]

    return QuizPage(
        attempt_id=attempt_id,
        cmid=resolved_cmid,
        url=page_url,
        action_url=action_url,
        sesskey=sesskey,
        page=page_num,
        questions=questions,
        hidden_fields=form.hidden,
        next_button_name=next_name,
        next_button_value=next_value,
        has_next=has_next,
        is_summary=is_summary,
        finish_action_url=action_url if is_summary else "",
        page_urls=page_urls,
    )


def parse_quiz_review_summary(page_html: str) -> str:
    """Test yakunlangandan keyingi baho/natija satrlarini ajratadi."""
    lines: list[str] = []
    for label in ("Grade", "Marks", "State", "Status", "Baho", "Ball", "Holat", "Оценка", "Баллы", "Состояние", "Статус"):
        m = re.search(
            rf"<th[^>]*>\s*{label}[^<]*</th>\s*<td[^>]*>(.*?)</td>",
            page_html,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if m:
            val = _strip_tags(m.group(1))
            if val:
                lines.append(f"• {label}: {val}")
    if lines:
        return "\n".join(lines[:6])
    plain = _strip_tags(page_html)
    for line in plain.splitlines():
        if re.search(r"(grade|baho|marks|finished|yakunlandi|completed|оценка)", line, re.I):
            lines.append(line)
            if len(lines) >= 4:
                break
    return "\n".join(lines) if lines else "Test yakunlandi. Batafsil natijani Moodle sahifasida ko'rishingiz mumkin."
