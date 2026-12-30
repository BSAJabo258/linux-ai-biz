"""The offer list and the trend hunter: owner-only, capped spending, honest ranking."""

from __future__ import annotations

import datetime as dt
import io
import json
import urllib.error

import pytest

from bau import offers as OF
from bau import trends as TR

NOW = dt.datetime(2026, 12, 21, 12, tzinfo=dt.UTC)
OWNER = "human:owner"


def _offer(home, **kw):
    args = dict(network="Impact", merchant="Acme Audio", product="USB microphone",
                commission="8%", link="https://acme.example/aff?id=1",
                disclosure="#ad - I earn a commission if you buy through my link",
                channels=["tiktok"], keywords=["usb microphone", "podcast mic"], by=OWNER)
    args.update(kw)
    return OF.add(home, "acme-mic", **args)


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Opener:
    def __init__(self, body):
        self.body, self.sent = body, []

    def __call__(self, req, timeout=None):
        self.sent.append(req)
        if isinstance(self.body, Exception):
            raise self.body
        return FakeResp(json.dumps(self.body).encode())


def _answer(*urls, credits=2):
    return {"success": True, "creditsUsed": credits, "data": {"web": [
        {"title": f"Best usb microphone {i}", "description": "podcast mic review", "url": u}
        for i, u in enumerate(urls)]}}


# ------------------------------------------------------------------ offers


def test_owner_only(tmp_path):
    with pytest.raises(PermissionError):
        _offer(tmp_path, by="process:bau")
    with pytest.raises(PermissionError):
        OF.remove(tmp_path, "acme-mic", "agent:jarvis")
    assert OF.load(tmp_path) == {}


def test_disclosure_must_say_ad(tmp_path):
    with pytest.raises(OF.OfferError, match="ftc"):
        _offer(tmp_path, disclosure="link in bio")
    rec = _offer(tmp_path)
    assert rec["channels"] == ["tiktok"] and not rec["legal_review_required"]


def test_bad_link_and_channel_refused(tmp_path):
    with pytest.raises(OF.OfferError):
        _offer(tmp_path, link="http://acme.example/aff")
    with pytest.raises(OF.OfferError):
        _offer(tmp_path, channels=["fanvue"])


def test_regulated_offer_marked(tmp_path):
    assert _offer(tmp_path, product="sleep supplement")["legal_review_required"]


# ------------------------------------------------------------------ trends


def test_nothing_sent_without_caps(tmp_path):
    op = Opener(_answer("https://a.example/1"))
    with pytest.raises(TR.TrendError, match="caps"):
        TR.find(tmp_path, "usb microphone", key="k", opener=op, now=NOW)
    assert op.sent == []


def test_caps_are_the_owners(tmp_path):
    with pytest.raises(PermissionError):
        TR.set_caps(tmp_path, 25, 1000, "agent:jarvis")
    with pytest.raises(TR.TrendError):
        TR.set_caps(tmp_path, 50, 10, OWNER)


def test_search_body_and_spend(tmp_path):
    TR.set_caps(tmp_path, 25, 1000, OWNER)
    op = Opener(_answer("https://a.example/1", "https://a.example/2", credits=2))
    r = TR.find(tmp_path, "  usb   microphone ", key="k", opener=op, now=NOW)
    req = op.sent[0]
    assert req.full_url == TR.API and req.get_header("Authorization") == "Bearer k"
    body = json.loads(req.data)
    assert body == {"query": "usb microphone", "limit": 10, "sources": [{"type": "web"}],
                    "lane": "instant"}
    assert r["new"] == 2 and TR.spent(tmp_path, NOW) == {"today": 2, "this_month": 2}
    # the same results again are not saved twice
    TR.find(tmp_path, "usb microphone", key="k", opener=op, now=NOW)
    assert len(TR.signals(tmp_path)) == 2


def test_daily_cap_stops_before_sending(tmp_path):
    TR.set_caps(tmp_path, 4, 1000, OWNER)
    op = Opener(_answer("https://a.example/1", credits=4))
    TR.find(tmp_path, "usb microphone", key="k", opener=op, now=NOW)
    with pytest.raises(TR.TrendError, match="not sent"):
        TR.find(tmp_path, "podcast mic", key="k", opener=op, now=NOW)
    assert len(op.sent) == 1
    # a new day has room again; the month keeps counting
    TR.find(tmp_path, "podcast mic", key="k", opener=op, now=NOW + dt.timedelta(days=1))
    assert TR.spent(tmp_path, NOW + dt.timedelta(days=1))["this_month"] == 8


