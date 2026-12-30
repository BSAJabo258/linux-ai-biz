"""The iPhone's mansion floor (the owner's ask 2026-12-26): each assistant's room and state from
her real job, the cards waiting for him, and money kept from the ledger's own rows only."""

import datetime as dt

from bau.economics import Ledger
from bau.world import income, mansion
from tests.test_world import NOW, job


def test_mansion_puts_each_assistant_where_her_job_says(tmp_path):
    job(tmp_path, "researcher", "RUNNING")
    m = mansion(tmp_path, [{"id": "p1", "tool": "work_review", "summary": "her report"}], NOW)
    who = {a["name"]: a for a in m["agents"]}
    assert who["researcher"]["room"] == "research" and who["researcher"]["state"] == "working"
    assert who["researcher"]["task"] == "find mug suppliers"
    assert who["researcher"]["look"] == "researcher" and who["researcher"]["pose"] == "working"
    assert m["agents"][0]["name"] == "jarvis"
    assert m["pending"][0]["id"] == "p1"
    assert {r["id"] for r in m["rooms"]} >= {"hq", "research", "studio", "approvals"}


def test_income_counts_only_money_kept_and_splits_by_day_and_channel(tmp_path):
    led = Ledger(tmp_path)
    led.sale(20.0, factory="fanvue", platform_fee=4.0, when=NOW - dt.timedelta(hours=1))
    led.sale(10.0, factory="gumroad", platform_fee=1.5, when=NOW - dt.timedelta(days=3))
    led.sale(10.0, factory="gumroad", platform_fee=1.5, refund=True,
             when=NOW - dt.timedelta(days=2))
    led.sale(50.0, factory="paypal", when=NOW - dt.timedelta(days=40))
    got = income(tmp_path, NOW)
    assert got["today_usd"] == 16.0
    assert got["all_usd"] == round(16.0 + 8.5 + got["by_channel"]["gumroad"] - 8.5 + 50.0, 2)
    assert got["by_channel"]["fanvue"] == 16.0 and got["by_channel"]["paypal"] == 50.0
    assert got["week_usd"] == round(got["all_usd"] - 50.0, 2)


def test_no_sales_means_zero_not_a_guess(tmp_path):
    got = income(tmp_path, NOW)
    assert got == {"today_usd": 0.0, "week_usd": 0.0, "all_usd": 0.0, "by_channel": {}}
