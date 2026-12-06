"""Jarvis's self-modification lab: propose in private, test in a copy, only the owner applies.

Written before the code it tests. The point is the boundary: the repository is untouched
by every model-callable tool, and the live service is untouched even after the owner applies.
"""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from bau.assistant import Assistant
from bau.audit import AuditLog
from bau.selfmod import SelfLab, SelfModError

needs_bwrap = pytest.mark.skipif(not shutil.which("bwrap"), reason="no bubblewrap here")


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    (root / "src" / "bau").mkdir(parents=True)
    (root / "src" / "bau" / "__init__.py").write_text("")
    (root / "tests").mkdir()
    (root / "docs").mkdir()
    (root / "src" / "bau" / "thing.py").write_text("VALUE = 1\n")
    (root / "tests" / "test_thing.py").write_text("from bau.thing import VALUE\n\n"
                                                  "def test_value():\n    assert VALUE == 1\n")
    (root / "docs" / "HOW.md").write_text("# How\n")
    (root / "pyproject.toml").write_text("[tool.pytest.ini_options]\npythonpath = ['src']\n")
    return root


def ok(work, cmd, timeout):
    return subprocess.CompletedProcess(cmd, 0, "1 passed\n", "")


def bad(work, cmd, timeout):
    return subprocess.CompletedProcess(cmd, 1, "1 failed\n", "")


def lab(repo, home, runner=ok):
    return SelfLab(root=repo, home=home, audit=AuditLog(home / "audit" / "chain.jsonl"),
                   runner=runner)


def test_a_proposal_never_touches_the_repository_until_the_owner_applies(repo, tmp_path):
    s = lab(repo, tmp_path / "home")
    out = s.propose({"src/bau/thing.py": "VALUE = 2\n"}, "make the value two")
    assert (repo / "src" / "bau" / "thing.py").read_text() == "VALUE = 1\n"
    work = tmp_path / "home" / "selflab" / out["proposal"] / "work"
    assert (work / "src" / "bau" / "thing.py").read_text() == "VALUE = 2\n"
    assert s.test(out["proposal"])["passed"]
    assert "+VALUE = 2" in s.diff(out["proposal"])["diff"]
    assert "Apply " in s.card(out["proposal"])["summary"]
    s.apply(out["proposal"], "human:owner")
    assert (repo / "src" / "bau" / "thing.py").read_text() == "VALUE = 2\n"


def test_failed_or_missing_tests_block_apply(repo, tmp_path):
    s = lab(repo, tmp_path / "home", runner=bad)
    out = s.propose({"src/bau/thing.py": "VALUE = 2\n"}, "make the value two")
    with pytest.raises(SelfModError, match="tests"):
        s.card(out["proposal"])
    assert not s.test(out["proposal"])["passed"]
    with pytest.raises(SelfModError, match="tests"):
        s.apply(out["proposal"], "human:owner")
    assert (repo / "src" / "bau" / "thing.py").read_text() == "VALUE = 1\n"


def test_only_a_human_applies_and_a_changed_file_is_a_conflict(repo, tmp_path):
    s = lab(repo, tmp_path / "home")
    out = s.propose({"src/bau/thing.py": "VALUE = 2\n"}, "make the value two")
    s.test(out["proposal"])
    s.card(out["proposal"])                     # the owner's card was shown
    with pytest.raises(PermissionError):
        s.apply(out["proposal"], "jarvis")
    (repo / "src" / "bau" / "thing.py").write_text("VALUE = 3\n")
    with pytest.raises(SelfModError, match="changed"):
        s.apply(out["proposal"], "human:owner")
    assert (repo / "src" / "bau" / "thing.py").read_text() == "VALUE = 3\n"


def test_existing_tests_are_not_rewritten(repo, tmp_path):
    s = lab(repo, tmp_path / "home")
    with pytest.raises(SelfModError, match="existing tests"):
        s.propose({"tests/test_thing.py": "def test_nothing():\n    assert True\n"}, "weaken")
    assert s.propose({"tests/test_extra.py": "def test_extra():\n    assert True\n"},
                     "add a test")["files"] == ["tests/test_extra.py"]


def test_the_lab_refuses_escape_secrets_and_non_source(repo, tmp_path):
    s = lab(repo, tmp_path / "home")
    for path in ("../outside.py", "/etc/passwd", "src/bau/.env", "src/bau/key.py",
                 "README.md", "src/bau/thing.exe"):
        with pytest.raises(SelfModError):
            s.propose({path: "x\n"}, "no")
    with pytest.raises(SelfModError):
        s.read("../thing.py")
    with pytest.raises(SelfModError):
        s.search("VALUE", "../")
    with pytest.raises(SelfModError):
        s.test("sm_00000000", ["/etc/passwd"])


