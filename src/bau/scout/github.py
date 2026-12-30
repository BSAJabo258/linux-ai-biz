"""GitHub as a Repo Scout source: read-only search and metadata, never a write.

Facts checked on 2026-10-09 against docs.github.com/en/rest/search/search:
- ``GET /search/repositories?q=...&per_page=...`` (per_page max 100; at most 1,000 results
  per search). Items carry full_name, html_url, description, fork, license (spdx_id),
  archived, pushed_at, stargazers_count, topics, language, size (KB).
- Search rate limit: 10 requests/minute without a token, 30 with one. BAU paces itself
  below that and reports a 403/429 as a failed search, never as "nothing found".
- Headers: ``Accept: application/vnd.github+json``, ``X-GitHub-Api-Version: 2026-03-10``,
  optional ``Authorization: Bearer <token>``.
``GET /repos/{owner}/{repo}`` gives a fork's ``parent``/``source``; ``GET
/repos/{owner}/{repo}/readme`` with ``Accept: application/vnd.github.raw+json`` gives the
README text, which is untrusted data.

Rate limits, checked on 2026-10-09 at docs.github.com/en/rest/using-the-rest-api
(rate-limits-for-the-rest-api, best-practices-for-using-the-rest-api):
- Other REST calls (README, fork parent) share the primary limit: 60 an hour without a
  token, 5,000 with one. Every answer carries ``x-ratelimit-remaining`` and
  ``x-ratelimit-reset`` (UTC epoch seconds).
- Over a limit GitHub answers 403 or 429. Do not retry before ``retry-after`` seconds; if
  ``x-ratelimit-remaining`` is 0, not before ``x-ratelimit-reset``; otherwise wait at least
  one minute, longer each time it repeats. "Continuing to make requests while you are rate
  limited may result in the banning of your integration."
- Make requests serially, never concurrently.
BAU does all of that: one request at a time, paced per limit, and the wait GitHub asks
for is stored in ``scout/github-rate.json`` so a second run (or Jarvis) honours it too.
While a wait is in force no request is sent at all.

Blueprint reads (src/bau/blueprint.py), checked on 2026-11-02 at docs.github.com/en/rest:
- ``GET /repos/{owner}/{repo}/git/trees/{tree_sha}`` (git/trees): "The SHA1 value or ref
  (branch or tag) name of the tree"; ``recursive`` set to any value returns the whole tree;
  items carry path, type, size; "If truncated is true ... the number of items in the tree
  array exceeded our maximum limit" (100,000 entries, 7 MB).
- ``GET /repos/{owner}/{repo}/contents/{path}`` (repos/contents) with
  ``application/vnd.github.raw+json`` "Returns the raw file contents"; raw works up to 100 MB.
- ``GET /repos/{owner}/{repo}/releases/latest`` (releases/releases): "the most recent
  non-prerelease, non-draft release"; 404 when there is none.

Search modes and commit pins, checked on 2026-12-21 at docs.github.com (rest/search/search,
rest/commits/commits and the search-github pages; the qualifier tables are in scout/query.py):
code, commits, issues (pull requests too) and topics each have their own ``/search/...``
endpoint with up to 100 results a page; code search needs a token and allows 10 a minute; a
timed-out search sets ``incomplete_results``. ``GET /repos/{owner}/{repo}/commits/{ref}`` with
``Accept: application/vnd.github.sha`` "Returns the commit's object ID".

The optional token (``GITHUB_TOKEN``) only raises the rate limit; it needs no scopes for
public repositories, and it is never passed to anything a candidate repository runs.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

API = "https://api.github.com"
API_VERSION = "2026-03-10"
MIN_WAIT, MAX_WAIT = 60, 3600          # secondary limit with no instruction: 1 min, doubling


class SourceError(RuntimeError):
    """A search that could not be answered (rate limit, network, refused)."""


class RateLimited(SourceError):
    """GitHub asked BAU to wait. Nothing more is sent to it until ``until``."""

    def __init__(self, msg: str, until: float):
        super().__init__(msg)
        self.until = until

    @property
    def when(self) -> str:
        return dt.datetime.fromtimestamp(self.until, dt.UTC).strftime("%H:%M UTC")


class GitHub:
    name = "github"

    def __init__(self, token: str | None = None, opener: Any = None, sleep: Any = None,
                 pace: float | None = None, state: Path | None = None, clock: Any = None):
        self.token = token if token is not None else os.environ.get("GITHUB_TOKEN") or None
        self._open = opener or urllib.request.urlopen
        self.sleep = sleep or time.sleep
        self.clock = clock or time.time
        self.state_path = state
        # Seconds between requests, per limit: stay under 10 (or 30) searches a minute, and
        # spread the 60-an-hour core budget instead of spending it in a burst.
        self.pace = {"search": pace if pace is not None else (2.2 if self.token else 6.5),
                     "core": pace if pace is not None else (1.0 if self.token else 2.0)}
        self._mem: dict[str, Any] = {}

    # ---------------------------------------------------------------- shared state
    def _load(self) -> dict[str, Any]:
        if self.state_path is None:
            return self._mem
        try:
            return json.loads(self.state_path.read_text())
        except (OSError, ValueError):
            return {}

    def _save(self, st: dict[str, Any]) -> None:
        if self.state_path is None:
            self._mem = st
            return
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, sort_keys=True))
        tmp.replace(self.state_path)

    def waiting(self) -> RateLimited | None:
        """The wait GitHub asked for, if one is still in force."""
        st = self._load()
        until = max((b.get("blocked_until", 0) for b in st.values()
                     if isinstance(b, dict)), default=0)
        if until > self.clock():
            return RateLimited("GitHub asked BAU to wait", until)
        return None

    def _before(self, bucket: str) -> None:
        st = self._load()
        b = st.get(bucket) or {}
        now = self.clock()
        if b.get("blocked_until", 0) > now:
            raise RateLimited(f"GitHub asked BAU to wait ({bucket} limit); nothing was sent",
                              b["blocked_until"])
        wait = b.get("last", 0) + self.pace[bucket] - now
        if b.get("last") and wait > 0:
            self.sleep(wait)
        b["last"] = self.clock()
        st[bucket] = b
        self._save(st)

    def _after(self, bucket: str, headers: Any, limited: bool) -> float:
        """Record what GitHub said about its limits. Returns the time to wait until (0 when
        no wait is needed)."""
        st = self._load()
        b = st.get(bucket) or {}
        now = self.clock()
        get = (lambda k: headers.get(k)) if headers is not None else (lambda k: None)
        remaining, reset, retry = get("x-ratelimit-remaining"), get("x-ratelimit-reset"), \
            get("retry-after")
        until = 0.0
        try:
            if retry is not None:
                until = now + max(1, int(retry))
            elif remaining is not None and int(remaining) == 0 and reset is not None:
                until = float(reset)
        except ValueError:
            until = 0.0
        if limited and not until:
            strikes = b.get("strikes", 0)
            until = now + min(MAX_WAIT, MIN_WAIT * 2 ** strikes)
            b["strikes"] = strikes + 1
        elif not limited:
            b["strikes"] = 0
        if until:
            b["blocked_until"] = until
        if remaining is not None:
            b["remaining"] = remaining
        st[bucket] = b
        self._save(st)
        return until

    # ---------------------------------------------------------------- requests
    def _get(self, path: str, raw: bool = False, timeout: int = 30) -> Any:
        bucket = "search" if path.startswith("/search/") else "core"
        self._before(bucket)
        h = {"Accept": "application/vnd.github.raw+json" if raw else
             "application/vnd.github+json", "X-GitHub-Api-Version": API_VERSION,
             "User-Agent": "bau-repo-scout"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        try:
            with self._open(urllib.request.Request(API + path, headers=h),
                            timeout=timeout) as r:
                body = r.read()
                self._after(bucket, getattr(r, "headers", None), False)
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read() or b"{}").get("message") or e.reason
            except (ValueError, AttributeError, OSError):
                msg = e.reason
            hdr = e.headers
            limited = e.code == 429 or (e.code == 403 and hdr is not None and (
                hdr.get("retry-after") is not None or hdr.get("x-ratelimit-remaining") == "0"
                or "rate limit" in str(msg).lower()))
            if limited:
                until = self._after(bucket, hdr, True)
                err = RateLimited(f"GitHub rate limit (HTTP {e.code}): {str(msg)[:120]}", until)
                raise RateLimited(f"{err}. BAU will not ask again before {err.when}",
                                  until) from None
            if e.code == 404:           # deleted, renamed or private since BAU last saw it
                raise SourceError(f"GitHub HTTP 404: {path.split('?')[0]} is not on GitHub "
                                  "(deleted, renamed or private)") from None
            raise SourceError(f"GitHub HTTP {e.code}: {str(msg)[:160]}") from None
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            raise SourceError(f"could not reach GitHub: {e}"[:200]) from None
        return body.decode("utf-8", "replace") if raw else json.loads(body)

    def search(self, query: str, per_page: int = 10) -> list[dict[str, Any]]:
        q = urllib.parse.urlencode({"q": f"{query} in:name,description,topics,readme",
                                    "per_page": max(1, min(per_page, 100))})
        data = self._get(f"/search/repositories?{q}")
        if not isinstance(data, dict):
            raise SourceError("GitHub returned something that is not a search result")
        if data.get("message") and "items" not in data:
            raise SourceError(f"GitHub: {str(data['message'])[:160]}")
        return [normalise(i) for i in data.get("items") or [] if isinstance(i, dict)]

    def search_mode(self, mode: str, query: str, per_page: int = 10,
                    page: int = 1) -> dict[str, Any]:
        """One page of any search mode (scout/query.py checks the query first and says what
        was sent). Results keep only plain facts; duplicates on the page are dropped."""
        from .query import plan
        p = plan(mode, query, token=bool(self.token))
        q = urllib.parse.urlencode({"q": p.q, "per_page": max(1, min(per_page, 100)),
                                    "page": max(1, min(page, 10))})
        data = self._get(f"{p.endpoint}?{q}")
        if not isinstance(data, dict) or "items" not in data:
            raise SourceError("GitHub returned something that is not a search result")
        items, seen = [], set()
        for i in data.get("items") or []:
            if not isinstance(i, dict):
                continue
            row = SHAPES[mode](i)
            if row["id"] in seen:
                continue
            seen.add(row["id"])
            items.append(row)
        return {**p.public(), "page": page, "total": data.get("total_count"),
                "incomplete": bool(data.get("incomplete_results")), "items": items}

    def head(self, full_name: str, ref: str) -> str:
        """The commit a branch or tag points at now (``application/vnd.github.sha``)."""
        q = urllib.parse.quote
        self._before("core")
        h = {"Accept": "application/vnd.github.sha", "X-GitHub-Api-Version": API_VERSION,
             "User-Agent": "bau-repo-scout"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        url = f"{API}/repos/{q(full_name, safe='/')}/commits/{q(ref, safe='')}"
        try:
            with self._open(urllib.request.Request(url, headers=h), timeout=30) as r:
                sha = r.read().decode("ascii", "replace").strip()
                self._after("core", getattr(r, "headers", None), False)
        except urllib.error.HTTPError as e:
            raise SourceError(f"GitHub HTTP {e.code}: no commit for {ref}") from None
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            raise SourceError(f"could not reach GitHub: {e}"[:200]) from None
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise SourceError("GitHub did not answer with a commit id")
        return sha

    def repo(self, full_name: str) -> dict[str, Any]:
        return self._get(f"/repos/{urllib.parse.quote(full_name, safe='/')}")

    def upstream(self, full_name: str) -> str | None:
        r = self.repo(full_name)
        src = r.get("source") or r.get("parent") or {}
        return src.get("full_name")

    def tree(self, full_name: str, ref: str) -> dict[str, Any]:
        q = urllib.parse.quote
        return self._get(f"/repos/{q(full_name, safe='/')}/git/trees/{q(ref, safe='')}"
                         "?recursive=1")

    def file(self, full_name: str, path: str, limit: int = 20000) -> str:
        q = urllib.parse.quote
        return self._get(f"/repos/{q(full_name, safe='/')}/contents/{q(path, safe='/')}",
                         raw=True)[:limit]

    def latest_release(self, full_name: str) -> dict[str, Any] | None:
        try:
            return self._get(f"/repos/{urllib.parse.quote(full_name, safe='/')}"
                             "/releases/latest")
        except SourceError as e:
            if "HTTP 404" in str(e):
                return None
            raise

    def readme(self, full_name: str) -> str:
        """The README, or "" when the project has none (GitHub answers 404)."""
        try:
            text = self._get(f"/repos/{urllib.parse.quote(full_name, safe='/')}/readme",
                             raw=True)
        except SourceError as e:
            if "HTTP 404" in str(e):
                return ""
            raise
        return text[:20000]


def normalise(i: dict[str, Any]) -> dict[str, Any]:
    lic = i.get("license") or {}
    spdx = lic.get("spdx_id") if isinstance(lic, dict) else None
    return {"full_name": str(i.get("full_name", "")), "url": i.get("html_url"),
            "description": (i.get("description") or "")[:400],
            "topics": [str(t) for t in (i.get("topics") or [])][:20],
            "language": i.get("language"), "fork": bool(i.get("fork")),
            "archived": bool(i.get("archived")), "pushed_at": i.get("pushed_at"),
            "stars": i.get("stargazers_count"), "size_kb": i.get("size"),
            "homepage": i.get("homepage") or None,
            # GitHub says NOASSERTION when it can't tell: that is unknown, not a licence.
            "license_spdx": None if spdx in (None, "", "NOASSERTION") else spdx}


def _repo_of(i: dict[str, Any]) -> str:
    r = i.get("repository") or {}
    if isinstance(r, dict) and r.get("full_name"):
        return str(r["full_name"])
    url = str(i.get("repository_url") or "")          # issues carry only the API address
    return url.split("/repos/", 1)[-1] if "/repos/" in url else ""


def _code(i: dict[str, Any]) -> dict[str, Any]:
    repo = _repo_of(i)
    return {"id": f"{repo}:{i.get('path')}", "repo": repo, "path": i.get("path"),
            "file_sha": i.get("sha"), "url": i.get("html_url")}


def _issue(i: dict[str, Any]) -> dict[str, Any]:
    labels = [str(x.get("name")) for x in i.get("labels") or [] if isinstance(x, dict)]
    pr = i.get("pull_request") or {}
    return {"id": i.get("html_url"), "repo": _repo_of(i), "number": i.get("number"),
            "title": str(i.get("title") or "")[:200], "state": i.get("state"),
            "pull_request": bool(pr), "merged_at": pr.get("merged_at") if pr else None,
            "labels": labels[:10], "comments": i.get("comments"),
            "created": i.get("created_at"), "closed": i.get("closed_at"),
            "url": i.get("html_url")}


def _commit(i: dict[str, Any]) -> dict[str, Any]:
    c = i.get("commit") or {}
    return {"id": i.get("sha"), "repo": _repo_of(i), "sha": i.get("sha"),
            "message": str(c.get("message") or "").split("\n", 1)[0][:200],
            "date": (c.get("committer") or {}).get("date"), "url": i.get("html_url")}


def _topic(i: dict[str, Any]) -> dict[str, Any]:
    return {"id": i.get("name"), "name": i.get("name"),
            "about": str(i.get("short_description") or "")[:200],
            "featured": bool(i.get("featured")), "curated": bool(i.get("curated")),
            "created": i.get("created_at")}


def _repository(i: dict[str, Any]) -> dict[str, Any]:
    return {"id": i.get("full_name"), **normalise(i)}


SHAPES = {"repositories": _repository, "code": _code, "workflows": _code, "issues": _issue,
          "pulls": _issue, "commits": _commit, "topics": _topic}
