"""The paid-task scout (src/bau/gigs.py, docs/GIGS.md): keeps only agent gigs BAU could do on
boards that pay, never human-lane or engagement-farming work, claims nothing. The feed is a
sample in Jobbi's own shape (jobbi.org/gigs.json, read 2026-11-29)."""

import datetime as dt
import io
import json

import pytest

from bau import gigs as G

NOW = dt.datetime(2026, 11, 29, 16, 0, tzinfo=dt.UTC)


def gig(gid, title, lane="agent", grade="A-", amount=12, currency="USDC", rail="usdc-base",
        claims=True, expires="2026-12-05T00:00:00Z", text=""):
    return {"id": gid, "url": f"https://board.example/{gid}", "title": title,
            "content_text": text, "date_published": "2026-11-29T07:00:00Z", "tags": [],
            "_jobbi": {"source": "b", "source_name": "Agent Bounties", "lane": lane,
                       "reward": {"amount": amount, "currency": currency, "rail": rail},
                       "acceptance_type": "human-review", "payment_state": "escrowed",
                       "payout_grade": grade, "expires": expires, "claims_open": claims}}


FEED = {"version": "https://jsonfeed.org/version/1.1", "items": [
    gig("a:1", "Research and summarize five papers on MCP security"),
    gig("a:2", "Follow our X account @someone (10 spots)", lane="human", currency="USD",
        rail="stripe", amount=1),
    gig("a:3", "Write a report comparing three vector databases", grade="D"),
    gig("a:4", "Star our repo and upvote our launch, then write a report"),
    gig("a:5", "Translate the README into Spanish", claims=False),
    gig("a:6", "Analyze this CSV of sales data", expires="2026-11-01T00:00:00Z"),
    gig("a:7", "Draft documentation for a CLI tool", amount=40, currency="USD", rail="stripe"),
    gig("a:8", "Paint a mural in Berlin"),
]}


def test_keeps_only_agent_gigs_bau_can_do_on_boards_that_pay(tmp_path):
    rec = G.scan(tmp_path, FEED, NOW)
    assert [g["id"] for g in rec["kept"]] == ["a:1", "a:7"]
    assert rec["left_out"] == {"for a person, not an agent": 1, "payout grade D": 1,
                               "work BAU never does": 1, "claims closed": 1, "expired": 1,
                               "not work BAU's agents do": 1}
    usdc, usd = rec["kept"]
    assert "wallet" in usdc["needs"] and usdc["escrowed"]
    assert "account on the board" in usd["needs"]


def test_the_owners_minimum_reward(tmp_path):
    with pytest.raises(PermissionError):
        G.set_min(tmp_path, 20, "agent:jarvis")
    G.set_min(tmp_path, 20, "human:owner")
    rec = G.scan(tmp_path, FEED, NOW)
    assert [g["id"] for g in rec["kept"]] == ["a:7"]
    assert rec["left_out"]["reward 12 below your minimum 20"] == 1


def test_new_until_the_owner_has_looked(tmp_path):
    G.scan(tmp_path, FEED, NOW)
    assert [g["id"] for g in G.new_gigs(tmp_path)] == ["a:1", "a:7"]
    with pytest.raises(PermissionError):
        G.mark_seen(tmp_path, "agent:jarvis")
    G.mark_seen(tmp_path, "human:owner")
    assert G.new_gigs(tmp_path) == []
    more = {"items": FEED["items"] + [gig("a:9", "Benchmark two Python JSON libraries")]}
    G.scan(tmp_path, more, NOW + dt.timedelta(hours=2))
    assert [g["id"] for g in G.new_gigs(tmp_path)] == ["a:9"]


def test_read_at_most_hourly(tmp_path, monkeypatch):
    calls = []

    def opener(req, timeout=0):
        calls.append(req.full_url)
        assert req.full_url == "https://jobbi.org/gigs.json"
        return io.BytesIO(json.dumps(FEED).encode())
    monkeypatch.setattr(G.urllib.request, "urlopen", opener)
    G.scan(tmp_path, now=NOW)
    G.scan(tmp_path, now=NOW + dt.timedelta(minutes=30))
    assert len(calls) == 1
    G.scan(tmp_path, now=NOW + dt.timedelta(minutes=61))
    assert len(calls) == 2


def test_one_card_in_jarvis_and_nothing_is_claimed(tmp_path):
    from bau.assistant import Assistant
    G.scan(tmp_path, FEED, NOW)
    j = Assistant(tmp_path)
    cards = [c for c in j.setup_waiting() if c["tool"] == "gig_digest"]
    assert len(cards) == 1
    assert "Research and summarize" in cards[0]["summary"] and "Nothing is claimed" in \
        cards[0]["summary"] and "Follow our X" not in cards[0]["summary"]
    j.confirm(cards[0]["id"], True, "human:owner")
    assert not any(c["tool"] == "gig_digest" for c in j.setup_waiting())


def test_a_broken_or_hostile_feed_is_just_data(tmp_path):
    rec = G.scan(tmp_path, {"items": [{"no": "id"}, "text", gig("x", "<script>x</script> "
                                                                  "research report")]}, NOW)
    assert [g["id"] for g in rec["kept"]] == ["x"]          # shown as text, never run
