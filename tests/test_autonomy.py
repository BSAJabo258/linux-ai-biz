"""The owner's autonomy list, mission deadlines and three strikes (docs/WORKSTATION.md).

PRE_APPROVED lets the productivity manager start the work alone, inside the owner's limits;
ASK_ME holds it on a card; FORBIDDEN refuses it with no card. Hard rules sit above the list.
A strike is a task the worker itself failed; three retire it and a successor takes over.
"""

from __future__ import annotations

import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from types import SimpleNamespace

import pytest

from bau import agentfolders as AF
from bau import autonomy as A
from bau import workstation as W
from bau.audit import AuditLog

OWNER = "human:owner"


@pytest.fixture
def home(tmp_path):
    AF.new("helper", tmp_path, "producer")
    AF.approve("helper", OWNER, tmp_path, AuditLog(tmp_path / "audit" / "chain.jsonl"))
    W.refresh(tmp_path)
    return tmp_path


def helper(st):
    return next(w for w in st["workers"] if w["role"] == "helper")


def ok(role, objective, mission_id, job):
    return SimpleNamespace(status="COMPLETED", final_text="Saved: https://example.com/caption-1",
                           steps=1, cost_usd=0.0, injection_flags=0,
                           tool_calls=[{"capability": "artifact.write_draft", "ok": True}],
                           evidence=['{"saved": "https://example.com/caption-1"}'])


def bad(role, objective, mission_id, job):
    return SimpleNamespace(status="FAILED", final_text="it broke", steps=1, cost_usd=0.0,
                           injection_flags=0, tool_calls=[], evidence=[])


def down(role, objective, mission_id, job):
    return SimpleNamespace(status="FAILED", final_text="connection refused", steps=1,
                           cost_usd=0.0, injection_flags=0, tool_calls=[], evidence=[])


def audit_events(home):
    p = home / "audit" / "chain.jsonl"
    return [json.loads(line)["event"] for line in p.read_text().splitlines()] if p.exists() \
        else []


# ---- the list itself

def test_the_default_list_keeps_todays_behaviour(home):
    rules = A.load(home)["rules"]
    assert all(rules[c]["mode"] == "PRE_APPROVED" for c in A.INTERNAL)
    assert rules["publishing"]["mode"] == "ASK_ME" and rules["minors"]["mode"] == "FORBIDDEN"
    assert W.assign(home, "helper", "draft a caption", OWNER, kind="draft")["status"] == \
        "approved"
    held = W.assign(home, "helper", "post this to Fanvue", OWNER)
    assert held["status"] == "waiting_owner" and "outside effect" in held["manager"]["reason"]


@pytest.mark.parametrize("cid", ["payments", "credentials", "purchases", "deletion",
                                 "installs", "signing", "publishing", "messages", "minors"])
def test_no_setting_pre_approves_an_outside_or_protected_category(home, cid):
    with pytest.raises(PermissionError):
        A.set_rule(home, cid, OWNER, mode="PRE_APPROVED")


def test_a_hand_edited_file_cannot_unlock_a_hard_rule(home):
    p = home / "autonomy" / "policy.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"rules": {"payments": {"mode": "PRE_APPROVED"},
                                       "minors": {"mode": "ASK_ME"}}}))
    rules = A.load(home)["rules"]
    assert rules["payments"]["mode"] == "ASK_ME" and rules["minors"]["mode"] == "FORBIDDEN"


@pytest.mark.parametrize("by", ["process:autopilot", "agent:helper", "jarvis", "model:qwen"])
def test_only_the_owner_sets_the_list(home, by):
    with pytest.raises(PermissionError):
        A.set_rule(home, "draft", by, mode="ASK_ME")


def test_every_change_is_kept_in_history_and_the_audit_chain(home):
    A.set_rule(home, "draft", OWNER, mode="ASK_ME", daily_limit=3)
    pol = A.load(home)
    assert pol["history"][-1]["before"]["mode"] == "PRE_APPROVED"
    assert pol["history"][-1]["after"]["mode"] == "ASK_ME"
    assert "autonomy.set" in audit_events(home)


