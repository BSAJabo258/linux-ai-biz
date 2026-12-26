"""Jarvis's inner loop (the owner's ask, 2026-12-14: run more like a mind of his own): each
tick he observes the autopilot, the floor, the governor and the missions, notices what
matters, acts only in the GO lane (research) when nothing waits anywhere, and writes a
journal. He never repeats a thought inside SAY_AGAIN_H, never acts past MAX_ACTS_PER_DAY,
and only the owner switches him off. Fakes only: a temporary BAU home."""

import datetime as dt
import json

import pytest

from bau import autopilot as A
from bau import inner as I
from bau import workstation as W

NOW = dt.datetime(2026, 12, 14, 12, 0, tzinfo=dt.UTC)


@pytest.fixture
def home(tmp_path):
    return tmp_path


def events(home):
    return [json.loads(x)["event"] for x in
            (home / "audit" / "chain.jsonl").read_text().splitlines()]


def floor(home, workers=(), tasks=()):
    st = W._default()
    st["workers"], st["tasks"] = list(workers), list(tasks)
    W._save(home, st)


def test_when_nothing_waits_he_queues_one_research_job_toward_the_compass(home):
    floor(home)
    e = I.tick(home, now=NOW)
    assert e["did"]["kind"] == "research" and e["say"].startswith("Nothing was waiting")
    t = [t for t in A._load(home)["tasks"] if t["source"] == "jarvis (inner loop)"]
    assert len(t) == 1 and t[0]["lane"] == "GO" and t[0]["detail"]["query"]
    assert "inner.acted" in events(home)


def test_the_owners_focus_comes_before_the_compass(home):
    floor(home)
    A.focus(home, "local voice cloning", "human:owner")
    e = I.tick(home, now=NOW)
    assert e["did"]["query"] == "local voice cloning"


def test_he_does_not_act_while_work_is_queued_paused_or_on_hold(home):
    floor(home)
    A.add(home, "scan", "scan agents", {"category": "agents"})
    assert I.tick(home, now=NOW)["did"] is None
    A._save(home, {**A._load(home), "tasks": [], "paused": True})
    e = I.tick(home, now=NOW + dt.timedelta(hours=1))
    assert e["did"] is None and "paused" in e["say"]
    A._save(home, {**A._load(home), "paused": False})
    (home / "governor").mkdir()
    (home / "governor" / "hold.json").write_text(json.dumps({"reason": "spend spike"}))
    e = I.tick(home, now=NOW + dt.timedelta(hours=2))
    assert e["did"] is None and e["say"].startswith("BAU is on HOLD (spend spike)")


def test_he_acts_at_most_max_acts_per_day(home):
    floor(home)
    acted = 0
    for h in range(I.MAX_ACTS_PER_DAY + 3):
        A._save(home, {**A._load(home), "tasks": []})     # the queue is worked off
        e = I.tick(home, now=NOW.replace(hour=0) + dt.timedelta(hours=h))
        acted += e["did"] is not None
    assert acted == I.MAX_ACTS_PER_DAY


def test_owners_turn_waiting_over_a_day_is_said_once_then_not_repeated(home):
    old = (NOW - dt.timedelta(hours=30)).isoformat()
    floor(home, tasks=[{"id": "t1", "role": "finance", "objective": "daily earnings report",
                        "status": "waiting_owner", "created": old}])
    e = I.tick(home, now=NOW)
    assert e["did"] is None and "wait on your yes" in e["say"] and "30 hours" in e["say"]
    again = I.tick(home, now=NOW + dt.timedelta(hours=1))
    assert "wait on your yes" not in again["say"]
    later = I.tick(home, now=NOW + dt.timedelta(hours=I.SAY_AGAIN_H + 1))
    assert "wait on your yes" in later["say"]


def test_a_worker_on_probation_is_noticed(home):
    strikes = [{"at": (NOW - dt.timedelta(days=1)).isoformat(), "why": "x"}] * 2
    w = {**W._new_worker("marketer", 1, NOW.isoformat()), "strikes": strikes}
    floor(home, workers=[w])
    snap = I.observe(home, NOW)
    assert snap["floor"]["probation"] == [w["name"]]
    assert any(n["key"] == f"probation:{w['name']}" for n in I.notice(snap))


def test_a_tick_too_soon_does_nothing_unless_forced(home):
    floor(home)
    assert I.tick(home, now=NOW)
    assert I.tick(home, now=NOW + dt.timedelta(minutes=2)) is None
    assert I.tick(home, now=NOW + dt.timedelta(minutes=2), force=True)


def test_only_the_owner_switches_it_off_and_off_means_no_tick(home):
    with pytest.raises(PermissionError):
        I.set_on(home, False, "jarvis")
    I.set_on(home, False, "human:owner")
    assert I.tick(home, now=NOW, force=True) is None
    assert "inner.switched" in events(home)


def test_the_journal_and_the_latest_thought_for_the_screen(home):
    floor(home)
    e = I.tick(home, now=NOW)
    assert I.journal(home)[-1]["id"] == e["id"]
    t = I.latest_thought(home, now=NOW + dt.timedelta(hours=1))
    assert t == {"id": e["id"], "at": e["at"], "say": e["say"]}
    assert I.latest_thought(home, now=NOW + dt.timedelta(hours=13)) is None


def test_an_unreadable_store_is_said_and_stops_acting(home):
    (home / "workstation").mkdir()
    (home / "workstation" / "state.json").write_text(json.dumps({"tasks": [{"x": 1}]}))
    snap = I.observe(home, NOW)
    assert snap["unreadable"] == ["floor"] and not I.idle(snap)
    e = I.tick(home, now=NOW)
    assert e["did"] is None and e["say"] == "I couldn't read: floor."


def test_the_autopilot_run_ticks_it_and_jarvis_shows_the_thought():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "src" / "bau"
    cli = (root / "cli_ext.py").read_text()
    run = cli.split("def cmd_autopilot(a):", 1)[1].split("\ndef ", 1)[0]
    assert "thought = inner.tick(home)" in run
    assert '"thought": _thought()' in (root / "ui" / "jarvis_server.py").read_text()
    page = (root / "ui" / "jarvis.html").read_text()
    assert "if (s.thought) showThought(s.thought);" in page
