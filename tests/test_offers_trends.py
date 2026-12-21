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