def test_firecrawl_error_said_and_not_counted(tmp_path):
    TR.set_caps(tmp_path, 25, 1000, OWNER)
    err = urllib.error.HTTPError(TR.API, 402, "Payment Required", {},
                                 io.BytesIO(b'{"error": "Insufficient credits"}'))
    with pytest.raises(TR.TrendError, match="402.*Insufficient"):
        TR.find(tmp_path, "usb microphone", key="k", opener=Opener(err), now=NOW)
    assert TR.spent(tmp_path, NOW)["today"] == 0


def test_missing_key_says_fix(tmp_path, monkeypatch):
    monkeypatch.delenv(TR.KEY, raising=False)
    with pytest.raises(TR.TrendError, match="bau keys set FIRECRAWL_API_KEY"):
        TR.api_key(tmp_path / "none.env")


# ------------------------------------------------------------------ ranking


def test_rank_pauses_without_evidence_then_uses_trends(tmp_path):
    _offer(tmp_path)
    assert OF.rank(tmp_path)[0]["recommended_action"] == "PAUSE"
    TR.set_caps(tmp_path, 25, 1000, OWNER)
    urls = [f"https://a.example/{i}" for i in range(6)]
    TR.find(tmp_path, "usb microphone", key="k", opener=Opener(_answer(*urls)), now=NOW)
    r = OF.rank(tmp_path)[0]
    assert r["evidence_count"] == 6 and r["recommended_action"] != "PAUSE"
    assert r["network"] == "Impact"


def test_cli_add_refused_without_terminal(tmp_path, monkeypatch, capsys):
    from bau import cli
    monkeypatch.setenv("BAU_HOME", str(tmp_path))
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    rc = cli.main(["offers", "add", "x1", "--network", "Impact", "--merchant", "M",
                   "--product", "P", "--commission", "5%", "--link", "https://m.example/a",
                   "--disclosure", "#ad", "--channel", "tiktok", "--keyword", "p"])
    assert rc == 3 and "human at a terminal" in capsys.readouterr().err
    assert OF.load(tmp_path) == {}


# ------------------------------------------------------------------ to the floor


def _evidence(home, n=6):
    TR.set_caps(home, 25, 1000, OWNER)
    urls = [f"https://a.example/{i}" for i in range(n)]
    TR.find(home, "usb microphone", key="k", opener=Opener(_answer(*urls)), now=NOW)


def test_missions_send_ranked_offers_once_a_week(tmp_path):
    _offer(tmp_path)
    OF.add(tmp_path, "pill", network="Impact", merchant="Vita", product="sleep supplement",
           commission="10%", link="https://v.example/a", disclosure="#ad affiliate link",
           channels=["tiktok"], keywords=["usb microphone"], by=OWNER)
    _evidence(tmp_path)
    got = []

    def assign(home, role, objective, by, kind, source_note):
        got.append((role, kind, objective))
        return {"id": f"t{len(got)}"}

    out = {x["offer"]: x for x in OF.missions(tmp_path, OWNER, now=NOW, assign=assign)}
    assert out["acme-mic"]["sent"] and not out["pill"]["sent"]
    assert out["pill"]["why"] == "legal review first"
    role, kind, objective = got[0]
    assert (role, kind) == ("producer", "draft")
    assert "#ad - I earn a commission" in objective and "the owner posts" in objective
    again = OF.missions(tmp_path, OWNER, now=NOW + dt.timedelta(days=1), assign=assign)
    assert len(got) == 1 and not again[0]["sent"]
    with pytest.raises(PermissionError):
        OF.missions(tmp_path, "process:autopilot", now=NOW, assign=assign)


def test_offer_draft_is_not_refused_as_a_minors_task(tmp_path):
    # The brief once said "no minors"; the floor refuses any task whose words match
    # MINOR_REFERENCE, so every offer draft was refused (2026-12-26).
    from bau.autonomy import classify
    from bau.virtual_creator import MINOR_REFERENCE
    _offer(tmp_path)
    _evidence(tmp_path)
    got = []
    OF.missions(tmp_path, OWNER, now=NOW,
                assign=lambda home, role, objective, by, kind, source_note:
                got.append(objective) or {"id": "t1"})
    assert got and not MINOR_REFERENCE.search(got[0])
    assert classify(got[0], "draft") != "minors"
    assert "adults only" in got[0]


