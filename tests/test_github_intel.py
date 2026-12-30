"""GitHub intelligence (the owner's spec, 2026-12-21): one search per mode with each mode's own
qualifiers checked before anything is sent, blueprints pinned to a commit with a verification
class from evidence only (never a README or a CI badge), and saved blueprints as research
memory that notices when a project moves. Fake GitHub only."""

import io
import json
import urllib.error
import urllib.parse

import pytest

from bau import blueprint as B
from bau.scout.github import GitHub, SourceError
from bau.scout.query import QueryError, plan

# ------------------------------------------------------------------ the query planner

def test_a_qualifier_from_another_mode_is_refused_and_the_right_mode_named():
    with pytest.raises(QueryError) as e:
        plan("code", "retry stars:>100")
    assert "stars: is not a code qualifier" in str(e.value)
    assert "repositories" in str(e.value)
    with pytest.raises(QueryError, match="merged: is not a commits qualifier.*issues, pulls"):
        plan("commits", "fix merged:>2026-01-01")
    with pytest.raises(QueryError, match="no GitHub search takes it"):
        plan("repositories", "x colour:blue")


def test_each_mode_adds_what_makes_it_that_mode():
    assert plan("pulls", "rate limit is:merged").q.endswith("is:merged is:pr")
    assert "is:issue" in plan("issues", "crash label:bug").qualifiers
    w = plan("workflows", "pytest")
    assert w.endpoint == "/search/code" and "path:.github/workflows" in w.q


def test_code_search_needs_a_word_and_a_token():
    with pytest.raises(QueryError, match="at least one search word"):
        plan("code", "language:python")
    assert plan("code", "filename:Dockerfile").q == "filename:Dockerfile"
    with pytest.raises(QueryError, match="signed in"):
        plan("code", "backoff", token=False)
    assert plan("repositories", "backoff", token=False).q == "backoff"


def test_githubs_own_limits_are_checked_before_sending():
    with pytest.raises(QueryError, match="at most 5"):
        plan("repositories", "a OR b OR c OR d OR e OR f OR g")
    with pytest.raises(QueryError, match="256"):
        plan("repositories", "x" * 257)
    with pytest.raises(QueryError, match="unclosed|could not read"):
        plan("repositories", '"open quote')
    with pytest.raises(QueryError, match="empty"):
        plan("repositories", "")


def test_what_the_rest_search_cannot_do_is_said_with_what_to_use():
    with pytest.raises(QueryError, match="GraphQL"):
        plan("discussions", "anything")
    with pytest.raises(QueryError, match="bau scout blueprint"):
        plan("releases", "anything")
    with pytest.raises(QueryError, match="symbol: is the website"):
        plan("code", "parse symbol:parse_args")
    with pytest.raises(QueryError, match="unknown search mode"):
        plan("wiki", "x")


def test_phrases_exclusions_and_operators_survive():
    p = plan("issues", '"memory leak" NOT windows -label:wontfix repo:a/b')
    assert p.q.startswith('"memory leak" NOT windows ')
    assert "-label:wontfix" in p.qualifiers and "repo:a/b" in p.qualifiers
    assert plan("repositories", 'label:"good first issue" x').qualifiers == [
        'label:"good first issue"']


# ------------------------------------------------------------------ sending a search

class Resp:
    def __init__(self, body: bytes):
        self.body, self.headers = body, {}

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def gh_with(answer, seen):
    def opener(req, timeout=0):
        seen.append(req)
        return Resp(answer if isinstance(answer, bytes) else json.dumps(answer).encode())
    return GitHub(token="t0k", opener=opener, sleep=lambda s: None, pace=0)


def test_a_mode_search_hits_its_endpoint_dedupes_and_says_when_github_cut_it_short():
    seen = []
    issue = {"html_url": "https://github.com/a/b/pull/7", "number": 7, "title": "Fix retry",
             "state": "closed", "repository_url": "https://api.github.com/repos/a/b",
             "pull_request": {"merged_at": "2026-12-01T00:00:00Z"}, "labels": [{"name": "bug"}]}
    gh = gh_with({"total_count": 2, "incomplete_results": True, "items": [issue, issue]}, seen)
    out = gh.search_mode("pulls", "retry is:merged", per_page=5)
    url = urllib.parse.urlparse(seen[0].full_url)
    assert url.path == "/search/issues"
    assert urllib.parse.parse_qs(url.query)["q"] == ["retry is:merged is:pr"]
    assert out["incomplete"] is True and out["total"] == 2
    assert len(out["items"]) == 1                                   # the duplicate dropped
    row = out["items"][0]
    assert row["repo"] == "a/b" and row["pull_request"] and row["merged_at"]


def test_a_refused_query_sends_nothing():
    seen = []
    gh = gh_with({"items": []}, seen)
    with pytest.raises(QueryError):
        gh.search_mode("code", "x stars:>5")
    assert seen == []


def test_code_results_keep_repo_and_path():
    seen = []
    gh = gh_with({"total_count": 1, "items": [{"path": "src/retry.py", "sha": "f" * 40,
                                               "html_url": "u", "repository":
                                                   {"full_name": "a/b"}}]}, seen)
    row = gh.search_mode("code", "backoff language:python")["items"][0]
    assert row == {"id": "a/b:src/retry.py", "repo": "a/b", "path": "src/retry.py",
                   "file_sha": "f" * 40, "url": "u"}
    assert seen[0].full_url.startswith("https://api.github.com/search/code?")


