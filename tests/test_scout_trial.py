"""`bau scout test`: a scouted project's own tests, run in the sandbox on the owner's signature."""

import datetime as dt
from types import SimpleNamespace

import pytest

from bau import autopilot as A
from bau.audit import AuditLog
from bau.scout import Scout, trial
from bau.security.permissions import Approval

COMMIT = "a" * 40
PASS = {"returncode": 0, "stdout": "BAU-TESTS-START\n12 passed, 1 skipped in 0.4s\n",
        "stderr": ""}


class Keys:
    """Stands in for ssh-keygen: only what the owner's key signed verifies."""
    def verify(self, a, capability, now=None):
        return a.sig == "owner" and a.capability == capability


def signed(request_id=f"good/tool@{COMMIT}", sig="owner", capability=trial.CAPABILITY):
    now = dt.datetime.now(dt.UTC).isoformat()
    return Approval(request_id, capability, "bau", "human:owner", now, now, {}, sig)


@pytest.fixture
def sc(tmp_path):
    s = Scout(home=tmp_path, source=SimpleNamespace(), actor="human:owner",
              audit=AuditLog(tmp_path / "audit" / "chain.jsonl"))
    src = trial.quarantine(tmp_path, "good/tool")
    (src / "tests").mkdir(parents=True)
    (src / "pyproject.toml").write_text(
        '[build-system]\nrequires = ["hatchling"]\n[project]\nname = "tool"\n'
        'dependencies = ["PyYAML>=6; python_version > \'3.8\'", "evil @ https://x.example/a.zip"]\n'
        '[project.optional-dependencies]\ntest = ["pytest-mock"]\ngpu = ["torch"]\n')
    s._save({"good/tool": {
        "id": "good/tool", "full_name": "good/tool", "keywords": [], "queries": [],
        "origin": "search",
        "claimed": {"description": "reads documents", "readme": None, "topics": []},
        "metadata": {"size_kb": 9, "pushed_at": None, "archived": False, "stars": 5,
                     "language": "Python"},
        "license": {"detected": "MIT", "status": "COMMERCIAL_OK"},
        "security": {"status": "ELIGIBLE_FOR_SANDBOX"},
        "validation": {"status": "not tested"}, "inspected": {"commit": COMMIT}}})
    return s


def go(sc, result, approval=None, seen=None):
    def box(repo, cmd, state, approved, workspace):
        if seen is not None:
            seen.append((repo, state, (workspace / "requirements.txt").read_text()))
        return result
    return trial.run(sc, "good/tool", approval or signed(), Keys(),
                     get=lambda reqs, dest: None, box=box)


def test_a_pass_is_recorded_and_goes_to_the_vote_and_the_owners_card(sc):
    seen = []
    out = go(sc, PASS, seen=seen)
    assert out["status"] == "passed" and out["passed"] == 12 and out["commit"] == COMMIT
    assert sc.candidates()["good/tool"]["validation"]["status"] == "passed"
    from bau.catalog import Catalog
    assert Catalog(sc.home).show("good/tool")["state"] == "TESTED"
    needs = seen[0][2].split("\n")
    assert "pytest-mock" in needs and "hatchling" in needs and "torch" not in needs
    assert not any("x.example" in n for n in needs) and "evil" in out["left_out"][0]
    [t] = A._load(sc.home)["tasks"]
    assert t["kind"] == "add_tool" and t["detail"]["tested"] is True
    from bau import autopilot_jobs as J
    from bau import upgrades
    A.run(sc.home, J.handlers(sc.home, sc), max_steps=3)
    assert "good/tool" in str(upgrades.all_(sc.home)) and "12 of its own" in str(
        upgrades.all_(sc.home))


@pytest.mark.parametrize("bad", [
    None, signed(sig="someone else"), signed(request_id="good/tool@" + "b" * 40),
    signed(request_id=f"other/tool@{COMMIT}"), signed(capability="move.money")])
def test_nothing_runs_without_the_owners_signature_of_exactly_this_version(sc, bad):
    ran = []
    with pytest.raises(PermissionError):
        trial.run(sc, "good/tool", bad, Keys(), get=lambda *a: ran.append(a),
                  box=lambda *a, **k: ran.append(a))
    assert not ran and sc.candidates()["good/tool"]["validation"]["status"] == "not tested"


@pytest.mark.parametrize("result,status", [
    ({"returncode": 1, "stdout": "2 failed, 9 passed in 1s", "stderr": ""}, "failed"),
    ({"returncode": 1, "stdout": "Temporary failure in name resolution\n2 failed, 9 passed",
      "stderr": ""}, "incomplete"),
    ({"returncode": 0, "stdout": "no tests ran in 0.01s", "stderr": ""}, "incomplete"),
    ({"returncode": 137, "stdout": "9 passed", "stderr": "Killed"}, "incomplete")])
def test_only_a_clean_run_counts_as_passed(sc, result, status):
    assert go(sc, result)["status"] == status
    assert A._load(sc.home)["tasks"] == []


