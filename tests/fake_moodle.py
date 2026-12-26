"""Sinov uchun mahalliy Moodle: haqiqiy Moodle kabi sessiya, sesskey, sahifalar va baholash.

Haqiqiy saytga ulanmaydi. Muhim xatti-harakatlar takrorlangan: `sesskey` har kirishda yangilanadi va
eskisi rad etiladi; vaqt cheklangan test boshlashdan oldin tasdiqlash sahifasini ko'rsatadi.
"""

from __future__ import annotations

import base64
import json
import secrets
import threading
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, parse_qsl, urlparse

USER, PASSWORD = "talaba", "parol-1"
COURSE, QUIZ, ATTEMPT = 12, 501, 77
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


def _que(slot: int, kind: str, text: str, body: str) -> str:
    q = f"q{ATTEMPT}:{slot}_"
    return f"""<div id="question-{ATTEMPT}-{slot}" class="que {kind} deferredfeedback notyetanswered">
<div class="info"><h3 class="no">Question <span class="qno">{slot}</span></h3>
<div class="questionflag editable"><input type="hidden" name="{q}:flagged" value="0" />
<input type="checkbox" id="{q}:flaggedcheckbox" name="{q}:flagged" value="1" /></div></div>
<div class="content"><div class="formulation clearfix"><h4 class="accesshide">Question text</h4>
<input type="hidden" name="{q}:sequencecheck" value="1" />
<div class="qtext"><div class="clearfix"><p>{text}</p></div></div>{body}</div></div></div>"""


def _choices(slot: int, labels: list[str], saved: dict[str, str], *, multi: bool = False) -> str:
    q, rows = f"q{ATTEMPT}:{slot}_", []
    for i, label in enumerate(labels):
        name = f"{q}choice{i}" if multi else f"{q}answer"
        value, fid = ("1" if multi else str(i)), f"{q}{'choice' if multi else 'answer'}{i}"
        checked = ' checked="checked"' if saved.get(name) == value else ""
        hidden = f'<input type="hidden" name="{name}" value="0" />' if multi else ""
        rows.append(
            f'<div class="r{i % 2}">{hidden}<input type="{"checkbox" if multi else "radio"}" name="{name}" '
            f'value="{value}" id="{fid}" aria-labelledby="{fid}_label"{checked} />'
            f'<div class="d-flex w-auto" id="{fid}_label" data-region="answer-label">'
            f'<span class="answernumber">{"abcdefgh"[i]}. </span><div class="flex-fill ml-1">{label}</div></div></div>'
        )
    clear = "" if multi else f'<input type="radio" name="{q}answer" value="-1" id="{q}answer-1" class="sr-only" />'
    return f'<fieldset class="ablock no-overflow"><div class="answer">{"".join(rows)}</div>{clear}</fieldset>'


def _text_input(slot: int, saved: dict[str, str]) -> str:
    name = f"q{ATTEMPT}:{slot}_answer"
    return (
        f'<div class="ablock form-inline"><label for="{name}">Answer: </label><span class="answer">'
        f'<input type="text" name="{name}" value="{saved.get(name, "")}" id="{name}" size="30" /></span></div>'
    )


def _match(slot: int, saved: dict[str, str]) -> str:
    rows = []
    for i, stem in enumerate(("sin 0", "cos 0")):
        name = f"q{ATTEMPT}:{slot}_sub{i}"
        opts = "".join(
            f'<option value="{v}"{" selected" if saved.get(name) == str(v) else ""}>{t}</option>'
            for v, t in ((0, "Choose..."), (1, "1"), (2, "0"))
        )
        rows.append(
            f'<tr><td class="text"><p>{stem}</p></td><td class="control"><label class="accesshide" '
            f'for="menu{name}">Answer {i + 1}</label><select id="menu{name}" name="{name}">{opts}</select></td></tr>'
        )
    return f'<div class="ablock"><table class="answer"><tbody>{"".join(rows)}</tbody></table></div>'


