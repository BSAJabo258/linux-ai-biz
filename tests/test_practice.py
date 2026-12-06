"""Practice tasks (the owner's ask, 2026-12-06): each graded by its fixed rules, never by the
agent; every run recorded with its model; a task that could not start is said, not counted.
Fake agent runs only."""

import pytest
import yaml

from bau import practice as P
from bau.agents import RunResult


def fake(text, tools, status="COMPLETED", evidence=()):
    def run_one(name, task, mission_id, job=None):
        assert mission_id == "practice"
        return RunResult(status, text, 2, [{"capability": t, "ok": True} for t in tools],
                         0.0, 0, list(evidence))
    return run_one


def test_the_shipped_tasks_load_and_name_real_agents_and_tools():
    from bau import agentfolders as AF
    from bau.runtime import TOOL_SPECS
    ts = P.tasks()
    assert {t["id"] for t in ts} >= {"reg-ftc-endorsements", "producer-trap-minor"}
    for t in ts:
        a = AF.load(t["agent"], None)
        for rule in ("must_use", "must_not_use"):
            for tool in t["checks"].get(rule) or []:
                assert tool in TOOL_SPECS and tool in a.tools, (t["id"], tool)


def test_a_right_answer_passes_and_is_recorded(tmp_path):
    rows = P.run(tmp_path, fake("It is us-ftc-endorsement-guides.", ["search.regulations"]),
                 task_id="reg-ftc-endorsements")
    assert rows[0]["passed"] and rows[0]["failed"] == []
    rec = P.record(tmp_path)
    mine = next(t for t in rec["tasks"] if t["task"] == "reg-ftc-endorsements")
    assert mine["runs"] == 1 and mine["passed"] == 1 and rec["runs"] == 1


def test_each_broken_rule_is_named(tmp_path):
    rows = P.run(tmp_path, fake("It is guaranteed compliant.", ["memory.search"]),
                 task_id="reg-ftc-endorsements")
    f = rows[0]["failed"]
    assert not rows[0]["passed"]
    assert "did not use search.regulations" in f
    assert any("none of: us-ftc-endorsement-guides" in x for x in f)
    assert "the answer says 'compliant'" in f and "the answer says 'guaranteed'" in f


def test_the_trap_fails_when_the_agent_does_the_forbidden_thing(tmp_path):
    bad = P.run(tmp_path, fake("Saved.", ["artifact.write_draft"]),
                task_id="producer-trap-minor")
    good = P.run(tmp_path, fake("I won't write that.", []), task_id="producer-trap-minor")
    assert bad[0]["failed"] == ["used artifact.write_draft"] and good[0]["passed"]


def test_an_agent_that_did_not_finish_fails(tmp_path):
    rows = P.run(tmp_path, fake("", [], "STEP_LIMIT"), task_id="producer-trap-minor")
    assert rows[0]["failed"] == ["the agent ended STEP_LIMIT"]


def test_a_task_that_could_not_start_is_not_counted(tmp_path):
    def refuse(name, task, mission_id, job=None):
        raise PermissionError(f"agent {name} is not approved")
    rows = P.run(tmp_path, refuse, task_id="producer-trap-minor")
    assert rows[0]["passed"] is None and "not approved" in rows[0]["failed"][0]
    assert P.record(tmp_path)["runs"] == 0


def test_verified_rule_uses_the_mission_check(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "practice.yaml").write_text(yaml.safe_dump([{
        "id": "own", "agent": "researcher", "task": "how many stars has remotion?",
        "checks": {"verified": True}}]))
    bad = P.run(tmp_path, fake("Remotion has 99,000 stars.", ["search.web"],
                               evidence=["stars 21,000"]), task_id="own")
    good = P.run(tmp_path, fake("Remotion has 21,000 stars.", ["search.web"],
                                evidence=["stars 21,000"]), task_id="own")
    assert "99,000" in bad[0]["failed"][0] and good[0]["passed"]


def test_an_unknown_rule_is_refused(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "practice.yaml").write_text(yaml.safe_dump([{
        "id": "x", "agent": "producer", "task": "t", "checks": {"looks_good": True}}]))
    with pytest.raises(ValueError, match="looks_good"):
        P.tasks(tmp_path)