@pytest.mark.parametrize("field,value", [
    ("security", {"status": "QUARANTINE_FOR_REVIEW"}),
    ("security", {"status": "REJECT_OR_HUMAN_REVIEW"}),
    ("license", {"detected": "AGPL-3.0", "status": "COPYLEFT_REVIEW"})])
def test_what_the_scan_did_not_clear_is_never_tested(sc, field, value):
    store = sc.candidates()
    store["good/tool"][field] = value
    sc._save(store)
    with pytest.raises(ValueError, match="Sentinel|licence"):
        go(sc, PASS)


def test_only_ready_made_packages_are_downloaded(tmp_path):
    seen = {}

    def call(argv, **k):
        seen.update(argv=argv, env=k["env"])
        return SimpleNamespace(returncode=1, stderr="ERROR: No matching distribution for x")
    with pytest.raises(ValueError, match="No matching distribution"):
        trial.fetch(["x"], tmp_path / "w", call)
    assert "--only-binary=:all:" in seen["argv"] and seen["argv"][-2:] == ["--", "x"]
    assert not any("KEY" in k or "TOKEN" in k for k in seen["env"])


def test_an_agent_can_open_a_page_and_may_then_only_read(tmp_path, monkeypatch):
    from bau import web
    from bau.gateway import CallRequest, GatewayDenied
    from bau.runtime import PAGE_CHARS, build_gateway
    monkeypatch.setattr(web, "read", lambda url, why, actor: {
        "url": url, "title": "t", "text": "x" * 20000, "truncated": False})
    gw = build_gateway(tmp_path)
    page = gw.invoke(CallRequest("agent:r", "browser.read_page",
                                 {"url": "https://a.example", "why": "price"}))
    assert len(page["text"]) == PAGE_CHARS and page["truncated"]
    assert gw.brings_outside_content("browser.read_page")
    with pytest.raises(GatewayDenied, match="untrusted_read"):
        gw.invoke(CallRequest("agent:r", "artifact.write_draft",
                              {"name": "a", "content": "b"}, tainted=True))


class Steps:
    """A model that answers with these replies in turn, and remembers what it was shown."""
    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def complete(self, system, messages, tools=None, max_tokens=0):
        from bau.models.providers import ModelResponse, ToolCall
        self.seen.append(([t.name for t in tools or []], str(messages[-1]["content"])))
        r = self.replies.pop(0)
        calls = [ToolCall("1", r[0], r[1])] if isinstance(r, tuple) else []
        return ModelResponse(text="" if calls else r, tool_calls=calls, stop_reason="end",
                             model="m", tokens_in=1, tokens_out=1, raw_assistant=None)

    def tool_result_message(self, results):
        return {"role": "user", "content": str([t for _, t, _ in results])}


def _researcher(tmp_path, monkeypatch, model):
    from bau import agentfolders as AF
    from bau import web
    monkeypatch.setattr(web, "search", lambda q, why, **k: {"results": [
        {"url": "https://a.example/p"}]})
    return AF._run_once(AF.load("researcher", tmp_path), "Find one fact.", tmp_path,
                        AuditLog(tmp_path / "audit" / "chain.jsonl"),
                        (model, {"model_id": "m"}), "", None)


def test_a_plan_handed_in_before_any_work_is_sent_back_once(tmp_path, monkeypatch):
    skill = ("inspect__skill", {"name": "cite-sources"})
    m = Steps(skill, "1. The exact question ...", ("search__web", {"query": "x", "why": "y"}),
              "Found: https://a.example/p")
    res = _researcher(tmp_path, monkeypatch, m)
    assert res.status == "COMPLETED" and res.final_text == "Found: https://a.example/p"
    assert "not done" in m.seen[2][1]
    offered = m.seen[-1][0]                     # after the web: only what may still run
    assert not any("write_draft" in t for t in offered) and any("search" in t for t in offered)
    assert any("write_draft" in t for t in m.seen[0][0])
    again = Steps(skill, "a plan", "still a plan")
    assert _researcher(tmp_path, monkeypatch, again).final_text == "still a plan"


def test_a_local_model_that_wrote_a_broken_tool_call_is_asked_again(monkeypatch):
    import urllib.error

    from bau.models.providers import LocalHTTPProvider
    p, codes = LocalHTTPProvider(), [500]

    def post(path, body):
        if codes:
            raise urllib.error.HTTPError("u", codes.pop(), "x", {}, None)
        return {"choices": [{"message": {"content": "ok"}}]}
    monkeypatch.setattr(p, "_post", post)
    assert p.complete("s", []).text == "ok"
    codes[:] = [500, 500]
    with pytest.raises(urllib.error.HTTPError):
        p.complete("s", [])


def test_a_tool_call_typed_as_text_is_sent_back_once(tmp_path, monkeypatch):
    m = Steps('{"name": "search__web", "arguments": {}}', "Nothing found.")
    assert _researcher(tmp_path, monkeypatch, m).final_text == "Nothing found."
    assert "typed as text" in m.seen[1][1]