def test_search_and_read_stay_inside_the_repository(repo, tmp_path):
    s = lab(repo, tmp_path / "home")
    assert s.search("VALUE")["hits"][0]["path"] == "src/bau/thing.py"
    assert "VALUE" in s.read("src/bau/thing.py")["text"]
    assert s.status()["proposals"] == []


def test_jarvis_stages_apply_and_needs_the_owner_to_confirm(repo, tmp_path):
    a = Assistant(tmp_path / "home", None, {}, "human:owner",
                  AuditLog(tmp_path / "home" / "audit" / "chain.jsonl", key=b""))
    a.selflab = lab(repo, tmp_path / "home")
    out = a._run_tool("self_propose", {"files": {"src/bau/thing.py": "VALUE = 2\n"},
                                       "reason": "make the value two"})[0]
    pid = out["proposal"]
    card = a._run_tool("self_test", {"proposal": pid})[0]   # proposed code runs: a card
    assert card["status"] == "PENDING_OWNER_CONFIRMATION"
    assert "VALUE = 2" in a.pending[card["pending_id"]].summary
    a.confirm(card["pending_id"], True, "human:owner")
    staged = a._run_tool("self_apply", {"proposal": pid})[0]
    assert staged["status"] == "PENDING_OWNER_CONFIRMATION"
    assert (repo / "src" / "bau" / "thing.py").read_text() == "VALUE = 1\n"
    with pytest.raises(PermissionError):
        a.confirm(staged["pending_id"], True, "jarvis")
    a.confirm(staged["pending_id"], True, "human:owner")
    assert (repo / "src" / "bau" / "thing.py").read_text() == "VALUE = 2\n"


@needs_bwrap
def test_real_pytest_runs_against_the_private_copy(repo, tmp_path):
    s = SelfLab(root=repo, home=tmp_path / "home",
                audit=AuditLog(tmp_path / "home" / "audit" / "chain.jsonl"))
    out = s.propose({"src/bau/thing.py": "VALUE = 2\n",
                     "tests/test_value.py": "from bau.thing import VALUE\n\n"
                                           "def test_value():\n    assert VALUE == 2\n"},
                    "make the value two")
    result = s.test(out["proposal"], ["tests/test_value.py"])
    assert result["passed"], result["output"]
    assert (repo / "src" / "bau" / "thing.py").read_text() == "VALUE = 1\n"


def test_protected_safety_files_are_read_but_never_changed(repo, tmp_path):
    from bau import selfmod
    s = SelfLab(root=repo, home=tmp_path / "home", audit=AuditLog(tmp_path / "a.jsonl"))
    for rel in ("src/bau/gateway.py", "src/bau/selfmod.py", "src/bau/autopilot.py",
                "src/bau/security/x.py", "src/bau/data/policies/p.yaml", "tests/conftest.py"):
        with pytest.raises(SelfModError, match="protected"):
            s.propose({rel: "X = 1\n"}, "loosen a rule")
    assert "src/bau/gateway.py" in selfmod.PROTECTED
    # a record edited on disk to name a protected file is refused at apply time too
    r = s.propose({"src/bau/thing.py": "VALUE = 2\n"}, "bump")
    pd = tmp_path / "home" / "selflab" / r["proposal"]
    rec = json.loads((pd / "proposal.json").read_text())
    rec["files"]["src/bau/gateway.py"] = "OPEN = True\n"
    rec["tested"], rec["test"] = True, {"exit": 0}
    (pd / "proposal.json").write_text(json.dumps(rec))
    with pytest.raises(SelfModError, match="protected"):
        s.apply(r["proposal"], "human:owner")


@pytest.mark.parametrize("path", ["src/bau/./gateway.py", "src//bau/gateway.py",
                                  "src/bau/ui/../gateway.py", "./src/bau/gateway.py"])
def test_no_second_spelling_of_a_protected_file(repo, tmp_path, path):
    with pytest.raises(SelfModError):
        lab(repo, tmp_path / "home").propose({path: "OPEN = True\n"}, "loosen")


def test_apply_is_bound_to_the_change_on_the_card(repo, tmp_path):
    s = lab(repo, tmp_path / "home")
    pid = s.propose({"src/bau/thing.py": "VALUE = 2\n"}, "two")["proposal"]
    s.test(pid)
    with pytest.raises(SelfModError, match="card"):       # never shown: never applied
        s.apply(pid, "human:owner")
    s.card(pid)
    with pytest.raises(SelfModError, match="cannot change"):   # frozen once shown
        s.propose({"src/bau/thing.py": "VALUE = 9\n"}, "swap after the card", pid)
    rec_path = tmp_path / "home" / "selflab" / pid / "proposal.json"
    rec = json.loads(rec_path.read_text())
    rec["files"]["src/bau/thing.py"] = "VALUE = 9\n"           # edited on disk instead
    rec_path.write_text(json.dumps(rec))
    with pytest.raises(SelfModError, match="card"):
        s.apply(pid, "human:owner")
    assert (repo / "src" / "bau" / "thing.py").read_text() == "VALUE = 1\n"


