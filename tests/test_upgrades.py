"""The Upgrade Center (docs/UPGRADES.md): Jarvis proposes with a full presentation, the owner
decides each stage on a card, an approval is bound to exactly what he read, and nothing moves
on without a recorded result."""

from __future__ import annotations

import datetime as dt
import json

import pytest

from bau import upgrades as U
from bau.audit import AuditLog

OWNER = "human:owner"


def full(kind="tool", **over):
    f = {k: f"{label} for the test" for k, label in U.required(kind)}
    f.update(kind=kind, source_url="https://github.com/example/graph", licence="MIT",
             title="Graph Intelligence Upgrade")
    f.update(over)
    return f


def new(home, kind="tool", **over):
    return U.propose(home, full(kind, **over), "jarvis")


def approve(home, p):
    return U.decide(home, p["id"], "approve", OWNER, p["fingerprint"])


def events(home):
    p = home / "audit" / "chain.jsonl"
    return [json.loads(x)["event"] for x in p.read_text().splitlines()]


# ---- the presentation

def test_a_complete_proposal_has_no_problems_and_shows_every_field(tmp_path):
    p = new(tmp_path)
    assert p["problems"] == [] and p["status"] == "proposed"
    text = U.presentation(p)
    for _k, label in U.FIELDS:
        assert label in text
    assert "Approve grants one stage only: install" in text


@pytest.mark.parametrize("kind,extra", [("model", U.MODEL_FIELDS),
                                        ("quantization", U.MODEL_FIELDS),
                                        ("facility", U.FACILITY_FIELDS)])
def test_models_and_facilities_must_say_more(tmp_path, kind, extra):
    f = {k: v for k, v in full(kind).items() if k not in dict(extra)}
    p = U.propose(tmp_path, f, "jarvis")
    assert len(p["problems"]) == len(extra)
    with pytest.raises(PermissionError):
        approve(tmp_path, p)


def test_an_incomplete_proposal_cannot_be_approved_and_its_card_has_no_approve(tmp_path):
    p = U.propose(tmp_path, {"kind": "tool", "title": "half a plan"}, "jarvis")
    assert p["problems"]
    assert "approve" not in [o[0] for o in U.card_form(p)["fields"][0]["options"]]
    with pytest.raises(PermissionError, match="not complete"):
        approve(tmp_path, p)


@pytest.mark.parametrize("over,why", [({"licence": "BUSL-1.1"}, "licence"),
                                      ({"source_url": "http://x.example/r"}, "https")])
def test_licence_and_source_are_checked(tmp_path, over, why):
    assert any(why in x for x in new(tmp_path, **over)["problems"])


# ---- who decides, and on what

@pytest.mark.parametrize("by", ["jarvis", "process:autopilot", "agent:researcher", "model:x"])
def test_only_the_owner_decides(tmp_path, by):
    p = new(tmp_path)
    with pytest.raises(PermissionError):
        U.decide(tmp_path, p["id"], "approve", by, p["fingerprint"])


def test_an_approval_is_bound_to_what_the_owner_read(tmp_path):
    p = new(tmp_path)
    old = p["fingerprint"]
    U.propose(tmp_path, {"benefits": "faster search, measured"}, "jarvis", p["id"])
    with pytest.raises(PermissionError, match="changed"):
        U.decide(tmp_path, p["id"], "approve", OWNER, old)


def test_a_material_change_voids_the_approval(tmp_path):
    p = approve(tmp_path, new(tmp_path))
    assert U.authorized(tmp_path, p["id"], "install")
    p = U.propose(tmp_path, {"dependencies": "now also needs neo4j"}, "jarvis", p["id"])
    assert p["status"] == "proposed" and not U.authorized(tmp_path, p["id"], "install")
    assert p["history"][-1]["voided"] == ["install"]


# ---- stages: one approval, one stage