CORRECT: dict[int, dict[str, str]] = {
    1: {"answer": "1"},
    2: {"choice0": "1", "choice2": "1"},
    3: {"answer": "0"},
    4: {"answer": "12"},
    5: {"sub0": "2", "sub1": "1"},
}


class FakeMoodle:
    """`with FakeMoodle() as site:` — `site.url` manzilida ishlaydi."""

    def __init__(self, *, timed: bool = False, pages: tuple[tuple[int, ...], ...] = ((1, 2), (3, 4, 5))) -> None:
        self.timed, self.pages = timed, pages
        self.sessions: dict[str, dict[str, str]] = {}
        self.saved: dict[str, str] = {}
        self.started = self.finished = False
        self.rejected: list[str] = []
        self.logins = 0
        self.closes = ""
        """Test sahifasida ko'rinadigan muddat, masalan «Sunday, 27 December 2026, 11:59 PM»."""
        site = self

        class Handler(_Handler):
            moodle = site

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://localhost:{self.server.server_port}"

    def __enter__(self) -> FakeMoodle:
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        return self

    def __exit__(self, *_: object) -> None:
        self.server.shutdown()
        self.server.server_close()

    def is_right(self, slot: int) -> bool:
        prefix = f"q{ATTEMPT}:{slot}_"
        given = {
            k.removeprefix(prefix): v
            for k, v in self.saved.items()
            if k.startswith(prefix) and not k.startswith(prefix + ":") and v not in ("", "0" if slot in (2, 5) else "")
        }
        return given == CORRECT[slot]

    @property
    def slots(self) -> list[int]:
        return [s for page in self.pages for s in page]

    def question(self, slot: int) -> str:
        s = self.saved
        if slot == 1:
            return _que(1, "multichoice", "2 + 2 nechiga teng?", _choices(1, ["3", "4", "5"], s))
        if slot == 2:
            return _que(2, "multichoice", "Juft sonlarni tanlang", _choices(2, ["2", "3", "8"], s, multi=True))
        if slot == 3:
            img = f'Rasmdagi funksiya qaysi? <img src="{self.url}/pluginfile.php/9/question/grafik.png" alt="grafik" />'
            return _que(3, "multichoice", img, _choices(3, ["\\(x^2\\)", "\\(x^3\\)"], s))
        if slot == 4:
            return _que(4, "numerical", "3 · 4 = ?", _text_input(4, s))
        return _que(5, "match", "Moslang", _match(5, s))