@pytest.mark.parametrize("objective,kind,cat", [
    ("draft a payment reminder and pay the invoice", "draft", "payments"),
    ("research how to buy ads", "research", "purchases"),
    ("draft then post the caption", "draft", "publishing"),
    ("draft three captions", "draft", "draft"),
    ("write the summary", "review", "review"),
    ("something new", "plan", "other"),
])
def test_the_words_decide_before_the_kind(objective, kind, cat):
    assert A.classify(objective, kind) == cat


# ---- the manager follows the list (policy precedence)

def test_ask_me_holds_pre_approved_work_on_a_card(home):
    A.set_rule(home, "draft", OWNER, mode="ASK_ME")
    t = W.assign(home, "helper", "draft a caption", OWNER, kind="draft")
    assert t["status"] == "waiting_owner" and t["manager"]["reason"].startswith("ask me:")
    assert [x["id"] for x in W.held(home)] == [t["id"]]          # the tablet's work_hold card
    W.owner_decide(home, t["id"], OWNER, True)
    assert W.view(home)["tasks"][0]["state"] == "approved"


def test_forbidden_work_is_refused_with_no_card_and_cannot_be_accepted(home):
    A.set_rule(home, "research", OWNER, mode="FORBIDDEN")
    t = W.assign(home, "helper", "research rivals", OWNER, kind="research")
    st = W._load(home)
    t = next(x for x in st["tasks"] if x["id"] == t["id"])
    assert t["status"] == "refused" and W.held(home) == []
    with pytest.raises(KeyError):
        W.owner_decide(home, t["id"], OWNER, True)
    assert "workstation.refused" in audit_events(home)


def test_forbidding_a_category_withdraws_its_held_cards(home):
    t = W.assign(home, "helper", "post this to Fanvue", OWNER)
    assert W.held(home)
    A.set_rule(home, "publishing", OWNER, mode="FORBIDDEN")
    with pytest.raises(PermissionError):
        W.owner_decide(home, t["id"], OWNER, True)
    W.refresh(home)
    assert W.held(home) == []


def test_minors_are_refused_whatever_the_list_says(home):
    t = W.assign(home, "helper", "draft a caption about a schoolgirl", OWNER, kind="draft")
    st = W._load(home)
    assert next(x for x in st["tasks"] if x["id"] == t["id"])["status"] == "refused"


def test_a_protected_task_still_waits_for_the_owner(home):
    t = W.assign(home, "helper", "pay the designer 50 dollars", OWNER, kind="draft")
    assert t["status"] == "waiting_owner" and t["manager"]["category"] == "payments"


def test_the_daily_limit_falls_back_to_asking(home):
    A.set_rule(home, "draft", OWNER, daily_limit=2)
    got = [W.assign(home, "helper", f"draft caption {i}", OWNER, kind="draft")["status"]
           for i in range(3)]
    assert got == ["approved", "approved", "waiting_owner"]
    assert "today's 2 pre-approved" in W.held(home)[0]["manager"]["reason"]


def test_agent_eligibility(home):
    A.set_rule(home, "draft", OWNER, agents="finance")
    t = W.assign(home, "helper", "draft a caption", OWNER, kind="draft")
    assert t["status"] == "waiting_owner" and "not on your list" in t["manager"]["reason"]
    A.set_rule(home, "draft", OWNER, agents="helper, finance")
    assert W.view(home)["tasks"][0]["state"] == "approved"      # re-reviewed on refresh


def test_the_quality_bar_needs_a_checked_record(home):
    A.set_rule(home, "draft", OWNER, min_quality=80)
    t = W.assign(home, "helper", "draft a caption", OWNER, kind="draft")
    assert t["status"] == "waiting_owner" and "not known yet" in t["manager"]["reason"]
    st = W._load(home)
    helper(st)["stats"].update(delivered=9, failed=1)
    W._save(home, st)
    assert W.view(home)["tasks"][0]["state"] == "approved"


def test_a_pre_approved_task_still_meets_the_gateway():
    """The manager only lets work start: the agent's posts and payments still go through the
    gateway's human gate. The list cannot even be set to pre-approve them."""
    assert A.categories()["publishing"]["modes"] == ["ASK_ME", "FORBIDDEN"]
    assert A.categories()["payments"]["modes"] == ["ASK_ME", "FORBIDDEN"]


