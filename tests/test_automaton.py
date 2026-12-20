"""The automaton (src/bau/automaton.py, the owner's choice 2026-11-10: "make money or die",
full automaton, $0 budget): the owner switches it on, the feed queues posts without the Accept
card, hosted models are skipped while the budget is $0, and it dies (governor HOLD, autopost
off) after 30 days without income or on any spending past its budget."""

import datetime as dt

import pytest
from test_creator_feed import fake_draw, home  # noqa: F401 - the shared fixture

from bau import automaton as M
from bau import autopilot as A
from bau import creator_feed as C
from bau import fanvue as F
from bau.governor import hold_reason
from bau.models.providers import ScriptedProvider

T0 = dt.datetime(2026, 11, 10, 12, tzinfo=dt.UTC)


def day(n):
    return T0 + dt.timedelta(days=n)


def ledger(home, name, when, usd):  # noqa: F811
    """Rows written the way BAU really writes them (Ledger.sale / Ledger.cost). A hand-written
    row once hid that the automaton read a field the ledger never writes (2026-11-11)."""
    from bau.economics import Ledger
    if name == "revenue.jsonl":
        Ledger(home).sale(usd, when=when)
    else:
        Ledger(home).cost("model", usd, when=when)


def test_only_the_owner_switches_it_on_and_it_turns_autopost_on(home):  # noqa: F811
    with pytest.raises(PermissionError):
        M.start(home, "jarvis", "subscribers", 3)
    s = M.start(home, "human:owner", "subscribers", 3, now=T0)
    assert s["on"] and s["budget_usd"] == 0 and s["die_after_days"] == 30
    assert F.autopost_choice(home)["on"] and M.free_only(home)
    with pytest.raises(PermissionError):
        M.stop(home, "automaton")
    M.stop(home, "human:owner")
    assert not M.running(home) and not F.autopost_choice(home)["on"]


def test_thirty_days_without_income_and_it_dies(home):  # noqa: F811
    M.start(home, "human:owner", "subscribers", 3, now=T0)
    assert not M.check(home, day(29)).get("dead") and hold_reason(home) is None
    s = M.check(home, day(30))
    assert s["dead"]["why"] == "no income in 30 days"
    assert "automaton died" in hold_reason(home)                 # HOLD: only read-only runs
    assert not F.autopost_choice(home)["on"] and not M.running(home)
    from bau.status import dashboard
    assert any(i["color"] == "RED" and i["item"].startswith("automaton died")
               for i in dashboard(home)["items"])


def test_income_resets_the_clock(home):  # noqa: F811
    M.start(home, "human:owner", "subscribers", 3, now=T0)
    ledger(home, "revenue.jsonl", day(20), 4.99)
    s = M.check(home, day(45))
    assert not s.get("dead") and s["income_usd"] == 4.99 and s["days_left_to_earn"] == 5.0
    assert M.check(home, day(50))["dead"]["why"] == "no income in 30 days"


def test_spending_past_a_zero_budget_kills_it(home):  # noqa: F811
    M.start(home, "human:owner", "subscribers", 3, now=T0)
    ledger(home, "costs.jsonl", day(-1), 9.0)                    # before its start: not counted
    assert not M.check(home, day(1)).get("dead")
    ledger(home, "costs.jsonl", day(2), 0.0008)                  # one paid model call
    assert M.check(home, day(3))["dead"]["why"].startswith("spent $0.00")


def test_while_it_runs_the_feed_queues_posts_without_the_accept_card(home, monkeypatch):  # noqa: F811
    from bau import team
    monkeypatch.setattr(team, "show", lambda h: {"boss": "qwen3.5-9b"})
    M.start(home, "human:owner", "subscribers", 2)
    assert C.fill(home) == 2                                     # two draft jobs queued
    model = ScriptedProvider(["Golden hour on the roof."] * 2)
    A.run(home, {"draft": lambda t: C.make_post(home, t, draw=fake_draw([]),
                                               factory=lambda m, h: (model, {}))}, max_steps=4)
    assert F.Queue(home).review() == []
    pending = F.Queue(home).pending()
    assert len(pending) == 2 and all(F.AI_LABEL in i["caption"] for i in pending)


def test_a_zero_budget_uses_only_this_computers_models(home, monkeypatch):  # noqa: F811
    from bau import assistant
    seen = []

    class Hosted:
        waits = 1

    def provider_for(mid, h):
        seen.append(mid)
        local = mid == "qwen3.5-9b"
        return (object() if local else Hosted()), {
            "deployment": "local" if local else "hosted", "api_key_env": None}
    monkeypatch.setattr("bau.runtime.provider_for", provider_for)
    M.start(home, "human:owner", "subscribers", 1)
    _, rec = assistant.pick_model(home)
    assert rec["deployment"] == "local"
    M.stop(home, "human:owner")
    _, rec = assistant.pick_model(home)
    assert rec["deployment"] == "hosted"                         # off: the owner's usual order


