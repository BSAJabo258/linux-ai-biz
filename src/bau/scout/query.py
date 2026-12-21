"""Search modes and their qualifiers: check a GitHub query before it is sent.

Each GitHub search endpoint takes its own qualifiers; a repository qualifier in a code search
is silently ignored or refused. This registry says which qualifiers each mode accepts, and
``plan`` refuses a query that breaks a rule, naming the modes that would take the qualifier.

Facts read on 2026-12-21 at docs.github.com:
- rest/search/search: endpoints ``/search/repositories``, ``/search/code``, ``/search/commits``,
  ``/search/issues`` (issues and pull requests), ``/search/topics``; up to 100 results a page;
  queries over 256 characters (not counting operators or qualifiers) or with more than five
  AND, OR or NOT operators fail ("Validation failed"); a timed-out query returns what it found
  with ``incomplete_results: true``; 30 searches a minute signed in, except code search, which
  "requires you to authenticate" and allows 10 a minute.
- search-github/searching-on-github/searching-for-repositories, searching-code (the legacy
  syntax the REST code endpoint uses: "Search qualifiers specifically for repositories, users,
  or commits, will not work when searching for code"; at least one search term unless
  ``filename:``; default branch only; archived repositories are not searchable),
  searching-issues-and-pull-requests, searching-commits (default branch only),
  searching-topics: the qualifier tables copied into ``MODES`` below.
- The REST search has no discussions, releases or workflow endpoint, and ``symbol:`` belongs
  to the new code search on the website, not the REST endpoint. Workflows are files, so the
  ``workflows`` mode is a code search under ``.github/workflows``.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, field

MAX_TEXT = 256
MAX_OPERATORS = 5

REPO = {"in", "user", "org", "repo", "size", "followers", "forks", "stars", "created", "pushed",
        "language", "topic", "topics", "license", "is", "archived", "mirror", "template",
        "fork", "good-first-issues", "help-wanted-issues", "has", "label"}
CODE = {"in", "user", "org", "repo", "path", "language", "size", "filename", "extension",
        "fork"}
ISSUES = {"type", "is", "in", "user", "org", "repo", "state", "reason", "author", "assignee",
          "mentions", "commenter", "involves", "team", "label", "milestone", "project",
          "status", "head", "base", "language", "comments", "interactions", "reactions",
          "draft", "review", "reviewed-by", "review-requested", "user-review-requested",
          "team-review-requested", "created", "updated", "closed", "merged", "archived",
          "no", "linked", "has"}
COMMITS = {"author", "committer", "author-name", "committer-name", "author-email",
           "committer-email", "author-date", "committer-date", "merge", "hash", "parent",
           "tree", "user", "org", "repo", "is"}
TOPICS = {"is", "repositories", "created"}


@dataclass(frozen=True)
class Mode:
    name: str
    endpoint: str
    qualifiers: frozenset[str]
    needs_token: bool = False
    needs_term: bool = False          # at least one plain search word
    adds: tuple[str, ...] = ()        # qualifiers this mode always adds
    about: str = ""


MODES: dict[str, Mode] = {m.name: m for m in (
    Mode("repositories", "/search/repositories", frozenset(REPO),
         about="whole projects and implementations"),
    Mode("code", "/search/code", frozenset(CODE), needs_token=True, needs_term=True,
         about="functions, classes and patterns inside files (default branch only)"),
    Mode("issues", "/search/issues", frozenset(ISSUES), adds=("is:issue",),
         about="reported problems, bugs, limits and requested features"),
    Mode("pulls", "/search/issues", frozenset(ISSUES), adds=("is:pr",),
         about="proposed, reviewed and merged changes (add is:merged for merged ones)"),
    Mode("commits", "/search/commits", frozenset(COMMITS),
         about="implementation history on the default branch"),
    Mode("topics", "/search/topics", frozenset(TOPICS),
         about="communities and ecosystems around a subject"),
    Mode("workflows", "/search/code", frozenset(CODE), needs_token=True, needs_term=True,
         adds=("path:.github/workflows",),
         about="CI, testing and deployment set-ups (a code search in .github/workflows)"),
)}

NOT_SEARCHABLE = {
    "discussions": "GitHub's REST search has no discussions endpoint (GraphQL only); "
                   "search issues for the same subject instead",
    "releases": "releases are not searchable; read one project's releases from its blueprint "
                "(bau scout blueprint OWNER/NAME)",
}
NOT_IN_REST = {"symbol": "symbol: is the website's new code search only; use a code search "
                         "for the name, e.g. 'def NAME' or 'class NAME'"}

OPERATORS = {"AND", "OR", "NOT"}
QUAL = re.compile(r"^(-?)([a-z][a-z-]*):(.+)$")


class QueryError(ValueError):
    """A query GitHub would refuse or answer wrongly. Nothing was sent."""


@dataclass
class Plan:
    mode: str
    endpoint: str
    q: str
    terms: list[str] = field(default_factory=list)
    qualifiers: list[str] = field(default_factory=list)
    needs_token: bool = False

    def public(self) -> dict[str, object]:
        return {"mode": self.mode, "endpoint": self.endpoint, "q": self.q,
                "terms": self.terms, "qualifiers": self.qualifiers}


def _accepting(name: str) -> list[str]:
    return [m.name for m in MODES.values() if name in m.qualifiers]


def plan(mode: str, query: str, token: bool = True) -> Plan:
    """Check ``query`` for ``mode`` and return what will be sent. Raises QueryError."""
    if mode in NOT_SEARCHABLE:
        raise QueryError(NOT_SEARCHABLE[mode])
    m = MODES.get(mode)
    if m is None:
        raise QueryError(f"unknown search mode {mode!r}; modes: {', '.join(MODES)}")
    try:
        tokens = shlex.split(query, posix=True)
    except ValueError as e:                     # an unclosed quote
        raise QueryError(f"could not read the query: {e}") from None
    terms: list[str] = []
    quals: list[str] = []
    ops = 0
    bad: list[str] = []
    for t in tokens:
        if t in OPERATORS:
            ops += 1
            terms.append(t)
            continue
        hit = QUAL.match(t)
        if not hit:
            terms.append(f'"{t}"' if " " in t else t)
            continue
        neg, name, value = hit.groups()
        if name in NOT_IN_REST:
            raise QueryError(NOT_IN_REST[name])
        if name not in m.qualifiers:
            elsewhere = _accepting(name)
            bad.append(f"{name}: is not a {mode} qualifier" + (
                f" (it works in: {', '.join(elsewhere)})" if elsewhere else
                " (no GitHub search takes it)"))
            continue
        quals.append(f'{neg}{name}:"{value}"' if " " in value else f"{neg}{name}:{value}")
    if bad:
        raise QueryError("; ".join(bad))
    if ops > MAX_OPERATORS:
        raise QueryError(f"{ops} AND/OR/NOT operators: GitHub allows at most {MAX_OPERATORS}")
    words = [t for t in terms if t not in OPERATORS]
    if len(" ".join(words)) > MAX_TEXT:
        raise QueryError(f"the search words are longer than GitHub's {MAX_TEXT} characters")
    if m.needs_term and not words and not any(q.startswith("filename:") for q in quals):
        raise QueryError(f"a {mode} search needs at least one search word")
    if not words and not quals:
        raise QueryError("the query is empty")
    if m.needs_token and not token:
        raise QueryError(f"GitHub only answers {mode} searches signed in: set GITHUB_TOKEN "
                         "(a token with no scopes is enough for public code)")
    for a in m.adds:
        if a not in quals:
            quals.append(a)
    return Plan(mode, m.endpoint, " ".join(terms + quals), words, quals, m.needs_token)
