"""Merchant intelligence: evidence kinds, the owner's weights, two sources, honest profit,
seasonal discovery inside the caps, the producer's proposals checked against real results."""

from __future__ import annotations

import datetime as dt
import json

import pytest

from bau import merchant as M
from bau import trends as TR

NOW = dt.datetime(2026, 12, 21, 12, tzinfo=dt.UTC)
OWNER = "human:owner"
AMZ = "https://www.amazon.com/gp/bestsellers/home-garden/gift-wrap"
EBAY = "https://www.ebay.com/sch/i.html?_nkw=gift+wrap+kit&LH_Sold=1"
RED = "https://www.reddit.com/r/Christmas/comments/abc/wrapping_hacks"
ETSY = "https://www.etsy.com/listing/123/printable-gift-tags"


def _signals(home, *urls, query="gift wrapping supplies site:amazon.com", text=""):
    d = home / "trends"
    d.mkdir(parents=True, exist_ok=True)
    with (d / "signals.jsonl").open("a") as f:
        for u in urls:
            f.write(json.dumps({"at": NOW.isoformat(), "query": query, "url": u,
                                "title": f"Gift wrap kit {text}", "description": ""}) + "\n")


def test_evidence_kinds_keep_views_apart_from_sales():
    assert M.evidence_kind(EBAY) == "sold"
    assert M.evidence_kind("https://www.ebay.com/itm/1") == "listing"
    assert M.evidence_kind(AMZ) == "sales_rank"
    assert M.evidence_kind("https://www.amazon.com/dp/B01") == "listing"
    assert M.evidence_kind(RED) == "feedback"
    assert M.evidence_kind("https://www.tiktok.com/@a/video/1") == "attention"
    assert M.evidence_kind("https://trends.google.com/trends/explore?q=x") == "interest"
    assert M.evidence_kind(ETSY) == "listing"


def test_one_source_needs_evidence_two_qualify(tmp_path):
    _signals(tmp_path, AMZ, RED)
    o = M.add_opportunity(tmp_path, "wrap-kit", name="Gift wrap kit",
                          category="gift wrapping supplies", method="affiliate",
                          fulfilment="affiliate", evidence=[AMZ], by=OWNER, now=NOW)
    assert o["state"] == "NEEDS_EVIDENCE"
    o = M.add_opportunity(tmp_path, "wrap-kit", name="Gift wrap kit",
                          category="gift wrapping supplies", method="affiliate",
                          fulfilment="affiliate", evidence=[RED], by=OWNER, now=NOW)
    assert o["scored"]["sources"] == 2 and o["state"] in ("QUALIFIED", "OWNER_REVIEW")
    assert o["scored"]["parts"]["sales"] == 1.0                 # a best-seller rank
    assert "profit unknown: needs price" in o["scored"]["notes"]
    assert o["state"] == "QUALIFIED"           # no decision asked before profit is known


def test_links_not_in_bau_research_are_not_evidence(tmp_path):
    _signals(tmp_path, AMZ)
    o = M.add_opportunity(tmp_path, "wrap-kit", name="Gift wrap kit", category="x",
                          method="resale", fulfilment="local",
                          evidence=[AMZ, "https://made-up.example/proof"], by=OWNER, now=NOW)
    assert [e["url"] for e in o["evidence"]] == [AMZ]
    assert o["dropped_links"] == ["https://made-up.example/proof"]


def test_rejections_music_counterfeit_negative_margin_and_regulated(tmp_path):
    _signals(tmp_path, AMZ, RED)
    kw = dict(category="gifts", method="resale", fulfilment="local", evidence=[AMZ, RED],
              by=OWNER, now=NOW)
    assert M.add_opportunity(tmp_path, "beats", name="Drum kit sample pack", **kw)["state"] \
        == "REJECTED"
    assert M.add_opportunity(tmp_path, "bag", name="Designer bag dupe", **kw)["state"] \
        == "REJECTED"
    kid = M.add_opportunity(tmp_path, "kid", name="Kids craft kit", **kw)
    assert kid["legal_review"] and kid["state"] == "QUALIFIED"
    M.add_opportunity(tmp_path, "mug", name="Heated mug", **kw)
    o = M.set_opportunity(tmp_path, "mug", OWNER, price=20,
                          costs={"cost_usd": 18, "shipping_usd": 4, "fees_usd": 3}, now=NOW)
    assert o["scored"]["profit"]["net_usd"] == -5.0 and o["state"] == "REJECTED"
    with pytest.raises(M.MerchantError, match="two sources or an open risk"):
        M.set_opportunity(tmp_path, "mug", OWNER, state="APPROVED", now=NOW)