# ---- deadlines

def test_a_deadline_that_passes_before_the_work_ran_expires_it_with_no_strike(home):
    t = W.assign(home, "helper", "draft a caption", OWNER, kind="draft", deadline_hours=1)
    assert t["deadline"]
    later = dt.datetime.now(dt.UTC) + dt.timedelta(hours=2)
    st = W.refresh(home, now=later)
    assert next(x for x in st["tasks"] if x["id"] == t["id"])["status"] == "expired"
    assert helper(st).get("strikes", []) == []
    W.extend(home, t["id"], 24, OWNER)
    st = W._load(home)
    assert next(x for x in st["tasks"] if x["id"] == t["id"])["status"] == "approved"


def test_the_list_gives_new_tasks_their_deadline(home):
    A.set_rule(home, "research", OWNER, deadline_hours=48)
    t = W.assign(home, "helper", "research rivals", OWNER, kind="research")
    due = dt.datetime.fromisoformat(t["deadline"])
    assert 47 < (due - dt.datetime.now(dt.UTC)).total_seconds() / 3600 <= 48


# ---- three strikes

def test_strike_one_warns_and_coaches_the_next_task(home):
    seen = []

    def watch(role, objective, mission_id, job):
        seen.append(objective)
        return ok(role, objective, mission_id, job)
    W.assign(home, "helper", "draft a caption", OWNER, kind="draft")
    W.run_shift(home, runner=bad)
    st = W._load(home)
    assert len(W.active_strikes(helper(st))) == 1
    assert any(e["kind"] == "strike" and "warning" in e["text"] for e in st["events"])
    W.assign(home, "helper", "draft another caption", OWNER, kind="draft")
    W.run_shift(home, runner=watch)
    assert seen and seen[0].startswith("Your last task did not pass")


def test_strike_two_puts_it_on_probation(home):
    for i in range(2):
        W.assign(home, "helper", f"draft caption {i}", OWNER, kind="draft")
        W.run_shift(home, runner=bad, max_tasks=3)
    t = W.assign(home, "helper", "draft a third caption", OWNER, kind="draft")
    assert t["status"] == "waiting_owner" and "probation" in t["manager"]["reason"]


def test_strike_three_retires_it_and_a_successor_takes_over(home):
    for i in range(3):
        t = W.assign(home, "helper", f"draft caption {i}", OWNER, kind="draft")
        if t["status"] == "waiting_owner":
            W.owner_decide(home, t["id"], OWNER, True)
        W.run_shift(home, runner=bad, max_tasks=5)      # its retries too: no extra strike
    st = W._load(home)
    assert st["graveyard"][-1]["id"] == "helper:1"
    assert st["graveyard"][-1]["cause"].startswith("three strikes")
    heir = helper(st)
    assert heir["id"] == "helper:2" and W.active_strikes(heir) == []
    assert "workstation.strike" in audit_events(home)


def test_an_outside_blocker_is_never_a_strike(home):
    for i in range(3):
        W.assign(home, "helper", f"draft caption {i}", OWNER, kind="draft")
        W.run_shift(home, runner=down)
    st = W._load(home)
    assert helper(st)["id"] == "helper:1" and W.active_strikes(helper(st)) == []


def test_strikes_older_than_the_window_do_not_count(home):
    st = W._load(home)
    old = (dt.datetime.now(dt.UTC) - dt.timedelta(days=W.STRIKE_DAYS + 1)).isoformat()
    helper(st)["strikes"] = [{"at": old, "task": "x", "why": "old"}] * 2
    W._save(home, st)
    t = W.assign(home, "helper", "draft a caption", OWNER, kind="draft")
    assert t["status"] == "approved"


# ---- the owner's console and recovery