def test_each_stage_needs_its_own_approval_and_a_result(tmp_path):
    p = approve(tmp_path, new(tmp_path))
    pid = p["id"]
    assert U.authorized(tmp_path, pid, "install")
    assert not U.authorized(tmp_path, pid, "integrate")
    assert not U.authorized(tmp_path, pid, "activate")
    with pytest.raises(PermissionError):
        U.record(tmp_path, pid, "integrate", True, "tests passed", "process:installer")
    p = U.record(tmp_path, pid, "install", True, "installed in staging, 12 tests passed",
                 "process:installer")
    assert p["status"] == "installed" and not U.authorized(tmp_path, pid, "install")
    with pytest.raises(PermissionError):           # used: the same approval does not run twice
        U.record(tmp_path, pid, "install", True, "again", "process:installer")
    p = approve(tmp_path, p)
    assert p["status"] == "integrate_approved"
    p = U.record(tmp_path, pid, "integrate", True, "pytest: 40 passed", "process:installer")
    p = approve(tmp_path, p)
    p = U.record(tmp_path, pid, "activate", True, "live for an hour, search answers",
                 "process:installer")
    assert p["status"] == "active"
    assert [a["stage"] for a in p["approvals"]] == ["install", "integrate", "activate"]


def test_a_result_needs_evidence(tmp_path):
    p = approve(tmp_path, new(tmp_path))
    with pytest.raises(ValueError):
        U.record(tmp_path, p["id"], "install", True, "  ", "process:installer")


def test_a_failed_stage_stops_with_its_rollback_and_can_be_switched_off(tmp_path):
    p = approve(tmp_path, new(tmp_path, rollback="pip uninstall graph; restore backup"))
    p = U.record(tmp_path, p["id"], "install", False, "3 tests failed", "process:installer")
    assert p["status"] == "failed" and "restore backup" in p["history"][-1]["note"]
    assert "Roll back: pip uninstall graph" in U.presentation(p)
    assert p in U.waiting(tmp_path)
    p = U.decide(tmp_path, p["id"], "disable", OWNER, p["fingerprint"])
    assert p["status"] == "disabled" and p not in U.waiting(tmp_path)


# ---- the four answers

def test_reject_ends_it(tmp_path):
    p = new(tmp_path)
    p = U.decide(tmp_path, p["id"], "reject", OWNER, p["fingerprint"])
    assert p["status"] == "rejected"
    with pytest.raises(ValueError):
        U.propose(tmp_path, {"title": "try again"}, "jarvis", p["id"])


def test_request_changes_needs_a_note_and_a_revision_asks_again(tmp_path):
    p = new(tmp_path)
    with pytest.raises(ValueError):
        U.decide(tmp_path, p["id"], "changes", OWNER, p["fingerprint"], "-")
    p = U.decide(tmp_path, p["id"], "changes", OWNER, p["fingerprint"], "use less memory")
    assert p["status"] == "changes_requested" and p not in U.waiting(tmp_path)
    p = U.propose(tmp_path, {"resources": "2 GB RAM, no graphics card"}, "jarvis", p["id"])
    assert p["status"] == "proposed" and p in U.waiting(tmp_path)


def test_defer_waits_a_week(tmp_path):
    p = new(tmp_path)
    p = U.decide(tmp_path, p["id"], "defer", OWNER, p["fingerprint"])
    assert p["status"] == "deferred" and U.waiting(tmp_path) == []
    p["deferred_until"] = (dt.datetime.now(dt.UTC) - dt.timedelta(seconds=1)).isoformat()
    U._save(tmp_path, p)
    assert [x["id"] for x in U.waiting(tmp_path)] == [p["id"]]


def test_no_answer_means_nothing_is_allowed(tmp_path):
    p = new(tmp_path)
    assert not any(U.authorized(tmp_path, p["id"], s) for s in U.STAGES)


# ---- the record is tamper-evident

