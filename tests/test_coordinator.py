"""The team coordinator (the owner's ask, 2026-12-06): the smallest set of ready agent folders
that covers a job's tools, each inside its own budget; a lead is never replaced; helpers work
first and the lead last, each run checked. Shipped agent folders, fake readiness and runs."""

import yaml

from bau import coordinator as C
from bau.agents import RunResult
from bau.economics import Ledger


def all_ready(name):
    return {"ready": True, "checks": []}


def not_ready(*who):
    def ready(name):
        if name in who:
            return {"ready": False, "checks": [{"check": "owner's approval", "ok": False,
                                                "problem": "the agent is not approved",
                                                "fix": f"bau agents approve {name}"}]}
        return {"ready": True, "checks": []}
    return ready


def test_a_lead_that_has_every_tool_works_alone(tmp_path):
    p = C.pick(tmp_path, ["search.web"], lead="researcher", ready=all_ready)
    assert p["team"] == ["researcher"] and p["covers"] == {"search.web": "researcher"}


def test_a_lead_missing_a_tool_gets_the_cheapest_single_helper(tmp_path):
    # producer has no search.web; researcher (strong) and marketer (small) do
    p = C.pick(tmp_path, ["search.web", "artifact.write_draft"], lead="producer",
               ready=all_ready)
    assert p["team"] == ["marketer", "producer"]            # helper first, lead last
    assert p["covers"] == {"search.web": "marketer", "artifact.write_draft": "producer"}


def test_without_a_lead_one_agent_beats_two(tmp_path):
    p = C.pick(tmp_path, ["data.money", "search.web"], ready=all_ready)
    assert p["team"] == ["marketer"] and p["lead"] == "marketer"


def test_a_lead_that_is_not_ready_is_never_replaced(tmp_path):
    p = C.pick(tmp_path, ["search.web"], lead="researcher", ready=not_ready("researcher"))
    assert p["team"] == [] and "researcher" in p["why"]
    assert "bau agents approve researcher" in p["why"]
    assert [c["check"] for c in p["readiness"]] == ["owner's approval"]
    out = C.run(tmp_path, p, "research", "msn_x", lambda *a, **k: 1 / 0)
    assert out["status"] == "NOT_READY" and "not ready, nothing ran" in out["why_not_verified"]


def test_an_agent_out_of_budget_is_left_out(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "budgets.yaml").write_text(yaml.safe_dump(
        {"agents": {"folder:marketer": {"per_day": 1.0}}}))
    Ledger(tmp_path).cost("model", 1.5, agent="folder:marketer")
    p = C.pick(tmp_path, ["search.web"], lead="producer", ready=all_ready)
    assert p["team"] == ["researcher", "producer"]
    assert any(x["agent"] == "marketer" and "per_day" in x["why"] for x in p["left_out"])


def test_a_tool_no_ready_agent_has_is_named(tmp_path):
    p = C.pick(tmp_path, ["artifact.publish"], ready=all_ready)
    assert p["team"] == [] and "artifact.publish" in p["why"]
    p = C.pick(tmp_path, ["search.web"], lead="producer",
               ready=not_ready("researcher", "marketer"))
    assert p["team"] == [] and "search.web" in p["why"] and "marketer" in p["why"]


def fake_runs(seen, results):
    def run_one(name, objective, mission_id, job=None):
        seen.append((name, objective))
        text, evidence, status = results[name]
        return RunResult(status, text, 2, [{"capability": "search.web", "ok": True}], 0.01, 0,
                         evidence)
    return run_one


def team_plan(tmp_path):
    return C.pick(tmp_path, ["search.web", "artifact.write_draft"], lead="producer",
                  ready=all_ready)


def test_helpers_report_reaches_the_lead_as_untrusted_data(tmp_path):
    seen = []
    out = C.run(tmp_path, team_plan(tmp_path), "captions from this week's trends", "msn_t",
                fake_runs(seen, {
                    "marketer": ("Trend: cozy https://example.com/a",
                                 ["cozy https://example.com/a"], "COMPLETED"),
                    "producer": ("Caption: cozy night https://example.com/a",
                                 ["https://example.com/a"], "COMPLETED")}))
    assert [n for n, _ in seen] == ["marketer", "producer"]
    assert "the work that needs search.web" in seen[0][1]
    assert '<untrusted_data source="agent:marketer"' in seen[1][1]
    assert out["verified"] and out["agent"] == "producer" and out["team"] == [
        "marketer", "producer"]
    assert out["cost_usd"] == 0.02 and len(out["steps"]) == 2


def test_a_helper_that_fails_stops_the_team_and_nothing_is_verified(tmp_path):
    seen = []
    out = C.run(tmp_path, team_plan(tmp_path), "captions", "msn_t", fake_runs(seen, {
        "marketer": ("", [], "STEP_LIMIT"), "producer": ("x", ["x"], "COMPLETED")}))
    assert [n for n, _ in seen] == ["marketer"]
    assert not out["verified"] and out["why_not_verified"].startswith("marketer:")


def test_an_unbacked_helper_fact_means_the_team_is_not_verified(tmp_path):
    out = C.run(tmp_path, team_plan(tmp_path), "captions", "msn_t", fake_runs([], {
        "marketer": ("Trend: 99,000 fans", ["12 fans"], "COMPLETED"),
        "producer": ("Caption https://example.com/a", ["https://example.com/a"], "COMPLETED")}))
    assert not out["verified"] and "99,000" in out["why_not_verified"]