class _Handler(BaseHTTPRequestHandler):
    moodle: FakeMoodle
    protocol_version = "HTTP/1.1"

    def log_message(self, *_: object) -> None:
        pass

    def _send(self, body: str | bytes, status: int = 200, ctype: str = "text/html; charset=utf-8", **head: str) -> None:
        raw = body.encode() if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        for key, value in head.items():
            self.send_header(key.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(raw)

    def _go(self, path: str, **head: str) -> None:
        self._send("", 303, Location=self.moodle.url + path, **head)

    def _session(self) -> dict[str, str] | None:
        cookie = SimpleCookie(self.headers.get("Cookie", "")).get("MoodleSession")
        return self.moodle.sessions.get(cookie.value) if cookie else None

    def do_GET(self) -> None:
        m, url = self.moodle, urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/login/index.php":
            self._send(
                f'<form action="{m.url}/login/index.php" method="post" id="login">'
                '<input type="hidden" name="logintoken" value="LT" /><input type="text" name="username" />'
                '<input type="password" name="password" /></form>'
            )
            return
        session = self._session()
        if session is None:
            self._go("/login/index.php")
            return
        key = f'<input type="hidden" name="sesskey" value="{session["sesskey"]}" />'
        if url.path in ("/my/", "/my/courses.php"):
            # Moodle 4: kurslar HTML da yo'q, brauzer ularni AJAX bilan oladi
            self._send(f'<script>M.cfg = {{"wwwroot":"{m.url}","sesskey":"{session["sesskey"]}","theme":"boost"}};</script>')
        elif url.path == "/user/profile.php":
            self._send(
                "<title>Ali Valiyev: Public profile | TDTU</title>"
                '<div class="page-header-headings"><h1 class="h2 mb-0">Ali Valiyev</h1></div>'
                '<li class="contentnode"><dl><dt>Email address</dt><dd><a href="mailto:x">&#97;li@example.uz</a></dd></dl></li>'
                '<li class="contentnode"><dl><dt>City/town</dt><dd>Toshkent</dd></dl></li>'
                f'<li class="contentnode"><dl><dt>Course profiles</dt><dd><ul><li><a href="{m.url}/user/view.php?id=9'
                f'&amp;course={COURSE}">Oliy matematika</a></li></ul></dd></dl></li>'
            )
        elif url.path == "/course/view.php":
            self._send(
                f'<ul><li class="activity quiz modtype_quiz" id="module-{QUIZ}"><a class="aalink" '
                f'href="{m.url}/mod/quiz/view.php?id={QUIZ}"><span class="instancename">1-oraliq test'
                '<span class="accesshide"> Quiz</span></span></a></li></ul>'
            )
        elif url.path == "/mod/quiz/view.php":
            good, total = sum(m.is_right(s) for s in m.slots), len(m.slots)
            attempts = (
                f'<table class="generaltable quizattemptsummary"><tr><td>Finished</td><td><a href="{m.url}/mod/quiz/'
                f'review.php?attempt={ATTEMPT}&amp;cmid={QUIZ}">Review</a></td></tr></table>'
                f'<div id="feedback" class="box"><h3>Your final grade for this quiz is {good}.00/{total}.00.</h3></div>'
            )
            closes = f"<div><strong>Closes:</strong> {m.closes}</div>" if m.closes else ""
            self._send(
                f'{closes}<p>Grade to pass: 3.00 out of 5.00</p>{attempts if m.finished else ""}<div class="quizinfo"><p>Time limit: 20 mins</p></div><form method="post" '
                f'action="{m.url}/mod/quiz/startattempt.php"><input type="hidden" name="cmid" value="{QUIZ}" />{key}'
                '<button type="submit">Attempt quiz</button></form>'
            )
        elif url.path == "/mod/quiz/attempt.php":
            page = int(query.get("page", "0"))
            slots = m.pages[page]
            last = page + 1 == len(m.pages)
            nav = "".join(
                f'<a href="{m.url}/mod/quiz/attempt.php?attempt={ATTEMPT}&amp;cmid={QUIZ}&amp;page={i}">{i + 1}</a>'
                for i in range(len(m.pages))
            )
            timer = '<div id="quiz-timer">Time left <span id="quiz-time-left"></span></div>' if m.timed else ""
            self._send(
                f'{timer}<form action="{m.url}/mod/quiz/processattempt.php?cmid={QUIZ}" method="post" id="responseform">'
                f'{"".join(m.question(s) for s in slots)}'
                f'<input type="submit" name="next" value="{"Finish attempt ..." if last else "Next page"}" />'
                f'<input type="hidden" name="attempt" value="{ATTEMPT}" /><input type="hidden" name="thispage" '
                f'value="{page}" /><input type="hidden" name="nextpage" value="{-1 if last else page + 1}" />'
                f'<input type="hidden" name="timeup" value="0" />{key}<input type="hidden" name="slots" '
                f'value="{",".join(map(str, slots))}" /></form>{nav}'
            )
        elif url.path == "/mod/quiz/summary.php":
            self._send(
                f'<table class="quizsummaryofattempt"><tr><td>1</td></tr></table><form method="get" '
                f'action="{m.url}/mod/quiz/attempt.php"><input type="hidden" name="attempt" value="{ATTEMPT}" /></form>'
                f'<form method="post" action="{m.url}/mod/quiz/processattempt.php"><input type="hidden" name="attempt" '
                f'value="{ATTEMPT}" /><input type="hidden" name="finishattempt" value="1" /><input type="hidden" '
                f'name="timeup" value="0" /><input type="hidden" name="slots" value="" /><input type="hidden" '
                f'name="cmid" value="{QUIZ}" />{key}<button type="submit">Submit all and finish</button></form>'
            )
        elif url.path == "/mod/quiz/review.php":
            good = sum(m.is_right(s) for s in m.slots)
            self._send(
                '<table class="quizreviewsummary"><tr><th class="cell">State</th><td class="cell">Finished</td></tr>'
                f'<tr><th class="cell">Grade</th><td class="cell"><b>{good}.00</b> out of {len(m.slots)}.00</td></tr></table>'
            )
        elif url.path.startswith("/pluginfile.php/"):
            self._send(PNG, ctype="image/png")
        else:
            self._send("yo'q", 404)

    def do_POST(self) -> None:
        m, path = self.moodle, urlparse(self.path).path
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode()
        form = dict(parse_qsl(raw, keep_blank_values=True))  # PHP kabi: takror nomda oxirgisi qoladi
        if path == "/login/index.php":
            m.logins += 1
            if (form.get("username"), form.get("password")) != (USER, PASSWORD):
                self._send('<div id="loginerrormessage">Invalid login</div>')
                return
            sid = secrets.token_hex(8)
            m.sessions[sid] = {"sesskey": secrets.token_hex(5)}
            self._go("/my/", Set_Cookie=f"MoodleSession={sid}; Path=/; HttpOnly")
            return
        session = self._session()
        if session is None:
            self._go("/login/index.php")
            return
        if path == "/lib/ajax/service.php":
            ok = parse_qs(urlparse(self.path).query).get("sesskey") == [session["sesskey"]]
            courses = [{"id": COURSE, "fullname": "Oliy matematika"}]
            reply = {"error": False, "data": {"courses": courses, "nextoffset": 1}} if ok else {"error": True}
            self._send(json.dumps([reply]), ctype="application/json")
            return
        if form.get("sesskey") != session["sesskey"]:
            m.rejected.append(path)
            self._send(
                '<div class="box errorbox" data-rel="fatalerror"><p class="errormessage">Your session has most '
                "likely timed out. Please log in again.</p></div>",
                404,
            )
            return
        if path == "/mod/quiz/startattempt.php":
            if m.timed and not m.started and "_qf__mod_quiz_form_preflight_check_form" not in form:
                self._send(
                    f'<form action="{m.url}/mod/quiz/startattempt.php" method="post" id="mod_quiz_preflight_form" '
                    f'class="mform"><input name="cmid" type="hidden" value="{QUIZ}" /><input name="sesskey" '
                    f'type="hidden" value="{session["sesskey"]}" /><input '
                    'name="_qf__mod_quiz_form_preflight_check_form" type="hidden" value="1" /><p>Your attempt will '
                    'have a time limit of 20 mins.</p><input type="submit" name="submitbutton" value="Start attempt" />'
                    '<input type="submit" name="cancel" value="Cancel" /></form>'
                )
                return
            m.started = True
            self._go(f"/mod/quiz/attempt.php?attempt={ATTEMPT}&cmid={QUIZ}")
        elif path == "/mod/quiz/processattempt.php":
            if form.get("finishattempt") == "1":
                m.finished = True
                self._go(f"/mod/quiz/review.php?attempt={ATTEMPT}&cmid={QUIZ}")
                return
            m.saved.update({k: v for k, v in form.items() if k.startswith(f"q{ATTEMPT}:")})
            nxt = int(form.get("nextpage", "-1"))
            tail = f"attempt={ATTEMPT}&cmid={QUIZ}"
            self._go(f"/mod/quiz/summary.php?{tail}" if nxt < 0 else f"/mod/quiz/attempt.php?{tail}&page={nxt}")
