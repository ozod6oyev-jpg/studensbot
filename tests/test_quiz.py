"""Moodle quiz parser va Telegram inline tugmalar oqimi testlari."""

from __future__ import annotations

from pathlib import Path

from aiogram.methods import EditMessageText

from daftar.bot.quiz import _SESSIONS as QUIZ_SESSIONS
from daftar.bot.quiz import (
    ActiveQuizSession,
    QuizCb,
    clear_session,
    format_question,
    get_session,
    question_keyboard,
)
from daftar.moodle.quiz import (
    parse_quiz_attempt_page,
    parse_quiz_review_summary,
    parse_quiz_start_info,
)
from tests.test_bot import OWNER, Harness, sent


def test_parse_quiz_start_info_resume_and_password():
    resume_html = '<a href="/mod/quiz/attempt.php?attempt=77&amp;cmid=50">Continue your attempt</a>'
    info = parse_quiz_start_info(resume_html, "https://masofaviy.tstu.uz/mod/quiz/view.php?id=50")
    assert info.cmid == "50"
    assert info.attempt_url == "https://masofaviy.tstu.uz/mod/quiz/attempt.php?attempt=77&cmid=50"
    assert info.requires_password is False

    pw_html = '<input type="password" name="quizpassword" />'
    pw_info = parse_quiz_start_info(pw_html, "https://masofaviy.tstu.uz/mod/quiz/view.php?id=50")
    assert pw_info.requires_password is True


def test_parse_quiz_attempt_page_radio_and_checkbox():
    html = """
    <form action="https://masofaviy.tstu.uz/mod/quiz/processattempt.php" method="post" id="responseform">
      <input type="hidden" name="attempt" value="77" />
      <input type="hidden" name="thispage" value="0" />
      <input type="hidden" name="nextpage" value="1" />
      <input type="hidden" name="sesskey" value="SKEY1" />
      <input type="hidden" name="cmid" value="50" />

      <div id="question-77-1" class="que multichoice deferredfeedback">
        <span class="qno">1</span>
        <div class="qtext"><p>2 + 2 = ?</p></div>
        <div class="ablock">
          <input type="hidden" name="q77:1_:sequencecheck" value="1" />
          <input type="radio" name="q77:1_answer" value="0" id="q77_1_0" />
          <label for="q77_1_0">3</label>
          <input type="radio" name="q77:1_answer" value="1" id="q77_1_1" checked />
          <label for="q77_1_1">4</label>
          <input type="radio" name="q77:1_answer" value="-1" id="q77_1_c" />
        </div>
      </div>

      <div id="question-77-2" class="que multichoice deferredfeedback">
        <span class="qno">2</span>
        <div class="qtext"><p>Juft sonlarni tanlang:</p></div>
        <div class="ablock">
          <input type="hidden" name="q77:2_:sequencecheck" value="1" />
          <input type="checkbox" name="q77:2_choice0" value="1" id="q77_2_0" />
          <label for="q77_2_0">2</label>
          <input type="checkbox" name="q77:2_choice1" value="1" id="q77_2_1" />
          <label for="q77_2_1">3</label>
        </div>
      </div>

      <input type="submit" name="next" value="Next page" />
    </form>
    <a href="/mod/quiz/attempt.php?attempt=77&amp;cmid=50&amp;page=0">1</a>
    <a href="/mod/quiz/attempt.php?attempt=77&amp;cmid=50&amp;page=1">2</a>
    """
    page = parse_quiz_attempt_page(
        html, "https://masofaviy.tstu.uz/mod/quiz/attempt.php?attempt=77&cmid=50&page=0"
    )
    assert page.attempt_id == "77"
    assert page.cmid == "50"
    assert page.sesskey == "SKEY1"
    assert page.has_next is True
    assert len(page.page_urls) == 2
    assert len(page.questions) == 2

    q1, q2 = page.questions
    assert q1.is_multi is False
    assert q1.text == "2 + 2 = ?"
    assert [o.label for o in q1.options] == ["3", "4"]
    assert q1.options[1].checked is True

    assert q2.is_multi is True
    assert [o.label for o in q2.options] == ["2", "3"]
    assert "bir nechta" in format_question(q2)


def test_parse_summary_and_review_grade():
    summary_html = '<table class="quizsummaryofattempt"><tr><td>1</td></tr></table>'
    page = parse_quiz_attempt_page(
        summary_html, "https://masofaviy.tstu.uz/mod/quiz/summary.php?attempt=77&cmid=50"
    )
    assert page.is_summary is True

    review_html = """
    <table>
      <tr><th>State</th><td>Finished</td></tr>
      <tr><th>Grade</th><td>8.00 out of 10.00 (80%)</td></tr>
    </table>
    """
    result = parse_quiz_review_summary(review_html)
    assert "Finished" in result
    assert "80%" in result


def test_inline_pick_radio_and_checkbox(tmp_path: Path):
    html = """
    <form action="/mod/quiz/processattempt.php" method="post">
      <div id="question-1-1" class="que">
        <span class="qno">1</span>
        <div class="qtext">Savol 1</div>
        <div class="ablock">
          <input type="radio" name="q1:1_answer" value="0" id="a0" /><label for="a0">Bir</label>
          <input type="radio" name="q1:1_answer" value="1" id="a1" /><label for="a1">Ikki</label>
        </div>
      </div>
      <div id="question-1-2" class="que">
        <span class="qno">2</span>
        <div class="qtext">Savol 2</div>
        <div class="ablock">
          <input type="checkbox" name="q1:2_c0" value="1" id="b0" /><label for="b0">X</label>
          <input type="checkbox" name="q1:2_c1" value="1" id="b1" /><label for="b1">Y</label>
        </div>
      </div>
    </form>
    """
    h = Harness(tmp_path)
    page = parse_quiz_attempt_page(html, "https://masofaviy.tstu.uz/mod/quiz/attempt.php?attempt=1&cmid=10")
    session = ActiveQuizSession(chat_id=OWNER, item_id=10, title="Test 1", quiz_url="", page=page)
    QUIZ_SESSIONS[OWNER] = session

    try:
        # Radio: B ni tanlaymiz
        h.press(QuizCb(action="pick", item_id=10, slot="1", idx=1).pack())
        assert session.answers["1"] == ["1"]
        kb = question_keyboard(session, page.questions[0])
        labels = [btn.text for row in kb.inline_keyboard for btn in row]
        assert labels == ["A", "✅ B"]

        # Checkbox: A ni tanlaymiz, keyin B ni ham qo'shamiz, keyin A ni olib tashlaymiz
        h.press(QuizCb(action="pick", item_id=10, slot="2", idx=0).pack())
        h.press(QuizCb(action="pick", item_id=10, slot="2", idx=1).pack())
        assert len(session.answers["2"]) == 2
        h.press(QuizCb(action="pick", item_id=10, slot="2", idx=0).pack())
        assert session.answers["2"] == ["q1:2_c1:1"]

        # Bekor qilish
        calls = h.press(QuizCb(action="cancel", item_id=10).pack())
        assert get_session(OWNER) is None
        assert sent(calls, EditMessageText)
    finally:
        clear_session(OWNER)
