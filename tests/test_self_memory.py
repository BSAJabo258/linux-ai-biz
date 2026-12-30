"""Jarvis remembers by himself (the owner's ask, 2026-12-14): every card the owner answers
goes in Memory Lane (fan and customer cards keep only their kind), the inner loop's day
becomes one journal record, he does not bring back research the owner turned down, and
recall also asks the laptop's Ultron, read only, never with a private query. Fakes only."""

import datetime as dt
import io
import json
from pathlib import Path

from test_assistant import make

from bau import autopilot as A
from bau import inner as I
from bau import self_memory as S
from bau import workstation as W
from bau.assistant import Pending
from bau.memory import MemoryLane

NOW = dt.datetime(2026, 12, 14, 12, 0, tzinfo=dt.UTC)


def card(a, tool, summary, args=None):
    a.pending["c1"] = Pending("c1", tool, args or {}, summary, "2026-12-14T12:00:00+00:00")
    return "c1"


def test_a_card_the_owner_declines_is_remembered(tmp_path):
    a = make(tmp_path)
    a.confirm(card(a, "upgrade_decide", "Adopt local voice cloning\nwhy: ...",
                   {"proposal": "p1"}), False, "human:owner")
    r = MemoryLane(tmp_path).recent(1)[0]
    assert r.kind == "decision" and "declined" in r.tags and "upgrade_decide" in r.tags
    assert "Adopt local voice cloning" in r.body
    assert S.declined_before(tmp_path, "local voice cloning")
    assert not S.declined_before(tmp_path, "video upscaling")


def test_a_fan_card_keeps_only_its_kind_never_the_fans_words(tmp_path):
    S.record_decision(tmp_path, "fan_reply", "Reply to fan jess_92: miss you babe", True, True)
    r = MemoryLane(tmp_path).recent(1)[0]
    assert "jess_92" not in r.title + r.body and "miss you" not in r.body
    assert r.title == "You accepted: fan_reply" and "It went through." in r.body


def test_the_inner_loop_does_not_bring_back_what_the_owner_turned_down(tmp_path):
    W._save(tmp_path, W._default())
    goals = [g for g in A.compass(tmp_path)["goals"] if g.get("words")]
    for g in goals[:-1]:                                  # every goal but one, declined
        S.record_decision(tmp_path, "autopilot_answer", f"look into {I._query(g)}", False)
    e = I.tick(tmp_path, now=NOW)
    assert e["did"]["query"] == I._query(goals[-1])
    S.record_decision(tmp_path, "autopilot_answer", f"look into {I._query(goals[-1])}", False)
    A._save(tmp_path, {**A._load(tmp_path), "tasks": []})
    assert I.tick(tmp_path, now=NOW + dt.timedelta(hours=1))["did"] is None


def test_his_day_goes_in_memory_once_on_the_next_days_first_look(tmp_path):
    W._save(tmp_path, W._default())
    I.tick(tmp_path, now=NOW)
    I.tick(tmp_path, now=NOW + dt.timedelta(hours=1))
    assert not [r for r in MemoryLane(tmp_path).recent(50) if r.kind == "journal"]
    I.tick(tmp_path, now=NOW + dt.timedelta(days=1))
    I.tick(tmp_path, now=NOW + dt.timedelta(days=1, hours=1))
    days = [r for r in MemoryLane(tmp_path).recent(50) if r.kind == "journal"]
    assert len(days) == 1 and days[0].title == "My day, 2026-12-14"
    assert "I looked around 2 times on 2026-12-14." in days[0].body
    assert "I queued research:" in days[0].body


class FakeUltron:
    def __init__(self, data=None, fail=False):
        self.asked, self.data, self.fail = [], data or [], fail

    def __call__(self, req, timeout):
        self.asked.append((req.full_url, json.loads(req.data), timeout))
        if self.fail:
            raise OSError("connection refused")
        return io.BytesIO(json.dumps({"success": True, "data": self.data}).encode())


def test_ultron_is_asked_read_only_on_this_computer_only(tmp_path):
    src = (Path(S.__file__)).read_text()
    assert 'ULTRON_URL = "http://127.0.0.1:9999/memory/search"' in src   # this computer only
    u = FakeUltron([{"summary_l0": "Use DNS over HTTPS for fresh tunnel names.",
                     "created_at": "2026-12-09T21:49:20"}])
    out = S.ultron_search("kaggle tunnel dns fails", opener=u)
    url, body, timeout = u.asked[0]
    assert url.startswith("http://127.0.0.1:") and url.endswith("/memory/search")
    assert S.ULTRON_URL == url
    assert body["query"] == "kaggle tunnel dns fails" and timeout == S.ULTRON_TIMEOUT_S
    assert out[0]["source"] == "ultron" and out[0]["note"].startswith("Use DNS")


def test_a_private_query_never_reaches_ultron_and_a_dead_ultron_is_quiet():
    u = FakeUltron()
    for q in ("what did the fan say", "customer invoice", "email for aria@x.com",
              "paypal payments", "call 5551234567"):
        assert S.ultron_search(q, opener=u) == []
    assert u.asked == []
    assert S.ultron_search("tunnel dns", opener=FakeUltron(fail=True)) == []


def test_recall_answers_from_his_own_memory_first(tmp_path, monkeypatch):
    MemoryLane(tmp_path).add("decision", "Prices", "subscription $9.99", tags=["jarvis"])
    monkeypatch.setattr(S, "ultron_search", lambda q: [{"source": "ultron", "note": "x"}])
    out = make(tmp_path).t_recall("prices subscription")
    assert out[0]["title"] == "Prices" and out[-1]["source"] == "ultron"