def test_every_step_is_in_the_hash_linked_audit_chain(tmp_path):
    p = approve(tmp_path, new(tmp_path))
    U.record(tmp_path, p["id"], "install", True, "ok", "process:installer")
    got = events(tmp_path)
    assert got[:3] == ["upgrade.proposed", "upgrade.decided", "upgrade.result"]
    assert AuditLog(tmp_path / "audit" / "chain.jsonl").verify()[0]
    lines = (tmp_path / "audit" / "chain.jsonl").read_text().splitlines()
    lines[1] = lines[1].replace('"approve"', '"reject"')         # someone edits history
    (tmp_path / "audit" / "chain.jsonl").write_text("\n".join(lines) + "\n")
    assert not AuditLog(tmp_path / "audit" / "chain.jsonl").verify()[0]


# ---- Jarvis, the card and the autopilot

def _assistant(home):
    from bau import agentfolders as AF
    from bau.assistant import Assistant
    for name in AF.names(home):
        AF.approve(name, OWNER, home)
    return Assistant(home, None, {}, OWNER, AuditLog(home / "audit" / "chain.jsonl", key=b""))


def test_jarvis_proposes_but_has_no_tool_to_decide(tmp_path):
    a = _assistant(tmp_path)
    assert "propose_upgrade" in a.tools and "upgrade_decide" not in a.tools
    out = a.tools["propose_upgrade"].fn(fields=full())
    assert out["missing"] == [] and U.load(tmp_path, out["proposal"])["proposed_by"] == "jarvis"


def test_the_card_answers_exactly_the_proposal_it_shows(tmp_path):
    a = _assistant(tmp_path)
    p = new(tmp_path)
    card = next(c for c in a._setup_waiting() if c["tool"] == "upgrade_decide")
    assert card["voice"] is False and "Graph Intelligence Upgrade" in card["summary"]
    with pytest.raises(PermissionError):
        a.confirm(card["id"], True, "jarvis", {"decision": "approve", "note": "-"})
    out = a.confirm(card["id"], True, OWNER, {"decision": "approve", "note": "-"})
    assert out.get("error") is None
    assert U.load(tmp_path, p["id"])["status"] == "install_approved"
    assert not any(c["tool"] == "upgrade_decide" for c in a._setup_waiting())


def test_a_revised_proposal_replaces_its_card(tmp_path):
    a = _assistant(tmp_path)
    p = new(tmp_path)
    first = next(c for c in a._setup_waiting() if c["tool"] == "upgrade_decide")
    U.propose(tmp_path, {"cost": "free"}, "jarvis", p["id"])
    cards = [c for c in a._setup_waiting() if c["tool"] == "upgrade_decide"]
    assert len(cards) == 1 and cards[0]["id"] != first["id"]
    out = a.confirm(first["id"], True, OWNER, {"decision": "approve", "note": "-"})
    assert "error" in out


def test_the_briefing_says_what_waits(tmp_path):
    a = _assistant(tmp_path)
    new(tmp_path)
    assert a.facts()["upgrades"]["waiting_for_you"] == ["Graph Intelligence Upgrade"]


def test_an_autopilot_find_becomes_one_proposal(tmp_path):
    from bau import autopilot as A
    from bau import autopilot_jobs as J
    detail = {"repo": "good/video", "tested": True, "security": "clean", "licence": "MIT",
              "commit": "a" * 40}
    A.add(tmp_path, "add_tool", "local video generation", detail)
    A.run(tmp_path, J.handlers(tmp_path), max_steps=1)
    ups = U.all_(tmp_path)
    assert len(ups) == 1 and ups[0]["proposed_by"] == "process:autopilot"
    assert ups[0]["presentation"]["source_url"] == "https://github.com/good/video"
    assert ups[0]["problems"]                         # Jarvis must complete it first
    U.propose(tmp_path, {"kind": "tool"}, "process:autopilot", origin=ups[0]["origin"])
    assert len(U.all_(tmp_path)) == 1
