"""The departments at work (the owner, 2026-11-20: the women "don't move or get to work";
"everybody has connections to things so they can work"): business tools the agents read,
finance and marketing agents, daily standing work, shifts whenever work waits, and the cards
that ask the owner to approve a worker and to file delivered work."""

import datetime as dt
import json

import pytest

from bau import agentfolders as AF
from bau import departments as D
from bau import workstation as W


def test_the_business_tools_read_the_real_records_and_never_project(tmp_path, monkeypatch):
    from bau.gateway import CallRequest
    from bau.runtime import build_gateway
    monkeypatch.setenv("BAU_HOME", str(tmp_path))
    eco = tmp_path / "economics"
    eco.mkdir()
    now = dt.datetime.now(dt.UTC)
    rows = [{"ts": now.isoformat(), "gross_usd": 10.0, "platform_fee": 2.0},
            {"ts": (now - dt.timedelta(days=10)).isoformat(), "gross_usd": 5.0,
             "platform_fee": 1.0},
            {"ts": now.isoformat(), "gross_usd": 3.0, "platform_fee": -0.6, "refund": True}]
    (eco / "revenue.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    gw = build_gateway(tmp_path)
    money = gw.invoke(CallRequest("agent:finance", "data.money", {}))
    assert money["today"]["received_usd"] == round(8.0 - 2.4, 2)        # refund counted
    assert money["last_30_days"]["received_usd"] == round(8.0 - 2.4 + 4.0, 2)
    assert money["today"]["refunds"] == 1 and "projected" in money["note"]
    fv = gw.invoke(CallRequest("agent:finance", "data.fanvue", {}))
    assert fv["posted"] == 0 and fv["fan_chat"]["waiting"] == 0


@pytest.mark.parametrize("name", ["finance", "marketer"])
def test_the_new_agents_are_valid_read_and_draft_only(name):
    a = AF.load(name, None)
    assert AF.problems(a) == []
    assert set(a.tools) <= {"data.money", "data.fanvue", "data.desk", "memory.search",
                            "memory.brain", "search.web", "artifact.write_draft"}


def test_every_standing_objective_passes_the_productivity_manager():
    for d in D.standing():
        assert not W.EXTERNAL.search(d["objective"]), d
        assert d["kind"] in W.LOW_RISK and d["role"] in AF.names(None)


def test_standing_work_only_for_approved_agents_each_on_its_own_clock(tmp_path):
    assert D.due(tmp_path) == []                                     # nobody approved
    AF.approve("finance", "human:owner", tmp_path)
    jobs = [d["objective"] for d in D.standing() if d["role"] == "finance"]
    assert len(jobs) >= 2                                            # more than one a day
    made = D.due(tmp_path)
    assert [t["role"] for t in made] == ["finance"] * min(len(jobs), D.MAX_OPEN)
    assert all(t["status"] == "approved" for t in made)
    assert D.due(tmp_path) == []                                     # at most MAX_OPEN
    st = W._load(tmp_path)
    for t in st["tasks"]:
        t["status"] = "done"
    W._save(tmp_path, st)
    assert D.due(tmp_path) == []                                     # not again so soon
    later = dt.datetime.now(dt.UTC) + dt.timedelta(hours=9)
    again = D.due(tmp_path, now=later)                               # the 8-hour job only
    every = {d["objective"]: d["every_hours"] for d in D.standing()}
    assert again and all(every[t["objective"]] <= 9 for t in again)
    much_later = dt.datetime.now(dt.UTC) + dt.timedelta(hours=25)
    st = W._load(tmp_path)
    for t in st["tasks"]:
        t["status"] = "done"
    W._save(tmp_path, st)
    assert {t["objective"] for t in D.due(tmp_path, now=much_later)} <= set(jobs)


def test_a_job_an_outside_failure_stopped_comes_back_within_the_hour(tmp_path):
    """The owner, 2026-12-20: a day of Z.ai outages left every worker idle until the next day.
    A standing job that failed because Z.ai was busy is given out again after an hour; one the
    worker failed by herself keeps its usual clock."""
    AF.approve("finance", "human:owner", tmp_path)
    made = D.due(tmp_path)
    st = W._load(tmp_path)
    busy = "RuntimeError: ProviderError: https://api.z.ai/api/paas/v4 is busy (HTTP 429)"
    for t in st["tasks"]:
        t.update(status="failed", result=busy)
    st["tasks"][1].update(result="the answer cites no source")        # her own mistake
    W._save(tmp_path, st)
    soon = dt.datetime.now(dt.UTC) + dt.timedelta(minutes=30)
    assert D.due(tmp_path, now=soon) == []                           # not in a loop
    hour = dt.datetime.now(dt.UTC) + dt.timedelta(minutes=70)
    again = D.due(tmp_path, now=hour)
    assert [t["objective"] for t in again] == [made[0]["objective"]]


def test_no_new_standing_work_while_the_owner_has_her_card(tmp_path):
    AF.approve("finance", "human:owner", tmp_path)
    D.due(tmp_path)
    st = W._load(tmp_path)
    for t in st["tasks"]:
        t["status"] = "done"
    st["tasks"][0]["status"] = "waiting_owner"
    W._save(tmp_path, st)
    later = dt.datetime.now(dt.UTC) + dt.timedelta(hours=30)
    assert D.due(tmp_path, now=later) == []                          # no pile of cards


def test_the_world_puts_finance_and_marketing_in_their_rooms():
    from bau.world import DESK
    assert DESK["finance"] == "finance" and DESK["marketer"] == "market"


def test_the_owner_approves_a_worker_and_files_delivered_work_on_cards(tmp_path):
    from bau.assistant import Assistant
    j = Assistant(tmp_path)
    cards = {j.pending[p["id"]].args.get("agent"): p for p in j.setup_waiting()
             if p["tool"] == "agent_approve"}
    assert {"finance", "marketer", "researcher", "producer"} <= set(cards)
    assert not cards["finance"]["voice"]                              # a click, never voice
    with pytest.raises(PermissionError):
        j.confirm(cards["finance"]["id"], True, "jarvis")
    assert j.confirm(cards["finance"]["id"], True, "human:owner")["done"]
    assert AF.approval(AF.load("finance", tmp_path), tmp_path) == "approved"
    j.confirm(cards["marketer"]["id"], False, "human:owner")          # Not now: asked later
    again = [p for p in j.setup_waiting() if p["tool"] == "agent_approve"]
    assert all(j.pending[p["id"]].args["agent"] != "marketer" for p in again)
    # a department delivers: its work pops up once, Accept files it
    t = W.assign(tmp_path, "finance", "Write today's earnings report", "human:owner")
    st = W._load(tmp_path)
    st["tasks"][-1].update(status="review", result="1 fact(s) no tool result backs: x",
                           report="Received today: $0.00.")
    W._save(tmp_path, st)
    work = [p for p in j.setup_waiting() if p["tool"] == "work_review"]
    assert len(work) == 1 and "Received today: $0.00." in work[0]["summary"]
    assert "Not checked" in work[0]["summary"]                      # said plainly
    assert j.confirm(work[0]["id"], True, "human:owner")["done"]
    assert W._load(tmp_path)["tasks"][-1]["seen"]["kept"] is True
    assert not [p for p in j.setup_waiting() if p["tool"] == "work_review"]
    assert t["role"] == "finance"


def test_filing_a_review_lets_the_department_work_again(tmp_path):
    """Found 2026-11-21: a filed review stayed open, so that department never worked again."""
    AF.approve("finance", "human:owner", tmp_path)
    task = D.due(tmp_path)[0]
    st = W._load(tmp_path)
    st["tasks"][0]["status"] = "review"                      # its check did not pass
    W._save(tmp_path, st)
    tomorrow = dt.datetime.now(dt.UTC) + dt.timedelta(days=2)
    assert D.due(tmp_path, tomorrow) == []                   # still waiting for the owner
    W.mark_seen(tmp_path, task["id"], "human:owner", False)
    assert [t["role"] for t in D.due(tmp_path, tomorrow)] == ["finance"]


def test_the_floor_shows_real_pace_only(tmp_path):
    now = dt.datetime.now(dt.UTC)
    iso = lambda d: (now - dt.timedelta(minutes=d)).isoformat(timespec="seconds")  # noqa: E731
    st = {"tasks": [
        {"id": "wt_a", "role": "finance", "objective": "a", "status": "done", "created": iso(60),
         "started": iso(30), "finished": iso(20)},                   # a 10-minute run
        {"id": "wt_b", "role": "finance", "objective": "b", "status": "running", "created": iso(6),
         "started": iso(5), "finished": ""},
        {"id": "wt_c", "role": "producer", "objective": "c", "status": "queued", "created": iso(1),
         "finished": ""}]}
    p = W.pace(st, now)
    assert p["finance"]["done_today"] == (1 if iso(20)[:10] == now.date().isoformat() else 0)
    assert p["finance"]["running"]["usual_s"] == 600
    assert p["finance"]["running"]["percent"] == 50
    assert p["finance"]["just_finished"]["objective"] == "a"
    assert p["producer"] == {"done_today": 0, "running": None, "just_finished": None}


def test_the_workstation_view_carries_the_pace(tmp_path):
    AF.approve("finance", "human:owner", tmp_path)
    v = W.view(tmp_path)
    assert "done_today" in v and all("pace" in w for w in v["workers"])


def test_the_extra_standing_jobs_work_toward_the_first_sale():
    # The owner, 2026-12-13: revenue first. Past the four daily jobs, nothing is Fanvue work,
    # and prospects are businesses with their public page, never harvested contact details.
    # The session pipeline's two workers (the owner, 2026-12-30: an agent team for live
    # sessions) read and draft only, and work only once he approves their folders.
    extra = [d for d in D.standing()[4:] if not d["role"].startswith("session-")]
    assert {d["role"] for d in extra} == {"finance", "researcher", "producer"}
    assert not any("fan" in d["objective"].lower().split() or "Fanvue" in d["objective"]
                   for d in extra)
    prospects = next(d["objective"] for d in extra if d["role"] == "researcher")
    assert "PROSPECT:" in prospects and "no personal contact details" in prospects
    from bau import services
    assert all(k in prospects for k in ("lead_recovery", "receptionist", "reputation"))
    assert {"lead_recovery", "receptionist", "reputation"} <= set(services.OFFERS)


def test_the_easy_sales_jobs_are_drafts_and_research_only():
    # The owner, 2026-12-20: "give jarvis other easy money makin tasks". Small digital
    # products drafted for the owner to list, their going prices with a link each, and a
    # price test inside the daily earnings report; nothing goes out by itself.
    jobs = D.standing()
    product = next(d for d in jobs if "digital product" in d["objective"])
    assert product["role"] == "producer" and product["kind"] == "draft"
    assert "no invented results" in product["objective"]
    prices = next(d for d in jobs if "PRODUCT:" in d["objective"])
    assert prices["role"] == "researcher" and "https link" in prices["objective"]
    report = jobs[0]
    assert report["role"] == "finance" and "price test" in report["objective"]
    assert "too few sales" in report["objective"]
    assert sum(d["role"] == "finance" for d in jobs) == D.MAX_OPEN


def test_the_marketplace_jobs_find_buyers_and_draft_honest_listings():
    # The owner, 2026-12-20: "more money makin activity". Where buyers already look, with
    # each marketplace's own rules on AI-made work, and listings that say so plainly.
    jobs = D.standing()
    where = next(d for d in jobs if "MARKETPLACE:" in d["objective"])
    assert where["role"] == "researcher" and "AI-made work" in where["objective"]
    listing = next(d for d in jobs if "marketplace listing" in d["objective"])
    assert listing["role"] == "producer" and listing["kind"] == "draft"
    assert "AI-assisted" in listing["objective"] and "no invented reviews" in listing["objective"]


def test_the_producer_drafts_a_product_gumroad_allows():
    # The owner, 2026-12-14: digital products next. The draft job itself names nothing
    # Gumroad's prohibited list or BAU's rules keep off a product.
    from bau import gumroad
    job = next(d["objective"] for d in D.standing() if "Gumroad" in d["objective"])
    assert job.startswith("Draft one small digital product")
    gumroad.allowed(job.split(":", 1)[1].split("Give its title")[0])
    assert "nothing about AI tools" in job and "no promise of earnings" in job


def test_the_session_workers_read_and_draft_only_and_see_the_sessions(tmp_path, monkeypatch):
    from bau import sessions
    from bau.gateway import CallRequest
    from bau.runtime import build_gateway
    for n in ("session-editor", "session-analyst"):
        a = AF.load(n, None)
        assert AF.problems(a) == [] and a.skills
        assert set(a.tools) <= {"data.sessions", "data.money", "memory.brain",
                                "artifact.write_draft"}
    jobs = [d for d in D.standing() if d["role"].startswith("session-")]
    assert {d["role"] for d in jobs} == {"session-editor", "session-analyst"}
    assert all(d["kind"] in W.LOW_RISK and not W.EXTERNAL.search(d["objective"]) for d in jobs)
    monkeypatch.setenv("BAU_HOME", str(tmp_path))
    src = tmp_path / "rec.mp4"
    src.write_bytes(b"a recording")
    job = sessions.add(tmp_path, src, "Liv", "human:owner", consent=True, ai_made=True)
    got = build_gateway(tmp_path).invoke(CallRequest("agent:session-editor", "data.sessions",
                                                     {}))
    assert got["jobs"][0]["job"] == job["job_id"] and got["jobs"][0]["ai_made"] is True
    assert got["watched_folders"] == 0 and "projected" in got["note"]