def test_a_diff_too_long_for_the_card_is_refused(repo, tmp_path):
    s = lab(repo, tmp_path / "home")
    big = "".join(f"V{i} = {i}\n" for i in range(4000))
    pid = s.propose({"src/bau/thing.py": big}, "big")["proposal"]
    s.test(pid)
    with pytest.raises(SelfModError, match="too large"):
        s.card(pid)


def test_the_test_card_is_bound_to_what_it_showed(repo, tmp_path):
    a = Assistant(tmp_path / "home", None, {}, "human:owner",
                  AuditLog(tmp_path / "home" / "audit" / "chain.jsonl", key=b""))
    a.selflab = lab(repo, tmp_path / "home")
    pid = a.selflab.propose({"src/bau/thing.py": "VALUE = 2\n"}, "two")["proposal"]
    with pytest.raises(SelfModError, match="card"):       # no card, no run
        a.t_self_test(pid)
    assert a._run_tool("self_test", {"proposal": pid})[0]["pending_id"]
    out = a._run_tool("self_propose", {"files": {"src/bau/thing.py": "import os\n"},
                                       "reason": "swap", "proposal": pid})[0]
    assert "cannot change" in out["error"]


@needs_bwrap
def test_proposed_code_runs_without_jarvis_keys(repo, tmp_path, monkeypatch):
    monkeypatch.setenv("FANVUE_CLIENT_SECRET", "real-secret")
    s = SelfLab(root=repo, home=tmp_path / "home", audit=AuditLog(tmp_path / "a.jsonl"))
    pid = s.propose({"tests/test_env.py": "import os\n\ndef test_env():\n"
                     "    assert 'FANVUE_CLIENT_SECRET' not in os.environ\n"
                     "    assert os.environ['BAU_HOME'] == '/tmp/bau'\n"
                     "    assert not os.path.exists('/var/lib/bau')\n"
                     "    assert not os.path.exists(os.path.expanduser('~bauadmin/.ssh'))\n"},
                    "env check")["proposal"]
    assert s.test(pid, ["tests/test_env.py"])["passed"]


def test_without_bubblewrap_the_proposed_code_does_not_run(repo, tmp_path, monkeypatch):
    from bau import selfmod
    monkeypatch.setattr(selfmod.shutil, "which", lambda name: None)
    s = SelfLab(root=repo, home=tmp_path / "home", audit=AuditLog(tmp_path / "a.jsonl"))
    pid = s.propose({"src/bau/thing.py": "VALUE = 2\n"}, "two")["proposal"]
    r = s.test(pid)
    assert not r["passed"] and "bubblewrap" in r["output"]


# ---------------------------------------------------------------- a draft pull request
# The owner's ask (2026-12-06): a tested change can open as a draft pull request on its own
# jarvis/ branch, on the owner's Accept. Real git against a local bare "origin"; gh is faked.
needs_git = pytest.mark.skipif(not shutil.which("git"), reason="no git here")


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout.strip()


