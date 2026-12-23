"""Jarvis helps the owner learn (`bau learn`, the owner's ask 2026-12-23)."""

import datetime as dt

import pytest

from bau import learn as L
from bau.models.providers import ScriptedProvider


def test_every_topic_teaches_from_real_bau_code(tmp_path):
    ts = L.topics(tmp_path)
    assert len(ts) >= 10 and len({t["id"] for t in ts}) == len(ts)
    for t in ts:
        assert t["goal"] and t["practice"]
        for f in t["files"]:
            ex = L.excerpt(f)
            assert f["look"] in ex.splitlines()[1], (t["id"], f)


def test_an_excerpt_never_reads_outside_bau(tmp_path):
    assert L.excerpt({"path": "../../../etc/passwd"}) == ""


def test_goals_sort_by_days_left_and_bad_input_is_refused(tmp_path):
    L.add_goal(tmp_path, "Later", by="2027-03-01")
    L.add_goal(tmp_path, "Soon", by="2027-01-03", link="https://example.com/job")
    L.add_goal(tmp_path, "Someday")
    st = L.status(tmp_path, today=dt.date(2026, 12, 23))
    assert [g["title"] for g in st["goals"]] == ["Soon", "Later", "Someday"]
    assert st["goals"][0]["days_left"] == 11
    assert "11 days left" in L.show(st)
    for bad in ({"by": "Jan 3"}, {"link": "http://x"}):
        with pytest.raises(L.LearnError):
            L.add_goal(tmp_path, "x", **bad)


def test_done_moves_to_the_next_topic(tmp_path):
    first, second = (t["id"] for t in L.topics(tmp_path)[:2])
    assert L.next_topic(tmp_path)["id"] == first
    L.mark_done(tmp_path, first)
    assert L.next_topic(tmp_path)["id"] == second
    assert L.status(tmp_path)["topics_done"] == 1
    with pytest.raises(L.LearnError):
        L.mark_done(tmp_path, "no-such-topic")


def test_a_lesson_is_taught_from_the_code_and_saved(tmp_path):
    p = ScriptedProvider(["A fallback chain tries the next model when one fails."])
    out = L.lesson(tmp_path, "errors-fallbacks", p)
    sent = p.calls[0]["messages"][0]["content"]
    assert "class FallbackProvider" in sent and "src/bau/models/providers.py" in sent
    assert "plain words" in p.calls[0]["system"] and "do not answer it" in sent
    assert (tmp_path / "learning" / "lessons").is_dir()
    assert out["text"].startswith("A fallback") and L.progress(tmp_path)[-1]["kind"] == "lesson"


def test_quiz_questions_from_json_or_a_numbered_list(tmp_path):
    p = ScriptedProvider(['Here: ["What is a 429?", "Why fall back?"]',
                          "1. What does try do?\n2) What is except for?\nThanks"])
    assert L.questions(tmp_path, "http-apis", p) == ["What is a 429?", "Why fall back?"]
    assert L.questions(tmp_path, "http-apis", p) == ["What does try do?",
                                                     "What is except for?"]


def test_grading_scores_and_records_and_a_blank_answer_costs_nothing(tmp_path):
    p = ScriptedProvider(["SCORE: 1\nRight idea; 429 means too many requests, not an error."])
    r = L.grade(tmp_path, "http-apis", "What is a 429?", "it broke", p)
    assert r["score"] == 1 and r["feedback"].startswith("Right idea")
    assert L.grade(tmp_path, "http-apis", "Q?", "   ", p)["score"] == 0
    assert len(p.calls) == 1                        # the blank answer never reached the model
    assert L.status(tmp_path)["quiz_average"] == 0.5


def test_jarvis_chat_has_the_study_tool(tmp_path):
    from bau.assistant import Assistant
    a = Assistant(tmp_path)
    out = a.tools["study"].fn()
    assert out["topic"] == L.topics(tmp_path)[0]["id"] and out["code"]
    a.tools["study"].fn(topic=out["topic"], record="done")
    assert out["topic"] in L.done_ids(tmp_path)
    assert "error" in a.tools["study"].fn(topic="nope")
    assert "topics done" in a._plain_say("study", a.tools["study"].fn())


def test_an_opportunity_is_not_active_until_its_page_was_read(tmp_path):
    L.set_opportunity(tmp_path, "acme-job", org="Acme", title="Engineer", category="job")
    with pytest.raises(L.LearnError):
        L.set_opportunity(tmp_path, "acme-job", status="READY TO APPLY")
    L.set_opportunity(tmp_path, "acme-job", status="PREPARING", verified="2026-12-23",
                      deadline="2027-01-03", link="https://example.com/j")
    for bad in ({"category": "gig"}, {"status": "HOT"}, {"salary": "1M"},
                {"deadline": "soon"}, {"link": "http://x"}):
        with pytest.raises(L.LearnError):
            L.set_opportunity(tmp_path, "acme-job", **bad)


def test_the_board_puts_the_nearest_deadline_first_and_hides_closed(tmp_path):
    L.set_opportunity(tmp_path, "later", title="B", deadline="2027-04-01")
    L.set_opportunity(tmp_path, "soon", title="A", deadline="2027-01-03")
    L.set_opportunity(tmp_path, "gone", title="C", status="CLOSED")
    rows = L.board(tmp_path, today=dt.date(2026, 12, 23))
    assert [r["id"] for r in rows] == ["soon", "later"] and rows[0]["days_left"] == 11
    assert "soon" in L.show(L.status(tmp_path, today=dt.date(2026, 12, 23)))