def test_profit_by_method_with_the_owners_numbers(tmp_path):
    _signals(tmp_path, AMZ, RED)
    kw = dict(category="gifts", evidence=[AMZ, RED], by=OWNER, now=NOW)
    M.add_opportunity(tmp_path, "resell", name="Wrap kit", method="resale", fulfilment="local",
                      **kw)
    o = M.set_opportunity(tmp_path, "resell", OWNER, price=25, competition="low", costs={
        "cost_usd": 8, "shipping_usd": 0, "fees_usd": 2.5, "refund_pct": 4}, now=NOW)
    assert o["scored"]["profit"] == {"net_usd": 13.5, "margin_pct": 54.0, "kind": "resale"}
    assert o["state"] == "OWNER_REVIEW"                          # 2 sources, sales, margin
    assert M.set_opportunity(tmp_path, "resell", OWNER, state="APPROVED", now=NOW)["state"] \
        == "APPROVED"
    M.add_opportunity(tmp_path, "aff", name="Tech pouch", method="affiliate",
                      fulfilment="affiliate", **kw)
    a = M.set_opportunity(tmp_path, "aff", OWNER, price=50, costs={"commission_pct": 8},
                          now=NOW)
    assert a["scored"]["profit"]["net_usd"] == 4.0 and a["scored"]["profit"]["kind"] == \
        "commission"
    with pytest.raises(PermissionError):
        M.set_opportunity(tmp_path, "aff", "process:autopilot", state="APPROVED")


def test_christmas_mail_is_too_late_after_the_cutoff(tmp_path):
    _signals(tmp_path, AMZ, RED)
    o = M.add_opportunity(tmp_path, "ship", name="Blanket", category="winter comfort gifts",
                          method="resale", fulfilment="ship", evidence=[AMZ, RED], by=OWNER,
                          now=NOW)
    assert o["category_season"] == "christmas" and o["scored"]["parts"]["fulfilment"] == 0.0
    assert "too late to promise Christmas delivery by mail" in o["scored"]["notes"]


def test_discovery_rotates_sources_and_stays_in_the_caps(tmp_path):
    TR.set_caps(tmp_path, 25, 1000, OWNER)
    asked = []

    def find(home, q, limit, now=None, audit=None):
        if len(asked) >= 3:
            raise TR.TrendError("not sent: would pass your caps")
        asked.append(q)
        return {"credits": 2, "new": 1}
    r = M.discover(tmp_path, now=NOW, find=find, max_searches=5)
    assert asked[0] == "last minute christmas gifts best sellers site:amazon.com"
    assert len(r["searched"]) == 3 and "caps" in r["stopped"]
    asked.clear()

    def find2(home, q, limit, now=None, audit=None):
        asked.append(q)
        return {"credits": 2, "new": 1}
    M.discover(tmp_path, now=NOW + dt.timedelta(days=1), find=find2, max_searches=2)
    assert asked[0] == "last minute christmas gifts sold site:ebay.com"     # the next place
    after = M.active_queries(dt.datetime(2026, 12, 27, tzinfo=dt.UTC))
    assert not any(s == "christmas" for s, _ in after)
    assert any(s == "new-year" for s, _ in after)


def test_producer_proposals_keep_only_real_links(tmp_path):
    _signals(tmp_path, AMZ, RED, ETSY, text="$12")
    report = (
        "OPPORTUNITY: Printable gift tags | gift wrapping supplies | own | digital | "
        f"{ETSY}, {RED} | $12\n"
        "OPPORTUNITY: Magic heater | winter comfort gifts | resale | ship | "
        "https://invented.example/a, https://invented.example/b | 30\n"
        "OPPORTUNITY: Gift wrap kit | gift wrapping supplies | affiliate | affiliate | "
        f"{AMZ} | 99\n")
    out = M.collect(tmp_path, report, now=NOW)
    assert out["recorded"] == ["printable-gift-tags", "gift-wrap-kit"]
    assert any("Magic heater" in s for s in out["skipped"])
    opps = M.opportunities(tmp_path)
    assert opps["printable-gift-tags"]["price_usd"] == 12.0      # shown on the page
    assert opps["gift-wrap-kit"]["price_usd"] is None             # $99 shown nowhere
    assert opps["gift-wrap-kit"]["state"] == "NEEDS_EVIDENCE"


def test_brief_has_all_ten_sections_and_says_what_is_unknown(tmp_path):
    _signals(tmp_path, AMZ, RED)
    M.discover(tmp_path, now=NOW, find=lambda *a, **k: {"credits": 0, "new": 0},
               max_searches=1)
    M.add_opportunity(tmp_path, "wrap-kit", name="Gift wrap kit",
                      category="gift wrapping supplies", method="affiliate",
                      fulfilment="affiliate", evidence=[AMZ, RED], by=OWNER, now=NOW)
    text = M.board_text(M.board(tmp_path, NOW))
    for n in range(1, 11):
        assert f"\n{n}. " in text
    assert "Views, searches and listings are not sales" in text
    assert "profit unknown (price)" in text
    assert "Gift wrap kit: profit unknown: needs price" in text
