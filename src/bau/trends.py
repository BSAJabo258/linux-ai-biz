"""The trend hunter (`bau trends`, the owner's decision 2026-12-21: Firecrawl yes, a separate
key for Jarvis, 25 credits a day, the 1,000-credit free allowance a month, $0 overage).

Firecrawl web search finds what people are buying and talking about; every result is saved
with its link so an offer's evidence can be counted (``offers.evidence``). Results are other
people's text: they are stored as data and never handed to a model from here.

Spending is the owner's: nothing is sent until he sets both caps (`bau trends cap`, at a
terminal; no defaults). Before each search the cost is worked out from Firecrawl's price and
refused if it would pass either cap; after it, the credits Firecrawl reports are recorded.
Only the "instant" lane is used: "ultra" can call paid sources.

Facts read on 2026-12-21 at docs.firecrawl.dev/api-reference/endpoint/search:
- ``POST https://api.firecrawl.dev/v2/search`` with ``Authorization: Bearer <key>`` and a
  JSON body ``{"query", "limit", "sources": [{"type": "web"}], "lane"}``.
- Lane ``instant`` (the default) is "web results plus Firecrawl's own indexes, at 2 credits
  per 10 results"; ``ultra`` adds paid sources at their own price, up to 20 credits.
- The answer is ``{"success": true, "data": {"web": [{"title", "description", "url", ...}]},
  "creditsUsed": n, ...}``; a failure is ``{"success": false, "error": ...}``.
Firecrawl is a research source here, not a publishing platform: BAU never posts through it.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .home import atomic_write_json

API = "https://api.firecrawl.dev/v2/search"
KEY = "FIRECRAWL_API_KEY"
CREDITS_PER_10 = 2
MAX_LIMIT = 20


class TrendError(RuntimeError):
    pass


def _dir(home: Path) -> Path:
    return home / "trends"


def _read(p: Path) -> dict[str, Any]:
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return {}


def caps(home: Path) -> dict[str, Any]:
    return _read(_dir(home) / "caps.json")


def set_caps(home: Path, daily: int, monthly: int, by: str) -> dict[str, Any]:
    if not by.startswith("human:"):
        raise PermissionError("only the owner sets what Jarvis may spend, at a terminal")
    if not (0 < daily <= monthly):
        raise TrendError("the daily cap must be above 0 and no more than the monthly cap")
    c = {"daily": int(daily), "monthly": int(monthly), "set_by": by,
         "set_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds")}
    _dir(home).mkdir(parents=True, exist_ok=True)
    atomic_write_json(_dir(home) / "caps.json", c)
    return c


def spent(home: Path, now: dt.datetime | None = None) -> dict[str, int]:
    now = now or dt.datetime.now(dt.UTC)
    b = _read(_dir(home) / "spent.json")
    day, month = now.strftime("%Y-%m-%d"), now.strftime("%Y-%m")
    return {"today": b.get("days", {}).get(day, 0), "this_month": b.get("months", {}).get(month, 0)}


def _record(home: Path, credits: int, now: dt.datetime) -> None:
    p = _dir(home) / "spent.json"
    b = _read(p)
    day, month = now.strftime("%Y-%m-%d"), now.strftime("%Y-%m")
    days = {k: v for k, v in b.get("days", {}).items() if k[:7] == month}    # this month only
    days[day] = days.get(day, 0) + credits
    months = b.get("months", {})
    months[month] = months.get(month, 0) + credits
    atomic_write_json(p, {"days": days, "months": months})


def cost(limit: int) -> int:
    return CREDITS_PER_10 * math.ceil(limit / 10)


def api_key(env_file: Path = Path("/etc/bau/models.env")) -> str:
    from .tiktok import _env_file
    k = {**_env_file(env_file), **os.environ}.get(KEY)
    if not k:
        raise TrendError("Jarvis's Firecrawl key is not on this computer: make a separate key "
                         f"at firecrawl.dev (docs/TRENDS.md), then sudo bau keys set {KEY}")
    return k


def signals(home: Path) -> list[dict[str, Any]]:
    out = []
    try:
        for line in (_dir(home) / "signals.jsonl").read_text().splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    except OSError:
        pass
    return out


def find(home: Path, query: str, limit: int = 10, *, key: str | None = None,
         opener: Any = None, now: dt.datetime | None = None,
         audit: Any = None) -> dict[str, Any]:
    """One Firecrawl search within the owner's caps; new results saved as signals."""
    now = now or dt.datetime.now(dt.UTC)
    query = " ".join(query.split())
    if not query:
        raise TrendError("say what to look for")
    limit = max(1, min(int(limit), MAX_LIMIT))
    c = caps(home)
    if not c:
        raise TrendError("no spending caps yet: the owner sets them first "
                         "(bau trends cap --daily N --monthly N)")
    est, used = cost(limit), spent(home, now)
    if used["today"] + est > c["daily"] or used["this_month"] + est > c["monthly"]:
        raise TrendError(f"not sent: this search costs about {est} credits and would pass your "
                         f"caps ({used['today']}/{c['daily']} today, "
                         f"{used['this_month']}/{c['monthly']} this month)")
    body = json.dumps({"query": query, "limit": limit, "sources": [{"type": "web"}],
                       "lane": "instant"}).encode()
    req = urllib.request.Request(API, data=body, method="POST", headers={
        "Authorization": f"Bearer {key or api_key()}", "Content-Type": "application/json",
        "User-Agent": "bau-trends"})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=60) as r:
            data = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read() or b"{}").get("error") or e.reason
        except (ValueError, OSError):
            msg = e.reason
        raise TrendError(f"Firecrawl refused the search (HTTP {e.code}): {str(msg)[:160]}") \
            from None
    except (urllib.error.URLError, OSError, TimeoutError, ValueError) as e:
        raise TrendError(f"could not reach Firecrawl: {e}"[:200]) from None
    if not data.get("success"):
        raise TrendError(f"Firecrawl: {str(data.get('error') or 'no answer')[:160]}")
    credits = data.get("creditsUsed")
    credits = int(credits) if isinstance(credits, (int, float)) else est
    _record(home, credits, now)
    known = {s.get("url") for s in signals(home)}
    new = []
    for w in (data.get("data") or {}).get("web") or []:
        url = str(w.get("url") or "")
        if not url.startswith(("https://", "http://")) or url in known:
            continue
        known.add(url)
        new.append({"at": now.isoformat(timespec="seconds"), "query": query, "url": url,
                    "title": str(w.get("title") or "")[:200],
                    "description": str(w.get("description") or "")[:300]})
    if new:
        with (_dir(home) / "signals.jsonl").open("a") as f:
            f.writelines(json.dumps(s) + "\n" for s in new)
    if audit is not None:
        audit.append("trends.search", "jarvis", {"query": query, "credits": credits,
                                                  "new": len(new)})
    return {"query": query, "credits": credits, "new": len(new), "results": new,
            "spent": spent(home, now), "caps": {"daily": c["daily"], "monthly": c["monthly"]}}