# The owner's ask (2026-11-10, after Conway-Research/automaton, MIT): give it a fighting chance
# and the means, the safe way: earnings it may reinvest, survival tiers, and growing on Accept.
def test_it_may_spend_a_share_of_what_it_really_earned_up_to_the_cap(home):  # noqa: F811
    M.start(home, "human:owner", "subscribers", 3, now=T0, reinvest_pct=50,
            reinvest_cap_usd=20)
    s = M.status(home, day(1))
    assert s["tier"] == "low_compute" and s["money_left_usd"] == 0 and M.free_only(home)
    ledger(home, "revenue.jsonl", day(1), 10.0)
    s = M.status(home, day(2))
    assert s["earned_budget_usd"] == 5.0 and s["tier"] == "normal" and not M.free_only(home)
    ledger(home, "revenue.jsonl", day(2), 100.0)
    assert M.status(home, day(3))["earned_budget_usd"] == 20.0        # the cap holds
    ledger(home, "costs.jsonl", day(3), 21.0)
    assert M.check(home, day(3))["dead"]["why"].startswith("spent $21.00, over its $20.00")


def test_no_reinvest_chosen_means_no_money_from_earnings(home):  # noqa: F811
    M.start(home, "human:owner", "subscribers", 3, now=T0)
    ledger(home, "revenue.jsonl", day(1), 50.0)
    s = M.status(home, day(2))
    assert s["earned_budget_usd"] == 0 and s["tier"] == "low_compute"


def test_the_last_week_without_income_is_critical(home):  # noqa: F811
    M.start(home, "human:owner", "subscribers", 3, now=T0)
    assert M.status(home, day(22))["tier"] == "low_compute"
    assert M.status(home, day(23))["tier"] == "critical"
    M.check(home, day(30))
    assert M.status(home, day(30))["tier"] == "dead"


def test_it_grows_only_after_earning_and_only_on_the_owners_word(home):  # noqa: F811
    M.start(home, "human:owner", "subscribers", 2, now=T0, grow_at_usd=25)
    assert not M.status(home, day(1))["grow_ready"]
    with pytest.raises(ValueError):
        M.grow(home, "human:owner", 4)
    ledger(home, "revenue.jsonl", day(1), 30.0)
    assert M.status(home, day(2))["grow_ready"]
    with pytest.raises(PermissionError):
        M.grow(home, "automaton", 4)                                  # never by itself
    with pytest.raises(ValueError, match="more than 2"):
        M.grow(home, "human:owner", 2)
    s = M.grow(home, "human:owner", 4)
    assert s["per_day"] == 4 and F.autopost_choice(home)["per_day"] == 4
    assert not s["grow_ready"]                    # next time only after twice as much
    ledger(home, "revenue.jsonl", day(3), 30.0)
    assert M.status(home)["grow_ready"]


def test_it_counts_the_money_fanvue_really_paid(home):  # noqa: F811
    """What fanvue.sync_earnings writes: gross, Fanvue's cut as the platform fee, a refund
    as a refund row. Income is what was kept; a refund lowers it and never resets the clock."""
    from bau.economics import Ledger
    M.start(home, "human:owner", "subscribers", 3, now=T0, reinvest_pct=50,
            reinvest_cap_usd=100)
    led = Ledger(home)
    led.sale(20.0, factory="fanvue", platform_fee=4.0, when=day(4))
    led.sale(14.99, factory="fanvue", platform_fee=3.0, when=day(5))
    led.sale(14.99, factory="fanvue", platform_fee=-3.0, refund=True, when=day(6))
    s = M.status(home, day(7))
    assert s["income_usd"] == 16.0 and s["earned_budget_usd"] == 8.0
    assert s["last_income_at"] == day(5).isoformat(timespec="seconds")
    assert not M.check(home, day(34)).get("dead")                # 30 days after day 5 ...
    assert M.check(home, day(35))["dead"]["why"] == "no income in 30 days"   # ... not day 6


# The owner's choice (2026-12-20): on $0 the automaton may still use hosted models priced at
# $0 (Z.ai Flash, then Groq), the local model last; anything that costs money stays out.
def test_a_zero_budget_still_uses_hosted_models_that_cost_nothing(home, monkeypatch):  # noqa: F811
    from bau import assistant

    class Hosted:
        waits = 1
        timeout = 1

    price = {"glm-4.7-flash-zai": 0, "claude-opus-5-5": 15}

    def provider_for(mid, h):
        if mid == "qwen3.5-9b":
            return object(), {"deployment": "local", "api_key_env": None}
        if mid in price:
            return Hosted(), {"deployment": "cloud", "api_key_env": None,
                              "cost_in_per_mtok": price[mid], "cost_out_per_mtok": price[mid]}
        raise KeyError(mid)
    monkeypatch.setattr("bau.runtime.provider_for", provider_for)
    M.start(home, "human:owner", "subscribers", 1)
    assert M.free_only(home)
    _, rec = assistant.pick_model(home)
    assert rec["id"] == "glm-4.7-flash-zai" and rec["fallbacks"] == ["qwen3.5-9b"]
    assert not M.costs_nothing({"cost_in_per_mtok": 0})          # no full price: it costs