def test_suspend_holds_its_work_and_restore_clears_strikes(home):
    W.assign(home, "helper", "draft a caption", OWNER, kind="draft")
    W.run_shift(home, runner=bad)
    W.assign(home, "helper", "draft again", OWNER, kind="draft")
    W.suspend(home, "helper", OWNER, "leaked a secret in a draft")
    v = W.view(home)
    assert all(t["state"] != "approved" for t in v["tasks"])
    assert "suspended by the owner" in v["tasks"][-1]["manager"]["reason"]
    W.restore(home, "helper", OWNER)
    v = W.view(home)
    w = next(x for x in v["workers"] if x["role"] == "helper")
    assert w["strikes"] == [] and not w["suspended"]
    assert any(t["state"] == "approved" for t in v["tasks"])


def test_replace_retires_now_and_the_heir_inherits(home):
    W.assign(home, "helper", "draft a caption", OWNER, kind="draft")
    heir = W.replace(home, "helper", OWNER, "fresh start")
    assert heir["id"] == "helper:2" and heir["inherited"]["tasks"] == 1
    assert W._load(home)["graveyard"][-1]["cause"] == "replaced by the owner: fresh start"


@pytest.mark.parametrize("fn,args", [(W.suspend, ("helper",)), (W.restore, ("helper",)),
                                      (W.replace, ("helper",))])
def test_only_the_owner_runs_the_console(home, fn, args):
    with pytest.raises(PermissionError):
        fn(home, *args, "process:autopilot")
    with pytest.raises(PermissionError):
        W.extend(home, "wt_x", 5, "agent:helper")


# ---- rewards come from checked work only

def test_the_record_rewards_checked_work_and_not_a_claim(home):
    from bau.jobs import JobStore
    store = JobStore(home)
    claim = store.create("m1", "draft", "folder:helper", ["s"])
    claim.status, claim.verification = "COMPLETED", "UNCHECKED"   # "I did it", unchecked
    store.checkpoint(claim)
    rec = next(w for w in W.view(home)["workers"] if w["role"] == "helper")["record"]
    assert rec["xp"] == 0 and rec["reliability"] is None
    W.assign(home, "helper", "draft a caption", OWNER, kind="draft")
    W.run_shift(home, runner=ok)
    rec = next(w for w in W.view(home)["workers"] if w["role"] == "helper")["record"]
    assert rec["xp"] == 10 and rec["reliability"] == 100 and rec["reputation"] == 100


# ---- the tablet: the page edits the list and runs the console behind Jarvis's key

def test_the_tablet_reads_and_sets_the_list_behind_the_key(home):
    from bau.assistant import Assistant, Voice
    from bau.ui.jarvis_server import serve
    a = Assistant(home, None, {}, OWNER, AuditLog(home / "audit" / "chain.jsonl", key=b""))
    srv, _ = serve(a, Voice(home), 0, key="k123")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"

    def call(path, body=None, key="k123"):
        data = None if body is None else json.dumps(body).encode()
        h = {"X-Jarvis-Key": key, "Content-Type": "application/json"}
        try:
            with urllib.request.urlopen(urllib.request.Request(url + path, data, h)) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, {}
    try:
        assert call("/api/autonomy", key="nope")[0] == 403
        assert call("/api/autonomy", {"category": "draft", "mode": "ASK_ME"}, "nope")[0] == 403
        code, v = call("/api/autonomy")
        assert code == 200 and {r["id"] for r in v["rows"]} >= {"draft", "payments", "minors"}
        code, v = call("/api/autonomy", {"category": "draft", "mode": "ASK_ME",
                                         "daily_limit": 4})
        assert code == 200 and v["rule"] == {**v["rule"], "mode": "ASK_ME", "daily_limit": 4}
        code, v = call("/api/autonomy", {"category": "payments", "mode": "PRE_APPROVED"})
        assert "hard rule" in v["error"]
        code, v = call("/api/workstation/admin", {"action": "suspend", "role": "helper",
                                                  "why": "test"})
        assert v["done"] == "suspend"
        assert A.load(home)["history"][-1]["by"] == OWNER
    finally:
        srv.shutdown()


def test_the_page_edits_with_text_only():
    from pathlib import Path
    page = (Path(__file__).resolve().parents[1] / "src" / "bau" / "ui" /
            "workstation.html").read_text()
    assert 'apiJson("/api/autonomy"' in page and "/api/workstation/admin" in page
    assert "innerHTML" not in page