def test_missions_skip_offers_without_evidence(tmp_path):
    _offer(tmp_path)
    out = OF.missions(tmp_path, OWNER, now=NOW, assign=lambda *a, **k: pytest.fail("sent"))
    assert out == [{"offer": "acme-mic", "sent": False, "why": "PAUSE"}]


# ------------------------------------------------------------------ commissions

HEAD = "Action ID,Campaign,Action Date,Lock Date,Sale Amount,Action Earning,Status\n"


def _csv(tmp_path, body, name="r.csv"):
    p = tmp_path / name
    p.write_text(HEAD + body)
    return p


def _revenue(home):
    from bau.economics import Ledger, received_usd
    return [received_usd(r) for r in Ledger(home).revenue]


def test_import_counts_locked_once_and_lists_pending(tmp_path):
    _offer(tmp_path)
    p = _csv(tmp_path, "A1,Acme Audio US,2026-11-01,2026-12-01,$120.00,$9.60,Locked\n"
                       "A2,Acme Audio US,2026-12-10,2027-01-10,80,6.40,Pending\n")
    r = OF.import_report(tmp_path, p, OWNER, now=NOW)
    assert (r["counted"], r["counted_usd"], r["pending"], r["pending_usd"]) == (1, 9.6, 1, 6.4)
    assert _revenue(tmp_path) == [9.6]
    r = OF.import_report(tmp_path, p, OWNER, now=NOW)
    assert r["counted"] == 0 and r["already"] == 1 and _revenue(tmp_path) == [9.6]
    # after its lock date the pending one counts
    r = OF.import_report(tmp_path, p, OWNER, now=dt.datetime(2027, 1, 11, tzinfo=dt.UTC))
    assert r["counted"] == 1 and _revenue(tmp_path) == [9.6, 6.4]


def test_import_reversal_goes_back_out(tmp_path):
    _offer(tmp_path)
    OF.import_report(tmp_path, _csv(tmp_path, "A1,Acme Audio,11/01/2026,12/01/2026,120,9.60,"
                                              "Locked\n"), OWNER, now=NOW)
    r = OF.import_report(tmp_path, _csv(tmp_path, "A1,Acme Audio,11/01/2026,12/01/2026,120,"
                                                  "9.60,Reversed\n", "r2.csv"), OWNER, now=NOW)
    assert r["reversed"] == 1 and _revenue(tmp_path) == [9.6, -9.6]


def test_import_refuses_other_files_and_agents(tmp_path):
    bad = tmp_path / "x.csv"
    bad.write_text("Date,Amount\n2026-12-01,5\n")
    with pytest.raises(OF.OfferError, match="missing columns.*Action ID"):
        OF.import_report(tmp_path, bad, OWNER, now=NOW)
    with pytest.raises(PermissionError):
        OF.import_report(tmp_path, bad, "agent:finance", now=NOW)
    r = OF.import_report(tmp_path, _csv(tmp_path, "A9,Acme,x,not a date,1,2,Locked\n"),
                         OWNER, now=NOW)
    assert r["unreadable"] == [2] and _revenue(tmp_path) == []


# ------------------------------------------------------------------ what pays


def test_report_ranks_by_real_commission(tmp_path):
    _offer(tmp_path)
    OF.add(tmp_path, "cam", network="Impact", merchant="Lensly", product="webcam",
           commission="5%", link="https://l.example/a", disclosure="#ad", channels=["tiktok"],
           keywords=["webcam"], by=OWNER)
    OF.import_report(tmp_path, _csv(tmp_path, "A1,Lensly,2026-11-01,2026-12-01,50,2.50,"
                                              "Locked\n"), OWNER, now=NOW)
    rows = OF.report(tmp_path)
    assert [r["offer"] for r in rows] == ["cam", "acme-mic"]
    assert rows[0]["counted_usd"] == 2.5 and "never placed by BAU" in rows[0]["advice"]
    assert rows[1]["advice"] == "not tested yet"


# ------------------------------------------------------------------ the daily run