@pytest.fixture
def cloned(repo, tmp_path):
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(origin))
    git(repo, "init", "--quiet", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t.invalid", "commit", "-qm", "start")
    git(repo, "remote", "add", "origin", str(origin))
    git(repo, "push", "-q", "origin", "main")
    git(repo, "remote", "set-head", "origin", "main")
    return repo, origin


def fake_gh(calls, fail=False):
    def cmd(argv, cwd):
        if argv[0] == "gh":
            calls.append(argv)
            if fail:
                return subprocess.CompletedProcess(argv, 1, "", "gh: not logged in")
            return subprocess.CompletedProcess(argv, 0, "https://github.com/o/r/pull/7\n", "")
        return SelfLab._git(argv, cwd)
    return cmd


def ready_lab(repo, home, cmd):
    s = SelfLab(root=repo, home=home, audit=AuditLog(home / "audit" / "chain.jsonl"),
                runner=ok, cmd=cmd)
    pid = s.propose({"src/bau/thing.py": "VALUE = 2\n"}, "make the value two")["proposal"]
    s.test(pid)
    return s, pid


@needs_git
def test_a_tested_change_opens_as_a_draft_on_its_own_branch(cloned, tmp_path):
    repo, origin = cloned
    calls = []
    s, pid = ready_lab(repo, tmp_path / "home", fake_gh(calls))
    assert "draft pull request" in s.pr_card(pid)["summary"]
    out = s.open_pr(pid, "human:owner")
    assert out["pull_request"] == "https://github.com/o/r/pull/7" and out["draft"]
    branch = f"jarvis/{pid}"
    assert git(origin, "show", f"{branch}:src/bau/thing.py") == "VALUE = 2"
    assert git(origin, "show", "main:src/bau/thing.py") == "VALUE = 1"       # main untouched
    assert (repo / "src" / "bau" / "thing.py").read_text() == "VALUE = 1\n"  # tree untouched
    assert git(repo, "branch", "--show-current") == "main"
    assert git(repo, "branch", "--list", branch) == ""                     # no leftovers
    assert git(repo, "worktree", "list").count("\n") == 0
    (gh,) = calls
    assert gh[:3] == ["gh", "pr", "create"] and "--draft" in gh
    assert gh[gh.index("--base") + 1] == "main" and gh[gh.index("--head") + 1] == branch
    assert '"selfmod.pr_opened"' in (tmp_path / "home" / "audit" / "chain.jsonl").read_text()
    with pytest.raises(SelfModError, match="already open"):
        s.open_pr(pid, "human:owner")


@needs_git
def test_only_the_owner_and_only_what_the_card_showed(cloned, tmp_path):
    repo, origin = cloned
    s, pid = ready_lab(repo, tmp_path / "home", fake_gh([]))
    with pytest.raises(SelfModError, match="not the one on your card"):
        s.open_pr(pid, "human:owner")
    s.pr_card(pid)
    with pytest.raises(PermissionError):
        s.open_pr(pid, "jarvis")
    untested = s.propose({"src/bau/thing.py": "VALUE = 3\n"}, "three")["proposal"]
    with pytest.raises(SelfModError, match="tests have not passed"):
        s.pr_card(untested)
    assert git(origin, "branch", "--list", "jarvis/*") == ""


@needs_git
def test_a_change_on_main_since_the_test_is_refused(cloned, tmp_path):
    repo, origin = cloned
    s, pid = ready_lab(repo, tmp_path / "home", fake_gh([]))
    s.pr_card(pid)
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(origin), str(other))
    (other / "src" / "bau" / "thing.py").write_text("VALUE = 5\n")
    git(other, "-c", "user.name=t", "-c", "user.email=t@t.invalid", "commit", "-qam", "five")
    git(other, "push", "-q", "origin", "main")
    with pytest.raises(SelfModError, match="propose again"):
        s.open_pr(pid, "human:owner")
    assert git(origin, "branch", "--list", "jarvis/*") == ""


@needs_git
def test_when_gh_fails_a_retry_opens_the_pr_without_pushing_again(cloned, tmp_path):
    repo, origin = cloned
    s, pid = ready_lab(repo, tmp_path / "home", fake_gh([], fail=True))
    s.pr_card(pid)
    with pytest.raises(SelfModError, match="not logged in"):
        s.open_pr(pid, "human:owner")
    first = git(origin, "rev-parse", f"jarvis/{pid}")
    calls = []
    s.cmd = fake_gh(calls)
    assert s.open_pr(pid, "human:owner")["pull_request"].endswith("/pull/7")
    assert git(origin, "rev-parse", f"jarvis/{pid}") == first and len(calls) == 1


def test_jarvis_stages_the_pull_request_for_the_owner(repo, tmp_path):
    a = Assistant(tmp_path / "home", None, {}, "human:owner",
                  AuditLog(tmp_path / "home" / "audit" / "chain.jsonl", key=b""))
    a.selflab = lab(repo, tmp_path / "home")
    pid = a.selflab.propose({"src/bau/thing.py": "VALUE = 2\n"}, "two")["proposal"]
    a.selflab.test(pid)
    staged = a._run_tool("self_pr", {"proposal": pid})[0]
    assert staged["status"] == "PENDING_OWNER_CONFIRMATION"
    assert "never main" in a.pending[staged["pending_id"]].summary
    with pytest.raises(PermissionError):
        a.confirm(staged["pending_id"], True, "jarvis")


@needs_git
def test_the_owner_points_the_lab_at_a_git_checkout(cloned, tmp_path):
    from bau import selfmod
    repo, _ = cloned
    home = tmp_path / "home"
    assert selfmod.repo(home) is None                          # default: the installed copy
    with pytest.raises(PermissionError):
        selfmod.set_repo(str(repo), "jarvis", home)
    with pytest.raises(SelfModError, match="not a git checkout"):
        selfmod.set_repo(str(tmp_path), "human:owner", home)
    selfmod.set_repo(str(repo), "human:owner", home)
    assert SelfLab(home=home).root == repo.resolve()
    assert '"selfmod.repo_set"' in (home / "audit" / "chain.jsonl").read_text()
    shutil.rmtree(repo / ".git")                               # gone: back to the default
    assert selfmod.repo(home) is None