def test_head_asks_for_the_bare_commit_id_and_checks_it():
    seen = []
    assert gh_with(b"c" * 40 + b"\n", seen).head("a/b", "main") == "c" * 40
    assert seen[0].get_header("Accept") == "application/vnd.github.sha"
    assert seen[0].full_url.endswith("/repos/a/b/commits/main")
    with pytest.raises(SourceError, match="not answer with a commit"):
        gh_with(b"<html>", []).head("a/b", "main")

    def gone(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b""))
    with pytest.raises(SourceError, match="404"):
        GitHub(token="", opener=gone, sleep=lambda s: None).head("a/b", "nope")


# ------------------------------------------------------------------ verification classes

def fake(tree, pushed="2026-12-01T00:00:00Z", archived=False, commit="a" * 40):
    class G:
        def repo(self, n):
            return {"full_name": n, "description": "retry helper", "default_branch": "main",
                    "language": "Python", "pushed_at": pushed, "archived": archived,
                    "license": {"spdx_id": "MIT"}, "topics": ["retry"]}

        def head(self, n, ref):
            return commit

        def tree(self, n, ref):
            return {"tree": [{"path": p, "type": "blob"} for p in tree], "truncated": False}

        def file(self, n, p, limit=20000):
            return ""

        def readme(self, n):
            return "![CI passing](badge.svg) Fully verified and production ready!"

        def latest_release(self, n):
            return None
    return G()


FULL = ["src/retry.py", "tests/test_retry.py", ".github/workflows/ci.yml", "README.md"]


def candidate(home, status, commit):
    (home / "scout").mkdir(parents=True, exist_ok=True)
    (home / "scout" / "candidates.json").write_text(json.dumps(
        {"acme/retry": {"validation": {"status": status}, "inspected": {"commit": commit}}}))


def test_a_green_badge_and_ci_files_are_at_most_b(tmp_path):
    bp = B.read(tmp_path, "acme/retry", fake(FULL))
    assert bp["verification"]["class"] == "B"
    assert bp["ci_workflows"] == [".github/workflows/ci.yml"]
    assert bp["commit"] == "a" * 40 and bp["branch"] == "main"
    assert "sandbox test at this commit" in bp["verification"]["missing"]
    assert "Verification B" in B.summary(bp) and "aaaaaaaaaaaa" in B.summary(bp)


def test_a_needs_scouts_passed_sandbox_test_at_the_same_commit(tmp_path):
    candidate(tmp_path, "passed", "b" * 40)                    # tested, but another commit
    assert B.read(tmp_path, "acme/retry", fake(FULL))["verification"]["class"] == "B"
    candidate(tmp_path, "failed", "a" * 40)
    assert B.read(tmp_path, "acme/retry", fake(FULL))["verification"]["class"] == "B"
    candidate(tmp_path, "passed", "a" * 40)
    v = B.read(tmp_path, "acme/retry", fake(FULL))["verification"]
    assert v["class"] == "A" and v["sandbox_passed_at_commit"]


def test_docs_only_is_a_reference_and_abandoned_code_is_experimental(tmp_path):
    docs = ["README.md", "agents/a.md", "agents/b.md", "platforms/x.md", "LICENSE"]
    assert B.read(tmp_path, "acme/retry", fake(docs))["verification"]["class"] == "C"
    for g in (fake(FULL, archived=True), fake(FULL, pushed="2024-01-01T00:00:00Z"),
              fake(["src/retry.py", "tests/test_retry.py"])):     # no CI
        assert B.read(tmp_path, "acme/retry", g)["verification"]["class"] == "D"


# ------------------------------------------------------------------ research memory

def test_the_catalog_finds_blueprints_and_recheck_marks_moved_ones(tmp_path):
    B.read(tmp_path, "acme/retry", fake(FULL))
    B.read(tmp_path, "acme/other", fake(FULL))
    rows = B.catalog(tmp_path, "retry")
    assert {r["repo"] for r in rows} == {"acme/retry", "acme/other"}   # topic matches both
    assert rows[0]["class"] == "B" and rows[0]["commit"] == "a" * 12
    assert B.catalog(tmp_path, "nothing-like-this") == []
    out = {r["repo"]: r for r in B.recheck(tmp_path, fake(FULL, commit="d" * 40))}
    assert out["acme/retry"]["stale"] and out["acme/retry"]["now"] == "d" * 12
    assert all(r["stale"] for r in B.catalog(tmp_path))
    assert not any(r["stale"] for r in B.recheck(tmp_path, fake(FULL, commit="a" * 40)))


def test_cli_search_refuses_a_bad_query_without_sending(tmp_path, monkeypatch, capsys):
    from bau import scout as S
    from bau.cli import main
    seen = []
    monkeypatch.setattr(S, "GitHub", lambda **kw: gh_with({"items": []}, seen))
    assert main(["scout", "search", "code", "retry stars:>5"]) == 4
    assert "not sent: stars: is not a code qualifier" in capsys.readouterr().err
    assert seen == []
    assert main(["scout", "search", "repositories", "retry stars:>5"]) == 0
    assert main(["scout", "blueprints"]) == 0 and capsys.readouterr().out.strip().endswith("]")