@pytest.fixture
def daily(tmp_path, monkeypatch):
    monkeypatch.setattr("bau.station.is_station", lambda *a, **k: False)
    monkeypatch.setattr("bau.governor.hold_reason", lambda *a, **k: None)
    _offer(tmp_path)
    TR.set_caps(tmp_path, 25, 1000, OWNER)
    return tmp_path


def _finder(urls_per_call=2, fail_after=None):
    calls = []

    def find(home, q, limit, now=None, audit=None):
        if fail_after is not None and len(calls) >= fail_after:
            raise TR.TrendError("not sent: would pass your caps")
        calls.append(q)
        return TR.find(home, q, limit, key="k", now=now, opener=Opener(_answer(
            *[f"https://r.example/{q.replace(' ', '-')}/{len(calls)}/{i}"
              for i in range(urls_per_call)])))
    find.calls = calls
    return find


def _assigner():
    got = []

    def assign(home, role, objective, by, kind, source_note):
        got.append({"role": role, "by": by, "kind": kind})
        return {"id": f"t{len(got)}"}
    assign.got = got
    return assign


def test_daily_run_is_off_until_the_owner_turns_it_on(daily):
    assert OF.auto(daily)["on"] is False
    find, assign = _finder(), _assigner()
    assert OF.tick(daily, now=NOW, find=find, assign=assign) == 0
    assert find.calls == [] and assign.got == []
    with pytest.raises(PermissionError):
        OF.set_auto(daily, True, "process:autopilot")
    with pytest.raises(PermissionError):
        OF.missions(daily, "process:autopilot", now=NOW, assign=assign)


def test_daily_run_hunts_then_sends_drafts_once_a_day(daily):
    OF.set_auto(daily, True, OWNER, now=NOW)
    find, assign = _finder(urls_per_call=3), _assigner()
    assert OF.tick(daily, now=NOW, find=find, assign=assign) == 1
    assert find.calls == ["podcast mic", "usb microphone"]      # saved sorted
    assert assign.got == [{"role": "producer", "by": "process:autopilot", "kind": "draft"}]
    last = OF.auto(daily)["last_run"]
    assert last["drafts_sent"] == ["acme-mic"] and last["new_results"] == 6
    # the same day: nothing more; Firecrawl is not called again
    assert OF.tick(daily, now=NOW + dt.timedelta(hours=5), find=find, assign=assign) == 0
    assert len(find.calls) == 2


def test_hunt_takes_turns_and_stops_at_the_cap(daily):
    OF.add(daily, "zeta-cam", network="Impact", merchant="Zeta", product="webcam",
           commission="5%", link="https://z.example/a", disclosure="affiliate link",
           channels=["tiktok"], keywords=["webcam", "streaming cam", "4k cam"], by=OWNER)
    find = _finder()
    h = OF.hunt(daily, now=NOW, find=find, max_searches=3)
    assert find.calls == ["podcast mic", "4k cam", "usb microphone"]
    h = OF.hunt(daily, now=NOW + dt.timedelta(days=1), find=find, max_searches=2)
    assert find.calls[3:] == ["podcast mic", "streaming cam"]   # next turn; acme wraps round
    stopped = OF.hunt(daily, now=NOW + dt.timedelta(days=2), find=_finder(fail_after=1),
                      max_searches=5)
    assert len(stopped["searched"]) == 1 and "caps" in stopped["stopped"]
    assert h["stopped"] is None


def test_daily_run_waits_on_hold_station_and_missing_producer(daily, monkeypatch):
    OF.set_auto(daily, True, OWNER, now=NOW)
    monkeypatch.setattr("bau.governor.hold_reason", lambda *a, **k: "owner hold")
    assert OF.tick(daily, now=NOW, find=_finder(), assign=_assigner()) == 0
    monkeypatch.setattr("bau.governor.hold_reason", lambda *a, **k: None)
    monkeypatch.setattr("bau.station.is_station", lambda *a, **k: True)
    assert OF.tick(daily, now=NOW, find=_finder(), assign=_assigner()) == 0
    monkeypatch.setattr("bau.station.is_station", lambda *a, **k: False)

    def no_producer(*a, **k):
        raise KeyError("producer is not approved")
    assert OF.tick(daily, now=NOW, find=_finder(), assign=no_producer) == 0
    assert "producer" in OF.auto(daily)["last_run"]["note"]
